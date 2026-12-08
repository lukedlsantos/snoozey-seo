#!/usr/bin/env python3
"""Read-only local SEO site check. Standard library only (Python 3.9+).

Usage:
  python3 site_check.py https://example.com [--city "Austin"] [--service "roof repair"]
                        [--pages 8] [--gbp-url URL] [--psi] [--out review/seo-YYYY-MM-DD]

Fetches robots.txt, the sitemap, the homepage and a small sample of key pages
(service, location, contact, about). Records what each page tells Google and
customers: title, description, H1, canonical, noindex, schema, phone and
address (NAP), map links, word count and image alts. Also runs the site
basics in references/site-basics.md (heading order, broken internal links,
image weight, mixed content, URL slugs, OG image and so on), grouped as
Reachable, Readable, Quick on a phone and Shareable and verified, and marks
each OK, Flag, Check by hand or Optional. --psi asks Google PageSpeed Insights for phone
Core Web Vitals. Writes site-check.json and site-check.md into --out (default:
current folder). Never submits forms.
"""
import argparse, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130 Safari/537.36")
KEY_WORDS = ("service", "services", "location", "locations", "area", "areas", "contact",
             "about", "book", "quote", "estimate", "pricing", "reviews", "faq")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}")
MAP_RE = re.compile(r"(google\.[a-z.]+/maps|maps\.google|maps\.app\.goo\.gl|goo\.gl/maps|g\.page|share\.google)", re.I)


def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(3_000_000)
            enc = r.headers.get_content_charset() or "utf-8"
            return {"status": r.status, "final_url": r.geturl(), "ms": int((time.time() - t0) * 1000),
                    "headers": dict(r.headers), "text": body.decode(enc, "replace")}
    except urllib.error.HTTPError as e:
        return {"status": e.code, "final_url": url, "ms": int((time.time() - t0) * 1000), "headers": {}, "text": ""}
    except Exception as e:  # network, TLS, timeout
        return {"status": None, "final_url": url, "error": str(e)[:200], "headers": {}, "text": ""}


def probe(url, timeout=15):
    """Status, final URL and size of a link or image without reading the body."""
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                size = r.headers.get("Content-Length")
                return {"url": url, "status": r.status, "final_url": r.geturl(),
                        "bytes": int(size) if size and size.isdigit() else None,
                        "type": r.headers.get_content_type()}
        except urllib.error.HTTPError as e:
            if method == "HEAD" and e.code in (403, 405, 501): continue
            return {"url": url, "status": e.code, "final_url": url, "bytes": None, "type": ""}
        except Exception as e:
            if method == "HEAD": continue
            return {"url": url, "status": None, "final_url": url, "bytes": None, "type": "", "error": str(e)[:120]}


def probe_all(urls, workers=8):
    with ThreadPoolExecutor(workers) as ex:
        return list(ex.map(probe, urls))


def slug_issues(url):
    u = urllib.parse.urlparse(url)
    path, out = urllib.parse.unquote(u.path), []
    if re.search(r"[A-Z]", path): out.append("capitals")
    if "_" in path: out.append("underscores")
    if " " in path: out.append("spaces")
    if re.search(r"(^|&)(p|page_id|id|pid)=\d+", u.query): out.append("ID query")
    if len(path) > 80: out.append(f"long path ({len(path)})")
    if path.strip("/").count("/") >= 4: out.append("deep path")
    return out


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title, self.in_title, self.meta, self.canon = "", False, {}, []
        self.h, self.cur, self.imgs, self.links, self.skip, self.text = [], None, [], [], 0, []
        self.ld, self.in_ld, self.buf, self.lang, self.iframes = [], False, "", "", []
        self.img_src, self.insecure = [], 0

    def handle_starttag(self, t, a):
        raw = dict(a)
        d = {k: (v or "") for k, v in a}
        if t == "html": self.lang = d.get("lang", "")
        if t == "title" and not self.title: self.in_title = True
        if t == "meta":
            k = (d.get("name") or d.get("property") or "").lower()
            if k and k not in self.meta: self.meta[k] = d.get("content", "")
        if t == "link" and "canonical" in d.get("rel", "").lower(): self.canon.append(d.get("href"))
        if re.fullmatch(r"h[1-6]", t): self.cur = [t, ""]
        if t == "img":
            self.imgs.append(raw.get("alt"))  # None = no alt attribute, "" = marked decorative
            self.img_src.append(d.get("src") or d.get("data-src") or "")
        src = d.get("href") if t == "link" and "stylesheet" in d.get("rel", "").lower() else d.get("src", "")
        if t in ("img", "script", "iframe", "source", "video", "audio", "link") and src.startswith("http://"):
            self.insecure += 1
        if t == "a" and d.get("href"): self.links.append(d["href"])
        if t == "iframe": self.iframes.append(d.get("src", ""))
        if t in ("script", "style", "noscript", "template"):
            self.skip += 1
            if t == "script" and "ld+json" in d.get("type", ""): self.in_ld, self.buf = True, ""

    def handle_endtag(self, t):
        if t == "title": self.in_title = False
        if re.fullmatch(r"h[1-6]", t) and self.cur and self.cur[0] == t:
            self.h.append((t, re.sub(r"\s+", " ", self.cur[1]).strip())); self.cur = None
        if t in ("script", "style", "noscript", "template"):
            self.skip = max(0, self.skip - 1)
            if t == "script" and self.in_ld: self.ld.append(self.buf); self.in_ld = False

    def handle_data(self, d):
        if self.in_ld: self.buf += d; return
        if self.in_title: self.title += d
        if self.skip: return
        if self.cur: self.cur[1] += d
        self.text.append(d)


