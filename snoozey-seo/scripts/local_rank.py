#!/usr/bin/env python3
"""Google Maps and Google search positions as seen from one town, through Apify.

Google ranks local results partly by where the searcher is. This script asks
Apify's public scrapers to search as if from the town you name, then reports
where the business shows up.

Usage:
  python3 local_rank.py run --name "Riverside Plumbing Co" --domain riversideplumbing.example
      --location "Springfield, Illinois, USA" --maps-query "plumber" --maps-query "drain cleaning"
      --google-query "plumber springfield il" [--depth 10] [--only maps|google|both]
      [--config config.json] [--out audit/rankings] [--dry-run] [--yes] [--refresh]
  python3 local_rank.py plan   (same flags as run)         show the calls and the estimated cost; spends nothing
  python3 local_rank.py summarize --out audit/rankings      rebuild summary.md from raw/ (free)

Key: APIFY_API_TOKEN in the environment (or in a .env.local file in the
folder you run it from). Each search is a paid call: run with --dry-run first.
A real run starts only with --yes, or when the estimate is at or below
--auto-approve-usd (default 0.50).

--config is a JSON file with any of: name, aliases, domains, location,
maps_queries, google_queries, depth, only. Command-line flags win.

Actors used (public, pay per result):
  compass~crawler-google-places   Google Maps
  apify~google-search-scraper     Google search
Raw responses go to <out>/raw/. A rerun reuses them for free; --refresh fetches again.
An empty response is a FAILED fetch (often a location spelling the actor
could not place), not "not ranking". Positions are a sample from one place on one day.
"""
import argparse, base64, csv, datetime, json, math, os, re, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path

# ---- Prices: check current pricing. These are estimates only. ----------------
MAPS_USD_BASE_PER_SEARCH = 0.01     # actor start plus the search itself
MAPS_USD_PER_PLACE = 0.004          # so about 0.05 at depth 10 and 0.09 at depth 20
GOOGLE_USD_PER_PAGE = 0.01          # one results page of about 10 links
DEFAULT_AUTO_APPROVE_USD = 0.50
# ------------------------------------------------------------------------------

API = "https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items"
MAPS_ACTOR = "compass~crawler-google-places"
GOOGLE_ACTOR = "apify~google-search-scraper"
TOKEN_ENV = "APIFY_API_TOKEN"
TIMEOUT = 300
UULE_KEYS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
COUNTRY_NAMES = {"usa": "United States", "us": "United States", "u.s.": "United States", "u.s.a.": "United States",
                 "uk": "United Kingdom", "gb": "United Kingdom", "uae": "United Arab Emirates"}


# ------------------------------------------------------------------ keys and costs
def read_key(name):
    """Environment first, then a .env.local file in the current folder (parent folders are not searched)."""
    value = os.environ.get(name, "").strip()
    if value:
        return value
    for folder in [Path.cwd().resolve()]:
        env = folder / ".env.local"
        if not env.is_file():
            continue
        for line in env.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line.startswith("export "):
                line = line[7:].strip()
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                if k.strip() == name and v.strip().strip("'\""):
                    return v.strip().strip("'\"")
    return ""


def maps_cost(depth):
    return MAPS_USD_BASE_PER_SEARCH + MAPS_USD_PER_PLACE * depth


def google_pages(depth):
    return max(1, math.ceil(depth / 10))


def cost_gate(calls, usd, dry_run, yes, limit):
    print(f"Plan: {calls} search(es) to fetch, about US${usd:.2f} (estimate, check current pricing).")
    if dry_run:
        print("Dry run: nothing was spent.")
        return False
    if calls == 0:
        return True
    if yes or usd <= limit:
        return True
    print(f"Stopped: the estimate is above --auto-approve-usd {limit:.2f}. Show it to the user, "
          "then rerun with --yes.", file=sys.stderr)
    sys.exit(2)


# ------------------------------------------------------------------ helpers
def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:60] or "x"


def norm_name(text):
    text = (text or "").lower().replace("&", " and ")
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    drop = {"the", "llc", "inc", "ltd", "co", "company", "corp", "pty", "plc"}
    return " ".join(w for w in text.split() if w not in drop)


def host_of(url):
    if not url:
        return ""
    if "//" not in url:
        url = "http://" + url
    host = urllib.parse.urlparse(url).netloc.lower().split(":")[0]
    return host[4:] if host.startswith("www.") else host


