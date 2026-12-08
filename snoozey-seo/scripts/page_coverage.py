#!/usr/bin/env python3
"""Which page on a site targets each search term and each town. Free, no keys.

Usage:
  python3 page_coverage.py --site https://example.com --terms terms.txt
                           [--term "drain cleaning" ...] [--towns "Springfield, Shelbyville"]
                           [--max-pages 120] [--delay 0.5] [--out audit/coverage]

How it works:
  1. Reads robots.txt and skips paths that the "*" group disallows.
  2. Lists pages from the sitemap (robots.txt Sitemap lines, else /sitemap.xml;
     sitemap indexes are followed one level). With no sitemap it crawls links
     on the same site, breadth first, starting at the homepage.
  3. Fetches up to --max-pages pages, four at a time, and records the title,
     meta description, H1s, H2s and the word count of the visible text.
  4. Places each term on each page, from the most to the least prominent:
       owned      the term is in the title or H1, and in at least one more of
                  title, H1 and URL slug
       featured   the term is in the title, H1, URL slug or an H2
       passing    the term is only in the main text (nav, header and footer
                  text is not counted)
       absent     not on the page
     Matching ignores case and a plural "s", and only matches whole words.
  5. Lists the pages that name each town in the title, H1 or URL.

Writes pages.csv, coverage.csv, towns.csv and report.md into --out and prints
their paths. Only sends GET requests; never submits forms.
"""
import argparse, csv, re, sys, time, urllib.error, urllib.parse, urllib.request
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
import xml.etree.ElementTree as ET

AGENT = "Mozilla/5.0 (compatible; page-coverage/1.0; read-only site audit)"
WORKERS = 4
LIGHT_WORDS = 60
PLACEMENTS = ("owned", "featured", "passing", "absent")
NOT_PAGES = re.compile(r"\.(pdf|jpe?g|png|gif|webp|avif|svg|ico|mp4|webm|mov|mp3|zip|css|js|json|xml|txt|docx?|xlsx?)$", re.I)
SKIP_TEXT = ("script", "style", "noscript", "template", "svg")
CHROME_TEXT = ("nav", "header", "footer")


# ------------------------------------------------------------------ fetching
def fetch(url, timeout=20):
    """GET a URL. Returns {status, url, type, text}; status is None on network errors."""
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "text/html,*/*;q=0.5"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(4_000_000)
            charset = resp.headers.get_content_charset() or "utf-8"
            return {"status": resp.status, "url": resp.geturl(),
                    "type": resp.headers.get_content_type() or "", "text": raw.decode(charset, "replace")}
    except urllib.error.HTTPError as err:
        return {"status": err.code, "url": url, "type": "", "text": ""}
    except Exception as err:  # DNS, TLS, timeout
        return {"status": None, "url": url, "type": "", "text": "", "error": str(err)[:160]}


def same_site(a, b):
    def host(u):
        h = urllib.parse.urlparse(u).netloc.lower()
        return h[4:] if h.startswith("www.") else h
    return host(a) == host(b)


def clean_url(url):
    """Drop the fragment; keep the query (it can be a real page on some sites)."""
    return urllib.parse.urldefrag(url)[0]


# ------------------------------------------------------------------ robots.txt
class Robots:
    """The Allow and Disallow rules of the "*" group. Longest match wins; Allow wins a tie."""

    def __init__(self, text=""):
        self.rules, self.sitemaps = [], []
        group, in_star, seen_rule = [], False, False
        for line in (text or "").splitlines():
            line = line.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, value = [x.strip() for x in line.split(":", 1)]
            key = key.lower()
            if key == "sitemap":
                self.sitemaps.append(value)
            elif key == "user-agent":
                if seen_rule:  # a new group starts
                    group, in_star, seen_rule = [], False, False
                group.append(value.lower())
                in_star = in_star or value == "*"
            elif key in ("allow", "disallow"):
                seen_rule = True
                if in_star and value:
                    self.rules.append((key, value))

    @staticmethod
    def _pattern(rule):
        body = re.escape(rule.rstrip("$")).replace(r"\*", ".*")
        return re.compile("^" + body + ("$" if rule.endswith("$") else ""))

    def allowed(self, url):
        parts = urllib.parse.urlparse(url)
        path = (parts.path or "/") + ("?" + parts.query if parts.query else "")
        best = None
        for kind, rule in self.rules:
            if self._pattern(rule).match(path):
                rank = (len(rule), kind == "allow")
                if best is None or rank > best[0]:
                    best = (rank, kind)
        return best is None or best[1] == "allow"