def ld_items(blobs):
    out = []
    def walk(x):
        if isinstance(x, list):
            for i in x: walk(i)
        elif isinstance(x, dict):
            if "@graph" in x: walk(x["@graph"])
            if "@type" in x: out.append(x)
    for b in blobs:
        try: walk(json.loads(b))
        except Exception: out.append({"@type": "INVALID_JSON"})
    return out


def digits(s):
    d = re.sub(r"\D", "", s or "")
    return d[-10:] if len(d) >= 10 else d


def check_page(url, host, city, service):
    r = fetch(url)
    p = Page()
    try: p.feed(r["text"])
    except Exception: pass
    text = re.sub(r"\s+", " ", " ".join(p.text)).strip()
    items = ld_items(p.ld)
    types = sorted({(t if isinstance(t, str) else ",".join(t)) for t in (i.get("@type") for i in items)})
    biz = [i for i in items if any(k in str(i.get("@type")) for k in
           ("LocalBusiness", "Organization", "Store", "Service", "Contractor", "Plumber", "Electrician",
            "Roofing", "Dentist", "Restaurant", "Clinic", "Attorney", "HomeAndConstruction", "Professional"))]
    schema_phones = sorted({digits(str(i.get("telephone"))) for i in biz if i.get("telephone")})
    tel_links = sorted({digits(h[4:]) for h in p.links if h.lower().startswith("tel:")})
    text_phones = sorted({digits(m) for m in PHONE_RE.findall(text) if len(digits(m)) == 10})[:6]
    abs_links = [urllib.parse.urljoin(r["final_url"], h) for h in p.links]
    internal = sorted({l.split("#")[0] for l in abs_links if urllib.parse.urlparse(l).netloc.replace("www.", "") == host})
    h1 = [x for t, x in p.h if t == "h1"]
    levels = [int(t[1]) for t, _ in p.h]
    skips = sorted({f"h{a}→h{b}" for a, b in zip(levels, levels[1:]) if b > a + 1})
    canon_abs = [urllib.parse.urljoin(r["final_url"], c or "") for c in p.canon]
    def norm(u): x = urllib.parse.urlparse(u); return (x.netloc.replace("www.", ""), x.path.rstrip("/") or "/")
    canon_elsewhere = [c for c in canon_abs if norm(c) != norm(r["final_url"])]
    imgs_abs = sorted({urllib.parse.urljoin(r["final_url"], s) for s in p.img_src if s and not s.startswith("data:")})
    low = (text + " " + p.title + " " + " ".join(h1)).lower()
    page = {
        "url": url, "status": r.get("status"), "final_url": r.get("final_url"), "ms": r.get("ms"),
        "error": r.get("error"), "title": p.title.strip(), "title_len": len(p.title.strip()),
        "description": p.meta.get("description", ""), "description_len": len(p.meta.get("description", "")),
        "h1": h1, "h2": [x for t, x in p.h if t == "h2"][:12], "canonical": p.canon,
        "robots_meta": p.meta.get("robots", ""), "x_robots": r["headers"].get("X-Robots-Tag", ""),
        "viewport": bool(p.meta.get("viewport")), "lang": p.lang, "og_image": bool(p.meta.get("og:image")),
        "og_image_url": urllib.parse.urljoin(r["final_url"], p.meta.get("og:image", "")) if p.meta.get("og:image") else "",
        "og_title": bool(p.meta.get("og:title")), "gsc_meta": bool(p.meta.get("google-site-verification")),
        "heading_skips": skips, "canonical_elsewhere": canon_elsewhere, "insecure_assets": p.insecure,
        "words": len(text.split()), "images": len(p.imgs), "images_no_alt": sum(1 for a in p.imgs if a is None),
        "images_empty_alt": sum(1 for a in p.imgs if a is not None and not a.strip()), "_imgs": imgs_abs,
        "schema_types": types, "business_schema": [{k: i.get(k) for k in (
            "@type", "name", "telephone", "address", "geo", "openingHoursSpecification", "openingHours",
            "areaServed", "sameAs", "aggregateRating", "url") if k in i} for i in biz][:3],
        "phones": {"schema": schema_phones, "tel_links": tel_links, "text": text_phones},
        "map_links": sorted({l for l in abs_links if MAP_RE.search(l)})[:5],
        "map_embed": any(MAP_RE.search(s) for s in p.iframes),
        "internal_links": len(internal), "_internal": internal,
        "mentions": {k: low.count(v.lower()) for k, v in (("city", city), ("service", service)) if v},
        "in_title": {k: v.lower() in p.title.lower() for k, v in (("city", city), ("service", service)) if v},
        "in_h1": {k: any(v.lower() in x.lower() for x in h1) for k, v in (("city", city), ("service", service)) if v},
    }
    return page