def is_client(title, url, names, domains):
    """True when the title matches a name or alias, or the URL host is one of the domains."""
    host = host_of(url)
    for d in domains:
        d = host_of(d)
        if d and (host == d or host.endswith("." + d)):
            return True
    t = " " + norm_name(title) + " "
    for n in names:
        n = norm_name(n)
        if n and (t.strip() == n or (len(n.split()) >= 2 and (" " + n + " ") in t)):
            return True
    return False


def uule(location):
    """Google's location parameter for a canonical name such as "Springfield,Illinois,United States"."""
    parts = [p.strip() for p in location.split(",") if p.strip()]
    if parts:
        parts[-1] = COUNTRY_NAMES.get(parts[-1].lower(), parts[-1])
    canonical = ",".join(parts)
    encoded = base64.b64encode(canonical.encode("utf-8")).decode("ascii")
    return "w+CAIQICI" + UULE_KEYS[len(canonical.encode("utf-8")) % len(UULE_KEYS)] + encoded


def country_code(location):
    last = location.split(",")[-1].strip().lower()
    table = {"united states": "us", "usa": "us", "us": "us", "united kingdom": "gb", "uk": "gb",
             "australia": "au", "canada": "ca", "new zealand": "nz", "ireland": "ie", "philippines": "ph",
             "south africa": "za", "india": "in", "singapore": "sg"}
    return table.get(last, "us")


