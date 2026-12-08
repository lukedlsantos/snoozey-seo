#!/usr/bin/env python3
"""Turn a keyword list into a ranked build queue of searches. Offline unless --dataforseo.

Usage:
  python3 keyword_plan.py --csv keywords.csv --out audit/keywords
      [--brand-term riverside] [--exclude-term jobs --exclude-term salary]
      [--service "drain cleaning" --service plumber] [--town Springfield] [--town-optional]
      [--max-searches 50] [--force] [--ranked-csv positions.csv] [--reach-within 10]
      [--dataforseo [--dfs-location "United States"] [--dry-run] [--yes]]

Input CSV: a "keyword" column and an optional "volume" column. A Google Keyword
Planner export also works: the title rows above the table are skipped, and
"Avg. monthly searches" ranges such as "100 – 1K" are kept as text, with the
low end used for ordering. UTF-16 tab-separated exports are read too.

Filters:
  --brand-term     drop searches containing it (branded searches)
  --exclude-term   drop searches containing it (jobs, salary, free, ...)
  --service        when given, keep only searches that name one of them
  --town           when given, keep only searches that name one of them
                   (--town-optional also keeps searches that name no listed town;
                   other towns can't be spotted automatically, so read the list)

Each search is given a "search job" from its wording, meaning what the person
typing it is trying to get done:
  book     get a provider booked (service plus place, emergency, repair, quote)
  price    find out what it costs (cost, price, pricing, how much)
  choose   pick between providers (best, reviews, vs, top rated, compare)
  learn    pick up know-how (how to, what is, why, DIY)
Wording is only a first pass; the live results decide. Each search also earns
opportunity points: the weight of its job (book 8, price 5, choose 4, learn 1)
times a volume band from 1 to 5. The queue is sorted by points, then volume.

The headline figure is booking reach: of the searches whose job is "book", how
many show the business at or above --reach-within (default 10) in your own
measured positions (--ranked-csv). Without positions the figure is left out.

--dataforseo fills in missing volumes through the DataForSEO Google Ads search
volume endpoint (env DATAFORSEO_LOGIN and DATAFORSEO_PASSWORD). It is paid:
--dry-run shows the cost; a real run needs --yes unless the estimate is at or
below --auto-approve-usd (default 0.50).

Writes keyword_plan.md and keyword_plan.csv into --out.
"""
import argparse, base64, csv, io, json, os, re, sys, urllib.error, urllib.request
from pathlib import Path

# ---- Prices: check current pricing. These are estimates only. ----------------
DATAFORSEO_USD_PER_REQUEST = 0.075   # one search_volume/live task, up to 1000 keywords
DEFAULT_AUTO_APPROVE_USD = 0.50
# ------------------------------------------------------------------------------

DFS_URL = "https://api.dataforseo.com/v3/keywords_data/google_ads/search_volume/live"
DFS_BATCH = 1000
DFS_MAX_WORDS, DFS_MAX_CHARS = 10, 80
JOB_WEIGHT = {"book": 8, "price": 5, "choose": 4, "learn": 1}
LEARN_WORDS = re.compile(r"\b(how to|how do|how does|what is|what are|what does|why|diy|do it yourself|tutorial)\b")
PRICE_WORDS = re.compile(r"\b(cost|costs|price|prices|pricing|how much|quote|quotes|estimate|rates)\b")
CHOOSE_WORDS = re.compile(r"\b(best|review|reviews|rated|top rated|vs|versus|compare|comparison|top \d+|"
                          r"list of|ranked)\b")
READOUT_MINIMUMS = (0, 10)   # what the volume tools print for searches they cannot size


# ------------------------------------------------------------------ reading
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


def decode(raw):
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    if raw[:3] == b"\xef\xbb\xbf":
        return raw[3:].decode("utf-8")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def parse_number(text):
    """'1K' -> 1000, '1,200' -> 1200, '2.5M' -> 2500000; None if not a number."""
    t = (text or "").strip().lower().replace(",", "").replace(" ", "")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([km]?)", t)
    if not m:
        return None
    return int(round(float(m.group(1)) * {"": 1, "k": 1000, "m": 1_000_000}[m.group(2)]))