ASSET_RE = re.compile(r"(\.(pdf|jpe?g|png|webp|avif|gif|svg|mp4|xml|css|js|zip)$)|/wp-content/", re.I)


AI_BOTS = ("GPTBot", "OAI-SearchBot", "ChatGPT-User", "PerplexityBot", "ClaudeBot", "Claude-SearchBot",
           "Google-Extended", "Applebot-Extended", "CCBot")


def ai_blocked(robots_txt):
    """Bots whose own robots.txt group (or the * group) disallows the whole site."""
    groups, agents, rules = [], [], []
    for line in robots_txt.splitlines():
        line = line.split("#")[0].strip()
        if ":" not in line: continue
        k, v = [x.strip() for x in line.split(":", 1)]
        if k.lower() == "user-agent":
            if rules: groups.append((agents, rules)); agents, rules = [], []
            agents.append(v.lower())
        elif k.lower() in ("disallow", "allow"): rules.append((k.lower(), v))
    if agents: groups.append((agents, rules))
    def blocks(rs): return any(k == "disallow" and v == "/" for k, v in rs) and not any(k == "allow" and v == "/" for k, v in rs)
    star = any(blocks(r) for ag, r in groups if "*" in ag)
    out = []
    for b in AI_BOTS:
        own = [r for ag, r in groups if b.lower() in ag]
        if (own and any(blocks(r) for r in own)) or (not own and star): out.append(b)
    return out


def sitemap_urls(base):
    found, tried = [], []
    robots = fetch(urllib.parse.urljoin(base, "/robots.txt"))
    maps = re.findall(r"(?im)^sitemap:\s*(\S+)", robots.get("text", "")) or [urllib.parse.urljoin(base, "/sitemap.xml")]
    queue = list(maps)
    while queue and len(tried) < 6:
        sm = queue.pop(0); tried.append(sm)
        r = fetch(sm)
        try: root = ET.fromstring(r["text"].encode())
        except Exception: continue
        locs = [e.text.strip() for e in root.iter() if e.tag.endswith("loc") and e.text]
        if root.tag.endswith("sitemapindex"): queue.extend(locs)
        else: found.extend(locs)
    return robots, maps, tried, found