def call_actor(actor, payload, token):
    """POST to Apify and return the dataset items (a list)."""
    req = urllib.request.Request(
        API.format(actor=actor), data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8") or "[]")
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", "replace")[:200] if hasattr(err, "read") else ""
        hint = {401: "token missing or wrong", 402: "Apify credit used up", 403: "token not allowed",
                429: "rate limited, wait and rerun"}.get(err.code, "")
        raise RuntimeError(f"Apify HTTP {err.code} {hint}: {detail}".strip())
    return data if isinstance(data, list) else []


def maps_payload(query, location, depth):
    return {"searchStringsArray": [query], "locationQuery": location, "maxCrawledPlacesPerSearch": depth,
            "language": "en", "skipClosedPlaces": False}


def google_payload(query, location, depth):
    return {"queries": query, "resultsPerPage": 10, "maxPagesPerQuery": google_pages(depth),
            "countryCode": country_code(location), "languageCode": "en", "locationUule": uule(location),
            "mobileResults": False, "saveHtml": False, "saveHtmlToKeyValueStore": False}


def raw_path(out, engine, query, location):
    return out / "raw" / f"{engine}-{slug(query)}--{slug(location)}.json"


def have_raw(out, engine, query, location, depth):
    """True when a saved response exists and was fetched at this depth or deeper."""
    path = raw_path(out, engine, query, location)
    if not path.is_file():
        return False
    try:
        return int(json.loads(path.read_text(encoding="utf-8")).get("depth") or 0) >= depth
    except (ValueError, json.JSONDecodeError):
        return False


# ------------------------------------------------------------------ reading results
def read_maps(items, depth, names, domains):
    places = [i for i in items if isinstance(i, dict) and i.get("title")][:depth]
    if not places:
        return {"status": "FAILED", "position": None, "top": [], "questions": []}
    position = None
    for idx, p in enumerate(places, 1):
        if is_client(p.get("title"), p.get("website") or "", names, domains):
            position = idx
            break
    top = [{"name": p.get("title"), "rating": p.get("totalScore"), "reviews": p.get("reviewsCount")}
           for p in places[:3]]
    return {"status": "ok", "position": position, "top": top, "questions": []}


def read_google(items, depth, names, domains):
    pages = [i for i in items if isinstance(i, dict)]
    pages.sort(key=lambda i: ((i.get("searchQuery") or {}).get("page") or 1))
    organic, questions = [], []
    for page in pages:
        organic.extend(r for r in page.get("organicResults") or [] if isinstance(r, dict))
        for q in page.get("peopleAlsoAsk") or []:
            text = q.get("question") if isinstance(q, dict) else None
            if text and text not in questions:
                questions.append(text)
    organic = organic[:depth]
    if not organic:
        return {"status": "FAILED", "position": None, "top": [], "questions": questions}
    position = None
    for idx, r in enumerate(organic, 1):
        if is_client(r.get("title"), r.get("url") or "", names, domains):
            position = idx
            break
    top = [{"name": r.get("title"), "url": r.get("url")} for r in organic[:3]]
    return {"status": "ok", "position": position, "top": top, "questions": questions}


# ------------------------------------------------------------------ config
def load_config(args):
    cfg = {}
    if getattr(args, "config", None):
        path = Path(args.config)
        if not path.is_file():
            sys.exit(f"--config file not found: {path}")
        try:
            cfg = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as err:
            sys.exit(f"--config is not valid JSON: {err}")
    saved = Path(args.out) / "config.json"
    if not cfg and args.cmd == "summarize" and saved.is_file():
        cfg = json.loads(saved.read_text(encoding="utf-8"))

    def pick(flag, key, default):
        value = getattr(args, flag, None)
        return value if value not in (None, []) else cfg.get(key, default)

    out = {
        "name": pick("name", "name", ""),
        "aliases": pick("alias", "aliases", []),
        "domains": pick("domain", "domains", []),
        "location": pick("location", "location", ""),
        "maps_queries": pick("maps_query", "maps_queries", []),
        "google_queries": pick("google_query", "google_queries", []),
        "depth": int(pick("depth", "depth", 10)),
        "only": pick("only", "only", "both"),
    }
    if out["only"] not in ("maps", "google", "both"):
        sys.exit("only must be maps, google or both.")
    if not 1 <= out["depth"] <= 100:
        sys.exit("--depth must be between 1 and 100.")
    return out


def wanted(cfg):
    jobs = []
    if cfg["only"] in ("maps", "both"):
        jobs += [("maps", q) for q in cfg["maps_queries"]]
    if cfg["only"] in ("google", "both"):
        jobs += [("google", q) for q in cfg["google_queries"]]
    return jobs


# ------------------------------------------------------------------ commands
def summarize(out, cfg):
    names = [cfg["name"], *cfg["aliases"]]
    rows = []
    for engine, query in wanted(cfg):
        path = raw_path(out, engine, query, cfg["location"])
        if not path.is_file():
            rows.append({"engine": engine, "query": query, "status": "not fetched", "position": None,
                         "top": [], "questions": [], "fetched": ""})
            continue
        saved = json.loads(path.read_text(encoding="utf-8"))
        reader = read_maps if engine == "maps" else read_google
        row = reader(saved.get("items") or [], cfg["depth"], names, cfg["domains"])
        row.update(engine=engine, query=query, fetched=saved.get("fetched", ""))
        rows.append(row)

    def place(r):
        if r["status"] != "ok":
            return r["status"]
        return str(r["position"]) if r["position"] else f"not in top {cfg['depth']}"

    lines = [f"# Local rankings: {cfg['name'] or 'business'}", "",
             f"Measured as a searcher in **{cfg['location']}**, top {cfg['depth']} results. "
             "One place, one day: a sample, not a promise.", "",
             "| Engine | Search | Position | Top 3 |", "|---|---|---|---|"]
    for r in rows:
        tops = []
        for t in r["top"]:
            bits = [str(t.get("name") or "?")]
            if t.get("rating") is not None:
                bits.append(f"{t['rating']}*")
            if t.get("reviews") is not None:
                bits.append(f"{t['reviews']} reviews")
            tops.append(" ".join(bits))
        lines.append(f"| {r['engine']} | {r['query']} | {place(r)} | {'; '.join(tops) or '-'} |")
    failed = [r for r in rows if r["status"] == "FAILED"]
    if failed:
        lines += ["", "**Failed fetches.** These came back empty. That means the fetch failed (often the "
                  "location spelling), not that the business doesn't rank. Check the spelling "
                  '("Town, State, Country") and rerun with --refresh:', ""]
        lines += [f"- {r['engine']}: {r['query']}" for r in failed]
    paa = [r for r in rows if r["engine"] == "google" and r["questions"]]
    if paa:
        lines += ["", "## People also ask", ""]
        for r in paa:
            lines.append(f"**{r['query']}**")
            lines += [f"- {q}" for q in r["questions"]]
            lines.append("")
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.md").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    with open(out / "summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["engine", "query", "location", "status", "position", "top1", "top2", "top3"])
        for r in rows:
            names_top = [str(t.get("name") or "") for t in r["top"]] + ["", "", ""]
            w.writerow([r["engine"], r["query"], cfg["location"], r["status"], r["position"] or "", *names_top[:3]])
    return rows