def sitemap_pages(site, robots):
    """Page URLs from the sitemaps, following sitemap indexes one level down."""
    starts = robots.sitemaps or [urllib.parse.urljoin(site, "/sitemap.xml")]
    pages, seen = [], set()

    def locs(url):
        resp = fetch(url)
        if resp["status"] != 200 or not resp["text"].strip():
            return None, []
        try:
            root = ET.fromstring(resp["text"].encode("utf-8"))
        except ET.ParseError:
            return None, []
        found = [el.text.strip() for el in root.iter() if el.tag.endswith("loc") and el.text]
        return root.tag.rsplit("}", 1)[-1], found

    for start in starts:
        kind, found = locs(start)
        if kind == "sitemapindex":
            for child in found[:50]:
                child_kind, child_found = locs(child)
                if child_kind == "urlset":
                    pages.extend(child_found)
        elif kind == "urlset":
            pages.extend(found)
    out = []
    for url in pages:
        url = clean_url(url)
        if url not in seen:
            seen.add(url)
            out.append(url)
    return out


def usable(url, site, robots):
    return (url.startswith(("http://", "https://")) and same_site(url, site)
            and not NOT_PAGES.search(urllib.parse.urlparse(url).path) and robots.allowed(url))


# ------------------------------------------------------------------ parsing
class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title, self.description = "", ""
        self.h1, self.h2, self.links = [], [], []
        self.all_text, self.main_text = [], []
        self._skip = self._chrome = 0
        self._in_title = False
        self._heading = None

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "title":
            self._in_title = True
        elif tag == "meta" and a.get("name", "").lower() == "description" and not self.description:
            self.description = a.get("content", "").strip()
        elif tag == "a" and a.get("href"):
            self.links.append(a["href"])
        elif tag in ("h1", "h2"):
            self._heading = [tag, []]
        if tag in SKIP_TEXT:
            self._skip += 1
        if tag in CHROME_TEXT:
            self._chrome += 1

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag in ("h1", "h2") and self._heading and self._heading[0] == tag:
            text = squash(" ".join(self._heading[1]))
            if text:
                (self.h1 if tag == "h1" else self.h2).append(text)
            self._heading = None
        if tag in SKIP_TEXT:
            self._skip = max(0, self._skip - 1)
        if tag in CHROME_TEXT:
            self._chrome = max(0, self._chrome - 1)

    def handle_data(self, data):
        if self._in_title:
            self.title += data
            return
        if self._skip:
            return
        if self._heading:
            self._heading[1].append(data)
        self.all_text.append(data)
        if not self._chrome:
            self.main_text.append(data)


def squash(text):
    return re.sub(r"\s+", " ", text or "").strip()


def parse_page(resp):
    parser = PageParser()
    try:
        parser.feed(resp["text"])
    except Exception:
        pass
    body = squash(" ".join(parser.all_text))
    return {
        "url": resp["url"], "status": resp["status"], "title": squash(parser.title),
        "description": parser.description, "h1": parser.h1, "h2": parser.h2,
        "words": len(body.split()), "main_text": squash(" ".join(parser.main_text)),
        "links": [clean_url(urllib.parse.urljoin(resp["url"], h)) for h in parser.links],
        "html": resp["status"] == 200 and (not resp.get("type") or "html" in resp["type"]),
    }


# ------------------------------------------------------------------ matching
def words(text):
    """Lower-case word list with a trailing plural "s" removed (not "ss")."""
    out = []
    for w in re.findall(r"[a-z0-9]+", (text or "").lower().replace("'", "")):
        if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.append(w)
    return out


def contains(haystack, needle):
    n = words(needle)
    if not n:
        return False
    return (" " + " ".join(n) + " ") in (" " + " ".join(words(haystack)) + " ")


def slug_text(url):
    return urllib.parse.unquote(urllib.parse.urlparse(url).path).replace("-", " ").replace("_", " ").replace("/", " ")