def parse_volume(text):
    """Returns (low end as int or None, display text). Ranges keep their text."""
    text = (text or "").strip()
    if not text or text in ("-", "--", "n/a", "N/A"):
        return None, ""
    parts = re.split(r"\s*[–—-]\s*", text)
    if len(parts) == 2 and all(parts):
        low = parse_number(parts[0])
        return low, text
    return parse_number(text), text


def read_rows(path):
    """Keyword rows as dicts with keyword, volume (int or None) and volume_text."""
    text = decode(Path(path).read_bytes())
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        cells = [c.strip().strip('"').lower() for c in re.split(r"[\t,]", line)]
        if "keyword" in cells:
            start = i
            break
    if start is None:
        sys.exit(f"No 'keyword' column found in {path}.")
    body = "\n".join(lines[start:])
    delim = "\t" if lines[start].count("\t") > lines[start].count(",") else ","
    reader = csv.DictReader(io.StringIO(body), delimiter=delim)
    fields = {f.strip().lower(): f for f in reader.fieldnames or []}
    kcol = fields["keyword"]
    vcol = next((fields[k] for k in ("volume", "avg. monthly searches", "search volume", "avg monthly searches")
                 if k in fields), None)
    rows, seen = [], set()
    for row in reader:
        kw = re.sub(r"\s+", " ", (row.get(kcol) or "").strip())
        if not kw or kw.lower() in seen:
            continue
        seen.add(kw.lower())
        low, shown = parse_volume(row.get(vcol, "") if vcol else "")
        rows.append({"keyword": kw, "volume": low, "volume_text": shown, "source": "csv" if shown else ""})
    return rows


# ------------------------------------------------------------------ filtering and search jobs
def words(text):
    out = []
    for w in re.findall(r"[a-z0-9]+", (text or "").lower().replace("'", "")):
        if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.append(w)
    return out


def mentions(text, term):
    t = words(term)
    return bool(t) and (" " + " ".join(t) + " ") in (" " + " ".join(words(text)) + " ")


def search_job(keyword):
    """What the searcher is trying to get done, from the wording alone."""
    low = keyword.lower()
    if LEARN_WORDS.search(low):
        return "learn"
    if CHOOSE_WORDS.search(low):
        return "choose"
    if PRICE_WORDS.search(low):
        return "price"
    return "book"


def apply_filters(rows, brand, exclude, services, towns, town_optional):
    kept, dropped = [], []
    for r in rows:
        kw = r["keyword"]
        reason = ""
        if any(mentions(kw, b) or b.lower() in kw.lower() for b in brand):
            reason = "branded"
        elif any(mentions(kw, e) for e in exclude):
            reason = "excluded term"
        elif services and not any(mentions(kw, s) for s in services):
            reason = "not a listed service"
        elif towns and not town_optional and not any(mentions(kw, t) for t in towns):
            reason = "not a listed town"
        if reason:
            dropped.append((kw, reason))
            continue
        r["town"] = next((t for t in towns if mentions(kw, t)), "")
        r["job"] = search_job(kw)
        kept.append(r)
    return kept, dropped


def unsized(r):
    """True when the tool printed a bare 0 or 10, which it uses for searches it cannot size (ranges are real readings)."""
    return r["volume"] in READOUT_MINIMUMS and not re.search(r"\d\s*[–—-]\s*\d", r.get("volume_text") or "")


def volume_label(r):
    if r["volume"] is None:
        return "no data"
    if unsized(r):
        return "unmeasured"
    return r["volume_text"] or str(r["volume"])


def volume_band(r):
    """1 (unmeasured or no data) to 5 (10,000 a month or more), from the low end of the reading."""
    v = r["volume"]
    if v is None or unsized(r):
        return 1
    return 2 if v < 100 else 3 if v < 1000 else 4 if v < 10000 else 5