def psi(url):
    """Phone Core Web Vitals from PageSpeed Insights (free, no key, rate limited)."""
    params = {"url": url, "strategy": "mobile", "category": "performance"}
    if os.environ.get("PSI_API_KEY"): params["key"] = os.environ["PSI_API_KEY"]
    r = fetch("https://www.googleapis.com/pagespeedonline/v5/runPagespeed?" + urllib.parse.urlencode(params), timeout=150)
    if r.get("status") == 429:
        return {"error": "PageSpeed API busy without a key (429); use pagespeed.web.dev, or set PSI_API_KEY (free)"}
    try: d = json.loads(r["text"])
    except Exception: return {"error": r.get("error") or f"status {r.get('status')}"}
    if "error" in d: return {"error": d["error"].get("message", "")[:160]}
    m = (d.get("loadingExperience") or {}).get("metrics") or {}
    def pct(k): return (m.get(k) or {}).get("percentile")
    cls = pct("CUMULATIVE_LAYOUT_SHIFT_SCORE")
    score = ((d.get("lighthouseResult") or {}).get("categories") or {}).get("performance", {}).get("score")
    return {"field_data": bool(m), "lcp_ms": pct("LARGEST_CONTENTFUL_PAINT_MS"), "inp_ms": pct("INTERACTION_TO_NEXT_PAINT"),
            "cls": cls / 100 if cls is not None else None,
            "overall": (d.get("loadingExperience") or {}).get("overall_category"),
            "lab_score": round(score * 100) if score is not None else None}


BASICS_GROUPS = [
    ("Reachable", ("Sitemap.xml", "Robots.txt", "No noindex on pages that should rank", "Canonical tags",
                   "Internal links", "Broken links", "URL slugs", "HTTPS")),
    ("Readable", ("Meta titles", "Meta descriptions", "One H1 per page", "Heading order", "Alt text", "Schema markup")),
    ("Quick on a phone", ("Compress images", "Core Web Vitals", "Mobile layout")),
    ("Shareable and verified", ("OG image", "Search Console verified", "llms.txt")),
]


def basics_group(name):
    return next((g for g, names in BASICS_GROUPS if name in names), "Other")