def placement(page, term):
    """Returns (placement, number of prominent spots hit) for one term on one page."""
    in_title = contains(page["title"], term)
    in_h1 = any(contains(h, term) for h in page["h1"])
    in_slug = contains(slug_text(page["url"]), term)
    in_h2 = any(contains(h, term) for h in page["h2"])
    hits = in_title + in_h1 + in_slug
    if (in_title or in_h1) and hits >= 2:
        return "owned", hits
    if in_title or in_h1 or in_slug or in_h2:
        return "featured", hits
    if contains(page["main_text"], term):
        return "passing", 0
    return "absent", 0


def names_town(page, town):
    return (contains(page["title"], town) or any(contains(h, town) for h in page["h1"])
            or contains(slug_text(page["url"]), town))


# ------------------------------------------------------------------ crawl
def collect(site, max_pages, delay, log=print):
    """Fetch and parse up to max_pages pages. Returns (pages, source description)."""
    robots_resp = fetch(urllib.parse.urljoin(site, "/robots.txt"))
    robots = Robots(robots_resp["text"] if robots_resp["status"] == 200 else "")

    def get(url):
        if delay:
            time.sleep(delay)
        return parse_page(fetch(url))

    listed = [u for u in sitemap_pages(site, robots) if usable(u, site, robots)]
    if listed:
        home = clean_url(urllib.parse.urljoin(site, "/"))
        urls = ([home] if home not in listed and robots.allowed(home) else []) + listed
        urls = urls[:max_pages]
        log(f"Sitemap lists {len(listed)} page(s); fetching {len(urls)}.")
        with ThreadPoolExecutor(WORKERS) as pool:
            return list(pool.map(get, urls)), f"sitemap ({len(listed)} pages listed)"

    log("No usable sitemap; crawling links from the homepage.")
    start = clean_url(urllib.parse.urljoin(site, "/"))
    seen, queue, pages = {start}, deque([start]), []
    with ThreadPoolExecutor(WORKERS) as pool:
        while queue and len(pages) < max_pages:
            batch = [queue.popleft() for _ in range(min(len(queue), WORKERS, max_pages - len(pages)))]
            for page in pool.map(get, batch):
                pages.append(page)
                if not page["html"]:
                    continue
                for link in page["links"]:
                    if link not in seen and usable(link, site, robots):
                        seen.add(link)
                        queue.append(link)
    return pages, "crawl from the homepage"


# ------------------------------------------------------------------ outputs
def analyse(pages, terms, towns):
    good = [p for p in pages if p["html"]]
    coverage = []
    for term in terms:
        placed = [(p, *placement(p, term)) for p in good]
        owners = [g for g in placed if g[1] == "owned"]
        best = None
        if placed:
            best = min(placed, key=lambda g: (PLACEMENTS.index(g[1]), -g[2], len(urllib.parse.urlparse(g[0]["url"]).path)))
        level = best[1] if best else "absent"
        coverage.append({"term": term, "best_page": best[0]["url"] if best and level != "absent" else "",
                         "placement": level, "owner_pages": len(owners),
                         "owner_urls": [g[0]["url"] for g in owners]})
    town_rows = []
    for town in towns:
        hits = [p["url"] for p in good if names_town(p, town)]
        town_rows.append({"town": town, "pages": len(hits), "urls": hits})
    light = [p["url"] for p in good if p["words"] < LIGHT_WORDS]
    return coverage, town_rows, light