def cmd_run(args):
    cfg = load_config(args)
    if not cfg["location"]:
        sys.exit('Give --location, spelled "Town, State, Country" (e.g. "Springfield, Illinois, USA").')
    if not (cfg["name"] or cfg["domains"]):
        sys.exit("Give --name or --domain so the business can be found in the results.")
    jobs = wanted(cfg)
    if not jobs:
        sys.exit("No searches: add --maps-query and/or --google-query (or check --only).")
    out = Path(args.out)
    todo = [(e, q) for e, q in jobs if args.refresh or not have_raw(out, e, q, cfg["location"], cfg["depth"])]
    usd = sum(maps_cost(cfg["depth"]) if e == "maps" else GOOGLE_USD_PER_PAGE * google_pages(cfg["depth"])
              for e, q in todo)
    if len(todo) < len(jobs):
        print(f"{len(jobs) - len(todo)} search(es) already saved in raw/; reused for free.")
    if not cost_gate(len(todo), usd, args.dry_run, args.yes, args.auto_approve_usd):
        return 0
    token = read_key(TOKEN_ENV) if todo else ""
    if todo and not token:
        sys.exit(f"{TOKEN_ENV} is not set. Put it in the environment or a .env.local file.")
    out.mkdir(parents=True, exist_ok=True)
    (out / "config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    (out / "raw").mkdir(exist_ok=True)
    problems = 0
    for engine, query in todo:
        payload = (maps_payload if engine == "maps" else google_payload)(query, cfg["location"], cfg["depth"])
        actor = MAPS_ACTOR if engine == "maps" else GOOGLE_ACTOR
        print(f"Fetching {engine}: {query} ...")
        try:
            items = call_actor(actor, payload, token)
        except Exception as err:
            problems += 1
            print(f"  failed: {err}", file=sys.stderr)
            continue
        record = {"engine": engine, "query": query, "location": cfg["location"], "depth": cfg["depth"],
                  "fetched": datetime.datetime.now().isoformat(timespec="seconds"), "input": payload, "items": items}
        raw_path(out, engine, query, cfg["location"]).write_text(json.dumps(record, indent=1), encoding="utf-8")
        if not items:
            print("  empty response: counted as a FAILED fetch, not as 'not ranking'.")
    summarize(out, cfg)
    print(out / "summary.md")
    return 1 if problems else 0


def cmd_summarize(args):
    cfg = load_config(args)
    out = Path(args.out)
    if not cfg["location"]:
        sys.exit(f"No settings: pass the same flags or --config as the run, or keep {out / 'config.json'}.")
    if not (out / "raw").is_dir():
        sys.exit(f"No raw/ folder in {out}. Run the 'run' command first.")
    summarize(out, cfg)
    print(out / "summary.md")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    helps = {"run": "fetch searches and summarise", "plan": "show the calls and the estimated cost; spends nothing",
             "summarize": "rebuild summary.md for free"}
    for name in ("run", "plan", "summarize"):
        p = sub.add_parser(name, help=helps[name])
        p.add_argument("--config", help="JSON file with the same settings")
        p.add_argument("--name", help="business name as shown on Google")
        p.add_argument("--alias", action="append", default=[], help="another spelling of the name (repeatable)")
        p.add_argument("--domain", action="append", default=[], help="the business website domain (repeatable)")
        p.add_argument("--location", help='"Town, State, Country", e.g. "Springfield, Illinois, USA"')
        p.add_argument("--maps-query", action="append", default=[], help="short service term, no town (repeatable)")
        p.add_argument("--google-query", action="append", default=[], help="Google search (repeatable)")
        p.add_argument("--depth", type=int, help="how many results to read (default 10)")
        p.add_argument("--only", choices=["maps", "google", "both"])
        p.add_argument("--out", default="rankings")
        if name in ("run", "plan"):
            p.add_argument("--dry-run", action="store_true", help="show calls and cost; spend nothing")
            p.add_argument("--yes", action="store_true", help="approve the estimated cost")
            p.add_argument("--auto-approve-usd", type=float, default=DEFAULT_AUTO_APPROVE_USD)
            p.add_argument("--refresh", action="store_true", help="fetch again even if raw/ has it")
    args = ap.parse_args(argv)
    if args.cmd == "plan":
        args.dry_run = True
    return cmd_run(args) if args.cmd in ("run", "plan") else cmd_summarize(args)


if __name__ == "__main__":
    sys.exit(main())