def points(r):
    return JOB_WEIGHT[r["job"]] * volume_band(r)


def build_queue(rows):
    """Highest opportunity points first; ties go to the larger reading, then the alphabet."""
    return sorted(rows, key=lambda r: (-points(r), r["volume"] is None, -(r["volume"] or 0), r["keyword"].lower()))


# ------------------------------------------------------------------ DataForSEO
def dfs_ready(keyword):
    return len(keyword) <= DFS_MAX_CHARS and len(keyword.split()) <= DFS_MAX_WORDS


def fetch_volumes(keywords, location, language, login, password, raw_dir):
    """Volumes from DataForSEO, one request per batch of up to 1000 keywords."""
    auth = base64.b64encode(f"{login}:{password}".encode("utf-8")).decode("ascii")
    found = {}
    raw_dir.mkdir(parents=True, exist_ok=True)
    for n in range(0, len(keywords), DFS_BATCH):
        batch = keywords[n:n + DFS_BATCH]
        body = [{"keywords": batch, "location_name": location, "language_code": language}]
        req = urllib.request.Request(DFS_URL, data=json.dumps(body).encode("utf-8"), method="POST",
                                     headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            raise RuntimeError(f"DataForSEO HTTP {err.code}" + (" (check login and password)" if err.code == 401 else ""))
        (raw_dir / f"dataforseo-{n // DFS_BATCH + 1}.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
        for task in data.get("tasks") or []:
            if task.get("status_code") != 20000:
                raise RuntimeError(f"DataForSEO task error {task.get('status_code')}: {task.get('status_message')}")
            for item in task.get("result") or []:
                if item.get("keyword") is not None:
                    found[item["keyword"].lower()] = item.get("search_volume")
    return found


def cost_gate(calls, usd, dry_run, yes, limit):
    print(f"Plan: {calls} DataForSEO request(s), about US${usd:.2f} (estimate, check current pricing).")
    if dry_run:
        print("Dry run: nothing was spent.")
        return False
    if calls == 0 or yes or usd <= limit:
        return True
    print(f"Stopped: the estimate is above --auto-approve-usd {limit:.2f}. Show it to the user, "
          "then rerun with --yes.", file=sys.stderr)
    sys.exit(2)


# ------------------------------------------------------------------ ranked positions
def read_ranked(path):
    p = Path(path)
    if not p.is_file():
        sys.exit(f"--ranked-csv file not found: {p}")
    reader = csv.DictReader(io.StringIO(decode(p.read_bytes())))
    fields = {f.strip().lower(): f for f in reader.fieldnames or []}
    if "keyword" not in fields or "position" not in fields:
        sys.exit("--ranked-csv needs the columns keyword,position.")
    out = {}
    for row in reader:
        kw = (row.get(fields["keyword"]) or "").strip().lower()
        pos = (row.get(fields["position"]) or "").strip()
        out[kw] = int(pos) if pos.isdigit() and int(pos) > 0 else None
    return out


# ------------------------------------------------------------------ outputs
def write_outputs(out, rows, dropped, ranked, within, total_in):
    out.mkdir(parents=True, exist_ok=True)
    booking = [r for r in rows if r["job"] == "book"]
    with open(out / "keyword_plan.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["keyword", "job", "points", "volume", "volume_low", "volume_source", "town", "position"])
        for r in rows:
            pos = ranked.get(r["keyword"].lower()) if ranked is not None else None
            w.writerow([r["keyword"], r["job"], points(r), volume_label(r), "" if r["volume"] is None else r["volume"],
                        r.get("source", ""), r.get("town", ""), pos or ""])
    lines = ["# Build queue", "",
             f"{len(rows)} search(es) kept out of {total_in}; {len(booking)} of them are booking searches.", ""]
    if ranked is not None:
        reached = sum(1 for r in booking if (ranked.get(r["keyword"].lower()) or 0) and ranked[r["keyword"].lower()] <= within)
        pct = round(100 * reached / len(booking)) if booking else 0
        lines += [f"**Booking reach: {reached} of {len(booking)} booking searches ({pct}%)** at position {within} "
                  "or better, from your own measured positions.", ""]
    lines += ["The job comes from the wording alone, so it is a first pass. Open the live results for any "
              "search you act on.", "",
              "Points are the job's weight (book 8, price 5, choose 4, learn 1) times a volume band from 1 to 5.", "",
              "A volume of \"unmeasured\" means the tool printed 0 or 10, and \"no data\" means it printed nothing. "
              "Tools round small local searches down, so neither one means nobody types the search.", "",
              "| Search | Job | Points | Volume | Town |", "|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['keyword']} | {r['job']} | {points(r)} | {volume_label(r)} | {r.get('town') or '-'} |")
    if dropped:
        lines += ["", f"## Dropped ({len(dropped)})", ""] + [f"- {k}: {why}" for k, why in dropped]
    (out / "keyword_plan.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out / "keyword_plan.md", out / "keyword_plan.csv"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", required=True, help="keyword CSV or Keyword Planner export")
    ap.add_argument("--brand-term", action="append", default=[])
    ap.add_argument("--exclude-term", action="append", default=[])
    ap.add_argument("--service", action="append", default=[])
    ap.add_argument("--town", action="append", default=[])
    ap.add_argument("--town-optional", action="store_true", help="also keep searches that name no listed town")
    ap.add_argument("--max-searches", type=int, default=50)
    ap.add_argument("--force", action="store_true", help="allow more than --max-searches")
    ap.add_argument("--ranked-csv", help="your measured positions: columns keyword,position")
    ap.add_argument("--reach-within", type=int, default=10, help="position that counts as reached (default 10)")
    ap.add_argument("--dataforseo", action="store_true", help="fetch missing volumes (paid)")
    ap.add_argument("--dfs-location", default="United States", help="DataForSEO location_name")
    ap.add_argument("--dfs-language", default="en", help="DataForSEO language_code")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--auto-approve-usd", type=float, default=DEFAULT_AUTO_APPROVE_USD)
    ap.add_argument("--out", default="keywords")
    args = ap.parse_args(argv)

    if not Path(args.csv).is_file():
        sys.exit(f"--csv file not found: {args.csv}")
    rows = read_rows(args.csv)
    total = len(rows)
    rows, dropped = apply_filters(rows, args.brand_term, args.exclude_term, args.service, args.town,
                                  args.town_optional)
    if not rows:
        sys.exit("No searches left after the filters.")
    if len(rows) > args.max_searches and not args.force:
        print(f"{len(rows)} searches is more than --max-searches {args.max_searches}. Narrow the list "
              "(--service, --town, --exclude-term) or pass --force.", file=sys.stderr)
        return 1

    if args.dataforseo:
        missing = [r["keyword"] for r in rows if r["volume"] is None and dfs_ready(r["keyword"])]
        requests = (len(missing) + DFS_BATCH - 1) // DFS_BATCH
        if cost_gate(requests, requests * DATAFORSEO_USD_PER_REQUEST, args.dry_run, args.yes, args.auto_approve_usd):
            if missing:
                login, password = read_key("DATAFORSEO_LOGIN"), read_key("DATAFORSEO_PASSWORD")
                if not (login and password):
                    sys.exit("DATAFORSEO_LOGIN and DATAFORSEO_PASSWORD must both be set.")
                try:
                    found = fetch_volumes(missing, args.dfs_location, args.dfs_language, login, password,
                                          Path(args.out) / "raw")
                except Exception as err:
                    sys.exit(f"Volume lookup failed: {err}")
                for r in rows:
                    key = r["keyword"].lower()
                    if r["volume"] is None and key in found and found[key] is not None:
                        r["volume"], r["volume_text"], r["source"] = int(found[key]), str(found[key]), "dataforseo"
        elif args.dry_run:
            return 0

    ranked = read_ranked(args.ranked_csv) if args.ranked_csv else None
    for path in write_outputs(Path(args.out), build_queue(rows), dropped, ranked, args.reach_within, total):
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