def write_outputs(out, site, source, pages, coverage, town_rows, light):
    out.mkdir(parents=True, exist_ok=True)
    paths = {name: out / name for name in ("pages.csv", "coverage.csv", "towns.csv", "report.md")}
    with open(paths["pages.csv"], "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["url", "status", "title", "meta_description", "h1", "h2", "words"])
        for p in pages:
            w.writerow([p["url"], p["status"] if p["status"] is not None else "error", p["title"],
                        p["description"], " | ".join(p["h1"]), " | ".join(p["h2"]), p["words"]])
    with open(paths["coverage.csv"], "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["term", "best_page", "placement", "owner_pages"])
        for row in coverage:
            w.writerow([row["term"], row["best_page"], row["placement"], row["owner_pages"]])
    with open(paths["towns.csv"], "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["town", "pages", "urls"])
        for row in town_rows:
            w.writerow([row["town"], row["pages"], " ".join(row["urls"])])

    good = sum(1 for p in pages if p["html"])
    lines = [f"# Page coverage: {site}", "",
             f"{len(pages)} page(s) fetched from the {source}; {good} returned HTML.", "",
             "Read this first. Placement of each term, best first: **owned** = in the title or H1 and one more of title, H1, URL; "
             "**featured** = in the title, H1, URL or an H2; **passing** = only in the main text; **absent**.", ""]
    if coverage:
        lines += ["## Terms", "", "| Term | Best page | Placement | Owning pages |", "|---|---|---|---|"]
        for row in coverage:
            lines.append(f"| {row['term']} | {row['best_page'] or '-'} | {row['placement']} | {row['owner_pages']} |")
        lines.append("")
        unserved = [r["term"] for r in coverage if r["placement"] in ("absent", "passing")]
        if unserved:
            lines += ["Terms with no page built for them: " + ", ".join(unserved) + ".", ""]
        overlap = [r for r in coverage if r["owner_pages"] >= 2]
        if overlap:
            lines += ["## Overlap", "", "Two or more pages are built around the same term, so they can split the signal. Pick one to own it.", ""]
            for r in overlap:
                lines.append(f"- {r['term']}: " + ", ".join(r["owner_urls"]))
            lines.append("")
    if town_rows:
        lines += ["## Towns", ""]
        none = [r["town"] for r in town_rows if not r["pages"]]
        for r in town_rows:
            lines.append(f"- {r['town']}: {r['pages']} page(s)" + (" (" + ", ".join(r["urls"][:5]) + ")" if r["urls"] else ""))
        lines.append("")
        lines += ["Towns never named in a title, H1 or URL: " + (", ".join(none) if none else "none") + ".", ""]
    if light:
        lines += ["## Light HTML", "",
                  f"Under {LIGHT_WORDS} words of text in the HTML. These may be built in the browser, check in Chrome:", ""]
        lines += [f"- {u}" for u in light]
        lines.append("")
    errors = [p for p in pages if not p["html"]]
    if errors:
        lines += ["## Not read", ""] + [f"- {p['url']} (status {p['status'] or 'error'})" for p in errors] + [""]
    paths["report.md"].write_text("\n".join(lines), encoding="utf-8")
    return paths


def read_terms(args):
    terms = list(args.term or [])
    if args.terms:
        path = Path(args.terms)
        if not path.is_file():
            sys.exit(f"--terms file not found: {path}")
        terms += [l.strip() for l in path.read_text(encoding="utf-8").splitlines()
                  if l.strip() and not l.strip().startswith("#")]
    seen, out = set(), []
    for t in terms:
        if t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--site", required=True, help="homepage URL, e.g. https://example.com")
    ap.add_argument("--terms", help="file with one search term per line")
    ap.add_argument("--term", action="append", help="a search term (repeatable)")
    ap.add_argument("--towns", default="", help='comma-separated towns, e.g. "Springfield, Shelbyville"')
    ap.add_argument("--max-pages", type=int, default=120)
    ap.add_argument("--delay", type=float, default=0.0, help="seconds to wait before each request (be polite)")
    ap.add_argument("--out", default="coverage")
    args = ap.parse_args(argv)

    site = args.site.strip()
    if not urllib.parse.urlparse(site).scheme:
        site = "https://" + site
    if not urllib.parse.urlparse(site).netloc:
        sys.exit(f"Not a website address: {args.site}")
    if args.max_pages < 1:
        sys.exit("--max-pages must be 1 or more.")
    if args.delay < 0:
        sys.exit("--delay can't be negative.")
    terms = read_terms(args)
    towns = [t.strip() for t in args.towns.split(",") if t.strip()]
    if not terms and not towns:
        sys.exit("Give at least one term (--terms FILE or --term) or --towns.")

    pages, source = collect(site, args.max_pages, args.delay)
    if not pages:
        sys.exit("No pages could be fetched. Check the address.")
    coverage, town_rows, light = analyse(pages, terms, towns)
    for path in write_outputs(Path(args.out), site, source, pages, coverage, town_rows, light).values():
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