def site_basics(site, pages, links, images, smap, a):
    """The site basics (references/site-basics.md): (check, status, note), grouped by BASICS_GROUPS."""
    rows = []
    def add(name, bad, note_bad, note_ok="", status_ok="OK"):
        rows.append((name, "Flag" if bad else status_ok, note_bad if bad else note_ok))
    def lens(ps, k): return ", ".join(f"{urllib.parse.urlparse(p['url']).path or '/'} ({p[k]})" for p in ps[:5]) + (" …" if len(ps) > 5 else "")
    def where(ps): return ", ".join(urllib.parse.urlparse(p["url"]).path or "/" for p in ps[:5]) + (" …" if len(ps) > 5 else "")
    add("Sitemap.xml", not site["sitemap_url_count"], "no readable sitemap", f"{site['sitemap_url_count']} URLs")
    rb = site["robots_status"] != 200 or site["robots_blocks_all"]
    add("Robots.txt", rb or not site["robots_lists_sitemap"],
        "blocks every crawler" if site["robots_blocks_all"] else f"status {site['robots_status']}" if rb else "doesn't name the sitemap",
        "200, names the sitemap")
    ni = [p for p in pages if "noindex" in (p["robots_meta"] + p["x_robots"]).lower()]
    add("No noindex on pages that should rank", ni, f"noindex on {where(ni)}", "none on sampled pages")
    cn = [p for p in pages if len(p["canonical"]) != 1 or p["canonical_elsewhere"]]
    add("Canonical tags", cn, f"missing, several or pointing elsewhere: {where(cn)}", "one self-canonical per page")
    titles = [p["title"] for p in pages if p["title"]]
    tb = [p for p in pages if not p["title"] or not 25 <= p["title_len"] <= 65]
    dup_t = len(set(titles)) < len(titles)
    add("Meta titles", tb or dup_t, "; ".join(x for x in ["duplicate titles" if dup_t else "", f"missing or outside 25 to 65 chars: {lens(tb, 'title_len')}" if tb else ""] if x), "unique, 25 to 65 chars")
    descs = [p["description"] for p in pages if p["description"]]
    db = [p for p in pages if not p["description"] or not 50 <= p["description_len"] <= 160]
    dup_d = len(set(descs)) < len(descs)
    add("Meta descriptions", db or dup_d, "; ".join(x for x in ["duplicate descriptions" if dup_d else "", f"missing or outside 50 to 160 chars (Google cuts longer ones): {lens(db, 'description_len')}" if db else ""] if x), "unique, 50 to 160 chars")
    h1 = [p for p in pages if len(p["h1"]) != 1]
    add("One H1 per page", h1, f"not exactly one H1: {where(h1)}", "one on every sampled page")
    hs = [p for p in pages if p["heading_skips"]]
    add("Heading order", hs, "skips: " + "; ".join(f"{urllib.parse.urlparse(p['url']).path or '/'} {', '.join(p['heading_skips'])}" for p in hs[:4]), "no skipped levels")
    na = sum(p["images_no_alt"] for p in pages); ea = sum(p["images_empty_alt"] for p in pages); ni_ = sum(p["images"] for p in pages)
    add("Alt text", na, f"{na}/{ni_} images have no alt" + (f"; {ea} empty (fine if decorative)" if ea else ""),
        (f"all {ni_} have alt" + (f"; {ea} empty, check they're decorative" if ea else "")) if ni_ else "no images on sampled pages")
    biz = [b for p in pages for b in p["business_schema"]]
    sb = not biz or any(b.get("aggregateRating") for b in biz)
    add("Schema markup", sb, "no business schema" if not biz else "self-review stars on own business",
        ", ".join(sorted({t for p in pages for t in p["schema_types"]}))[:80])
    il = [p for p in pages if p["internal_links"] < 3]
    add("Internal links", il, f"fewer than 3 internal links: {where(il)}", "every sampled page links on; check service/city pages link to each other", )
    broken = [l for l in links if not l["status"] or l["status"] >= 400]
    add("Broken links", broken, f"{len(broken)}/{len(links)} internal links broken: " + ", ".join(f"{urllib.parse.urlparse(l['url']).path} ({l['status']})" for l in broken[:5]),
        f"{len(links)} internal links checked, none broken")
    sized = [i for i in images if i.get("bytes")]
    heavy = [i for i in sized if i["bytes"] > 300_000]
    old = [i for i in images if i.get("type") in ("image/jpeg", "image/png")]
    add("Compress images", heavy, f"{len(heavy)}/{len(images)} images over 300 KB, biggest {max(i['bytes'] for i in heavy)//1000} KB" + (f"; {len(old)} JPEG/PNG" if old else "") if heavy else "",
        f"{len(images)} checked, none over 300 KB" + (f"; {len(old)} still JPEG/PNG (WebP/AVIF is lighter)" if old else ""))
    ps = site.get("psi")
    if ps and not ps.get("error"):
        bad = (ps["lcp_ms"] or 0) > 2500 or (ps["inp_ms"] or 0) >= 200 or (ps["cls"] or 0) >= 0.1
        note = (f"phone, real users: LCP {ps['lcp_ms']}ms, INP {ps['inp_ms']}ms, CLS {ps['cls']}" if ps["field_data"]
                else "no real-user data yet") + f"; lab score {ps['lab_score']}"
        rows.append(("Core Web Vitals", "Flag" if bad or (ps["lab_score"] or 100) < 50 else "OK", note))
    else:
        rows.append(("Core Web Vitals", "Check by hand", (ps or {}).get("error") or "pagespeed.web.dev on phone, or rerun with --psi"))
    nv = [p for p in pages if not p["viewport"]]
    rows.append(("Mobile layout", "Flag" if nv else "Check by hand", f"no viewport tag: {where(nv)}" if nv else "viewport tag set; look at it in Chrome at 390px"))
    ins = [p for p in pages if p["insecure_assets"]]
    hb = not site["http_redirects_to_https"] or ins
    add("HTTPS", hb, "; ".join(x for x in ["http:// doesn't redirect to https://" if not site["http_redirects_to_https"] else "",
                                         f"http:// assets on {where(ins)}" if ins else ""] if x),
        "redirects to https, no mixed content" + ("" if site["hsts"] else "; no HSTS header (optional)"))
    urls = [u for u in dict.fromkeys(smap + [p["url"] for p in pages]) if not ASSET_RE.search(u)]
    sl = [(u, slug_issues(u)) for u in urls]; sl = [x for x in sl if x[1]]
    add("URL slugs", sl, f"{len(sl)}/{len(urls)} URLs: " + "; ".join(f"{urllib.parse.urlparse(u).path} ({', '.join(i)})" for u, i in sl[:4]), f"{len(urls)} URLs clean")
    og = [p for p in pages if not p["og_image"]]
    ogb = site.get("og_home_status") not in (None, 200)
    add("OG image", og or ogb, (f"missing on {where(og)}" if og else "") + (f"; homepage og:image returns {site['og_home_status']}" if ogb else ""), "set on every sampled page")
    gsc = any(p["gsc_meta"] for p in pages)
    rows.append(("Search Console verified", "Check by hand", "google-site-verification tag found; confirm access with the owner" if gsc
                 else "no meta tag (DNS verification can't be seen); ask the owner"))
    rows.append(("llms.txt", "Optional", "present" if site["llms_txt"] else "not present; Google says it isn't needed"))
    order = [g for g, _ in BASICS_GROUPS]
    return sorted(rows, key=lambda r: order.index(basics_group(r[0])) if basics_group(r[0]) in order else len(order))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url"); ap.add_argument("--city", default=""); ap.add_argument("--service", default="")
    ap.add_argument("--pages", type=int, default=8); ap.add_argument("--out", default=".")
    ap.add_argument("--gbp-url", default="", help="the website link shown on the Business Profile")
    ap.add_argument("--psi", action="store_true", help="ask PageSpeed Insights for phone Core Web Vitals (slow)")
    ap.add_argument("--links", type=int, default=60, help="max internal links to test for broken links")
    a = ap.parse_args()
    base = a.url if a.url.startswith("http") else "https://" + a.url
    host = urllib.parse.urlparse(base).netloc.replace("www.", "")
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)

    robots, declared, tried, smap = sitemap_urls(base)
    http = fetch("http://" + urllib.parse.urlparse(base).netloc + "/")
    site = {
        "checked": time.strftime("%Y-%m-%d %H:%M"), "base": base, "city": a.city, "service": a.service,
        "robots_status": robots.get("status"),
        "robots_lists_sitemap": bool(re.search(r"(?im)^sitemap:", robots.get("text", ""))),
        "robots_blocks_all": bool(re.search(r"(?ims)user-agent:\s*\*\s*(?:\n(?!user-agent).*)*?\n\s*disallow:\s*/\s*$", robots.get("text", ""))),
        "sitemaps_declared": declared, "sitemaps_read": tried, "sitemap_url_count": len(smap),
        "http_redirects_to_https": (http.get("final_url") or "").startswith("https"),
        "hsts": False,
        "llms_txt": fetch(urllib.parse.urljoin(base, "/llms.txt")).get("status") == 200,
        "ai_bots_blocked": ai_blocked(robots.get("text", "")),
    }
    if a.gbp_url:
        g = fetch(a.gbp_url)
        site["gbp_link"] = {"url": a.gbp_url, "status": g.get("status"), "final_url": g.get("final_url")}
    home = check_page(base, host, a.city, a.service)
    def key(u):
        x = urllib.parse.urlparse(u); return (x.netloc.replace("www.", ""), x.path.rstrip("/"), x.query)
    seen, pool = {key(home["final_url"] or base), key(base)}, []
    for u in smap + home["_internal"]:
        if key(u) in seen or ASSET_RE.search(u): continue
        seen.add(key(u)); pool.append(u)
    picks = [u for u in pool if any(k in u.lower() for k in KEY_WORDS)]
    picks += sorted((u for u in pool if u not in picks), key=lambda u: (u.count("/"), len(u)))
    pages = [home] + [check_page(u, host, a.city, a.service) for u in picks[: max(0, a.pages - 1)]]
    site["hsts"] = bool(fetch(base).get("headers", {}).get("Strict-Transport-Security"))
    found_links = list(dict.fromkeys(l for p in pages for l in p.pop("_internal", [])
                                     if not re.search(r"^(mailto|tel):", l, re.I)))
    links = probe_all(found_links[: a.links])
    images = probe_all(list(dict.fromkeys(i for p in pages for i in p.pop("_imgs", [])))[:25])
    if home["og_image_url"]: site["og_home_status"] = probe(home["og_image_url"]).get("status")
    if a.psi: site["psi"] = psi(base)
    checks = site_basics(site, pages, links, images, smap, a)

    all_phones = sorted({x for p in pages for v in p["phones"].values() for x in v})
    titles = [p["title"] for p in pages if p["title"]]
    flags = []
    if site["robots_blocks_all"]: flags.append("robots.txt blocks every crawler")
    if not site["sitemap_url_count"]: flags.append("no readable sitemap")
    if not site["http_redirects_to_https"]: flags.append("http:// does not redirect to https://")
    if len(all_phones) > 1: flags.append(f"more than one phone number across pages/schema: {all_phones}")
    if len(set(titles)) < len(titles): flags.append("duplicate page titles")
    biz = [b for p in pages for b in p["business_schema"]]
    if not biz: flags.append("no LocalBusiness/Organization schema on sampled pages")
    for b in biz:
        if "LocalBusiness" in str(b.get("@type")) or "Organization" not in str(b.get("@type")):
            if not b.get("address"): flags.append(f"business schema ({b.get('@type')}) has no address (Google requires name + address)")
        if b.get("aggregateRating"): flags.append("schema puts aggregateRating on their own business (Google won't show self-review stars)")
    broken = [l for l in links if not l["status"] or l["status"] >= 400]
    if broken: flags.append(f"broken internal links: {', '.join(l['url'] + ' (' + str(l['status']) + ')' for l in broken[:8])}")
    if site["ai_bots_blocked"]: flags.append(f"robots.txt blocks AI crawlers: {', '.join(site['ai_bots_blocked'])}")
    if site.get("gbp_link"):
        g = site["gbp_link"]; gh = urllib.parse.urlparse(g["final_url"] or "").netloc.replace("www.", "")
        if g["status"] != 200: flags.append(f"Business Profile website link returns {g['status']}")
        if gh and gh != host: flags.append(f"Business Profile website link forwards to another domain ({gh}): top negative factor")
    if not any(p["map_links"] or p["map_embed"] for p in pages): flags.append("no link or embed to a Google Maps listing")
    for p in pages:
        tag = p["url"]
        if p["status"] != 200: flags.append(f"{tag}: status {p['status']} {p.get('error') or ''}".strip())
        if "noindex" in (p["robots_meta"] + p["x_robots"]).lower(): flags.append(f"{tag}: noindex")
        if len(p["h1"]) != 1: flags.append(f"{tag}: {len(p['h1'])} H1 tags")
        if not p["title"]: flags.append(f"{tag}: no title")
        elif not 25 <= p["title_len"] <= 65: flags.append(f"{tag}: title {p['title_len']} chars")
        if not p["description"]: flags.append(f"{tag}: no meta description")
        if not p["canonical"]: flags.append(f"{tag}: no canonical")
        if not p["viewport"]: flags.append(f"{tag}: no mobile viewport")
        if p["words"] < 250: flags.append(f"{tag}: short page ({p['words']} words); check it answers the buyer, no magic word count")
        if p["images_no_alt"]: flags.append(f"{tag}: {p['images_no_alt']}/{p['images']} images missing alt")
        if a.city and not p["mentions"].get("city"): flags.append(f"{tag}: city '{a.city}' never mentioned")
    if a.city and not home["in_title"].get("city"): flags.append(f"homepage title lacks city '{a.city}'")
    if a.service and not home["in_title"].get("service"): flags.append(f"homepage title lacks service '{a.service}'")

    data = {"site": site, "flags": flags, "basics": [{"group": basics_group(c), "check": c, "status": st, "note": n} for c, st, n in checks],
            "links_checked": links, "images_checked": images, "pages": pages}
    (out / "site-check.json").write_text(json.dumps(data, indent=2, ensure_ascii=False))
    md = [f"# Site check: {base}", f"Checked {site['checked']}. Sample: {len(pages)} pages. "
          f"Sitemap URLs: {site['sitemap_url_count']}. llms.txt: {'yes' if site['llms_txt'] else 'no'} (optional). "
          f"AI crawlers blocked: {', '.join(site['ai_bots_blocked']) or 'none'}.", "",
          "## Flags (verify before reporting)"] + [f"- {f}" for f in flags or ["none"]] + [
          "", "## Site basics (references/site-basics.md)", "", "| Group | Check | Status | Note |", "|---|---|---|---|"] + [
          f"| {basics_group(c)} | {c} | {st} | {n.replace('|', '/')} |" for c, st, n in checks] + ["", "## Pages", "",
          "| URL | Status | Title (len) | H1 | Words | Schema | City in title |", "|---|---|---|---|---|---|---|"]
    for p in pages:
        md.append(f"| {p['url']} | {p['status']} | {p['title'][:60]} ({p['title_len']}) | {(p['h1'] or [''])[0][:50]} | "
                  f"{p['words']} | {', '.join(p['schema_types'])[:40]} | {p['in_title'].get('city', '-')} |")
    (out / "site-check.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    sys.exit(main())
