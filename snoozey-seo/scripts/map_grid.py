#!/usr/bin/env python3
"""A local-rank grid from Google Places API (New): where a business ranks across an area.

Usage:
  python3 map_grid.py find "Riverside Plumbing Co Springfield IL" [--dry-run]
  python3 map_grid.py plan --center-lat 39.78 --center-lng -89.65 --query plumber [--grid-size 7]
  python3 map_grid.py scan --place-id PLACE_ID --center-lat 39.78 --center-lng -89.65
                           --query plumber [--query "drain cleaning"] [--grid-size 7]
                           [--radius-miles 5] [--depth 20] [--out audit/grid] [--dry-run] [--yes]
  python3 map_grid.py render audit/grid/plumber.json [--html] [--accent "#1d4e89"]

Key: GOOGLE_MAPS_API_KEY in the environment (or a .env.local file in the
folder you run it from), with Places API (New) enabled.

scan lays a square grid (3, 5, 7 or 9 points a side) over the area, with the
edge --radius-miles from the centre. At every point it runs a Text Search for
each query, biased to a circle around that point, and asks only for place IDs
(the X-Goog-FieldMask is places.id). An IDs-only Text Search is billed under
the cheapest SKU, which has had a free allowance: check current pricing.
rank = position of the business's place ID in the list (1 = first), or empty.

Read the results as a floor. The Places API ranks differently from the Google
Maps app and from paid grid tools, so never compare these numbers with theirs.
A grid shows how far the business reaches from its office, not how many people
search.

Raw responses go to <out>/raw/; a rerun reuses them for free (--refresh to redo).
render draws a standalone SVG (and an HTML page with --html): no map tiles,
no network.
"""
import argparse, datetime, html, json, math, os, re, sys, time, urllib.error, urllib.request
from pathlib import Path

# ---- Prices: check current pricing. These are estimates only. ----------------
SEARCH_IDS_ONLY_USD_PER_CALL = 0.0   # Text Search, field mask places.id only (free SKU)
SEARCH_DETAILS_USD_PER_CALL = 0.032  # Text Search with name, address and location (find)
DEFAULT_AUTO_APPROVE_USD = 0.50
# ------------------------------------------------------------------------------

SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
KEY_ENV = "GOOGLE_MAPS_API_KEY"
EARTH_RADIUS_M = 6_371_008.8
METRES_PER_MILE = 1609.344
MAX_BIAS_M = 50_000
MIN_BIAS_M = 500
MAX_PAGE = 20
GRID_SIZES = (3, 5, 7, 9)
CAVEAT = ("Places API positions are a floor, not a mirror of the Google Maps app. Other grid tools use their own "
          "method, so keep each tool's grids apart and never compare them. A grid measures how far the business "
          "reaches, not how many people search.")


class Stop(Exception):
    pass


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


def cost_gate(calls, usd, dry_run, yes, limit):
    print(f"Plan: {calls} Places API call(s), about US${usd:.2f} (estimate, check current pricing).")
    if dry_run:
        print("Dry run: nothing was sent.")
        return False
    if calls == 0 or yes or usd <= limit:
        return True
    print(f"Stopped: the estimate is above --auto-approve-usd {limit:.2f}. Show it to the user, "
          "then rerun with --yes.", file=sys.stderr)
    sys.exit(2)


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:60] or "query"


# ------------------------------------------------------------------ geometry
def grid_points(lat, lng, size, radius_miles):
    """Points row by row from the north-west corner. The edge is radius_miles from the centre."""
    half = size // 2
    step_m = radius_miles * METRES_PER_MILE / half
    cos_lat = math.cos(math.radians(lat))
    points = []
    for row in range(size):
        for col in range(size):
            north_m = (half - row) * step_m
            east_m = (col - half) * step_m
            d_lat = math.degrees(north_m / EARTH_RADIUS_M)
            d_lng = math.degrees(east_m / (EARTH_RADIUS_M * cos_lat))
            points.append({"row": row, "col": col, "lat": round(lat + d_lat, 6), "lng": round(lng + d_lng, 6)})
    return points, step_m


def bias_radius(step_m):
    return int(min(MAX_BIAS_M, max(MIN_BIAS_M, step_m)))


# ------------------------------------------------------------------ API
def search(body, field_mask, key):
    req = urllib.request.Request(
        SEARCH_URL, data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "X-Goog-Api-Key": key, "X-Goog-FieldMask": field_mask})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as err:
        msg = ""
        try:
            msg = json.loads(err.read().decode("utf-8")).get("error", {}).get("message", "")
        except Exception:
            pass
        if err.code == 403:
            raise Stop(f"HTTP 403: Places API (New) is not enabled for this key's project, billing is not linked, "
                       f"or the key's restrictions block it. {msg[:160]}")
        if err.code == 429:
            raise Stop("HTTP 429: quota or rate limit reached. Wait and rerun; saved points are reused.")
        raise Stop(f"HTTP {err.code}: {msg[:200]}")
    except urllib.error.URLError as err:
        if "CERTIFICATE" in str(err).upper():
            raise Stop("SSL certificate error. On macOS with a python.org install, run "
                       "'Install Certificates.command' in the Python folder under Applications.")
        raise Stop(f"Network error: {err}")


def rank_of(place_id, data):
    ids = [p.get("id") for p in (data.get("places") or []) if isinstance(p, dict)]
    return ids.index(place_id) + 1 if place_id in ids else None


# ------------------------------------------------------------------ commands
def cmd_find(args):
    if not cost_gate(1, SEARCH_DETAILS_USD_PER_CALL, args.dry_run, args.yes, args.auto_approve_usd):
        return 0
    key = need_key()
    try:
        data = search({"textQuery": args.text, "pageSize": 5},
                      "places.id,places.displayName,places.formattedAddress,places.location", key)
    except Stop as err:
        sys.exit(str(err))
    places = data.get("places") or []
    if not places:
        print("No match. Try the name exactly as on Google Maps, plus the town.")
        return 1
    for p in places:
        loc = p.get("location") or {}
        print(f"{p.get('id')}\t{(p.get('displayName') or {}).get('text', '')}\t{p.get('formattedAddress', '')}\t"
              f"{loc.get('latitude')},{loc.get('longitude')}")
    return 0


def need_key():
    key = read_key(KEY_ENV)
    if not key:
        sys.exit(f"{KEY_ENV} is not set. See the Places API setup steps in demand-and-rankings.md.")
    return key


def check_grid_args(args):
    if args.grid_size not in GRID_SIZES:
        sys.exit("--grid-size must be 3, 5, 7 or 9.")
    if not 0 < args.radius_miles <= 50:
        sys.exit("--radius-miles must be above 0 and at most 50.")
    if not 1 <= args.depth <= MAX_PAGE:
        sys.exit(f"--depth must be 1 to {MAX_PAGE} (one Text Search page holds at most {MAX_PAGE}).")
    if not (-90 <= args.center_lat <= 90 and -180 <= args.center_lng <= 180):
        sys.exit("Centre latitude or longitude out of range.")
    if not args.query:
        sys.exit("Give at least one --query.")


def raw_file(out, query, point):
    return out / "raw" / slug(query) / f"r{point['row']}c{point['col']}.json"


def cmd_plan(args):
    check_grid_args(args)
    points, step_m = grid_points(args.center_lat, args.center_lng, args.grid_size, args.radius_miles)
    print(f"{args.grid_size}x{args.grid_size} grid, {step_m / METRES_PER_MILE:.2f} miles between points, "
          f"bias circle {bias_radius(step_m)} m.")
    for p in points:
        print(f"  r{p['row']}c{p['col']}  {p['lat']:.6f}, {p['lng']:.6f}")
    calls = len(points) * len(args.query)
    cost_gate(calls, calls * SEARCH_IDS_ONLY_USD_PER_CALL, True, False, args.auto_approve_usd)
    return 0


def cmd_scan(args):
    check_grid_args(args)
    if not args.place_id:
        sys.exit("Give --place-id (find it with: map_grid.py find \"<name and town>\").")
    out = Path(args.out)
    points, step_m = grid_points(args.center_lat, args.center_lng, args.grid_size, args.radius_miles)
    jobs = [(q, p) for q in args.query for p in points]
    todo = [(q, p) for q, p in jobs if args.refresh or not raw_file(out, q, p).is_file()]
    if len(todo) < len(jobs):
        print(f"{len(jobs) - len(todo)} point(s) already saved in raw/; reused for free.")
    if not cost_gate(len(todo), len(todo) * SEARCH_IDS_ONLY_USD_PER_CALL, args.dry_run, args.yes,
                     args.auto_approve_usd):
        return 0
    key = need_key() if todo else ""
    radius = bias_radius(step_m)
    status = 0
    for n, (query, point) in enumerate(todo):
        body = {"textQuery": query, "pageSize": args.depth,
                "locationBias": {"circle": {"center": {"latitude": point["lat"], "longitude": point["lng"]},
                                            "radius": radius}}}
        try:
            data = search(body, "places.id", key)
        except Stop as err:
            print(f"Stopped after {n} new call(s): {err}", file=sys.stderr)
            status = 1
            break
        path = raw_file(out, query, point)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"query": query, "point": point, "request": body, "response": data}), encoding="utf-8")
        if args.pause:
            time.sleep(args.pause)

    stamp = datetime.date.today().isoformat()
    results = []
    for query in args.query:
        grid = []
        for p in points:
            path = raw_file(out, query, p)
            rank = None
            if path.is_file():
                rank = rank_of(args.place_id, json.loads(path.read_text(encoding="utf-8")).get("response") or {})
            grid.append({**p, "rank": rank, "fetched": path.is_file()})
        result = {"query": query, "place_id": args.place_id, "date": stamp,
                  "center": {"lat": args.center_lat, "lng": args.center_lng},
                  "grid_size": args.grid_size, "radius_miles": args.radius_miles, "depth": args.depth,
                  "note": CAVEAT, "points": grid}
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{slug(query)}.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
        results.append(result)
        print(out / f"{slug(query)}.json")
    (out / "summary.md").write_text(summary_md(results), encoding="utf-8")
    print(out / "summary.md")
    return status


def stats(result):
    fetched = [p for p in result["points"] if p.get("fetched", True)]
    ranks = [p["rank"] for p in fetched if p["rank"]]
    first_page = sum(r <= 10 for r in ranks)
    return {"points": len(fetched), "podium": sum(r <= 3 for r in ranks), "first_page": first_page,
            "unlisted": len(fetched) - len(ranks), "mean_rank": round(sum(ranks) / len(ranks), 1) if ranks else None,
            "reach": round(100 * first_page / len(fetched)) if fetched else 0,
            "missing": len(result["points"]) - len(fetched)}


def summary_md(results):
    lines = ["# Map grid", "", CAVEAT, "",
             "| Search | Points read | Podium (1-3) | First page (1-10) | Unlisted | Mean rank when listed | Reach |",
             "|---|---|---|---|---|---|---|"]
    for r in results:
        s = stats(r)
        mean = s["mean_rank"] if s["mean_rank"] is not None else "-"
        lines.append(f"| {r['query']} | {s['points']} | {s['podium']} | {s['first_page']} | {s['unlisted']} "
                     f"| {mean} | {s['reach']}% |")
    lines += ["", f"Grid {results[0]['grid_size']}x{results[0]['grid_size']}, {results[0]['radius_miles']} miles "
              f"centre to edge, first {results[0]['depth']} results read, scanned {results[0]['date']}. "
              "Reach is the share of points where the business is on the first page (1-10)."] if results else []
    missing = [r["query"] for r in results if stats(r)["missing"]]
    if missing:
        lines += ["", "Some points were not fetched (the run stopped early): " + ", ".join(missing) + ". Rerun scan."]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ render
def text_colour(fill):
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", fill.strip())
    if not m:
        return "#111111"
    r, g, b = (int(m.group(1)[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return "#111111" if 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.55 else "#ffffff"


def render_svg(result, palette):
    size = result["grid_size"]
    cell, top, side, legend_h = 72, 96, 32, 72
    width = side * 2 + cell * size
    height = top + cell * size + legend_h
    depth = result.get("depth", 20)
    bands = [("1-3", palette["podium"]), ("4-10", palette["mid"]), (f"11-{depth}", palette["low"]),
             (f"not in first {depth}", palette["unlisted"])]

    def band(rank):
        if rank is None:
            return palette["unlisted"]
        return palette["podium"] if rank <= 3 else palette["mid"] if rank <= 10 else palette["low"]

    esc = html.escape
    title = f"{result['query']} - {result.get('date', '')}"
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
             f'height="{height}" font-family="system-ui, -apple-system, Segoe UI, sans-serif" role="img" '
             f'aria-label="{esc(title)}">',
             f"<title>{esc(title)}</title>",
             f'<rect width="{width}" height="{height}" fill="{palette["bg"]}"/>',
             f'<text x="{side}" y="40" font-size="22" font-weight="600" fill="{palette["ink"]}">{esc(result["query"])}</text>',
             f'<text x="{side}" y="66" font-size="13" fill="{palette["muted"]}">{esc(result.get("date", ""))} · '
             f'{size}x{size} grid · {result["radius_miles"]} mi centre to edge · Places API, a floor</text>']
    half = size // 2
    for p in result["points"]:
        cx = side + cell * p["col"] + cell / 2
        cy = top + cell * p["row"] + cell / 2
        fill = band(p["rank"])
        if p["row"] == half and p["col"] == half:
            parts.append(f'<circle cx="{cx}" cy="{cy}" r="32" fill="none" stroke="{palette["ink"]}" '
                         f'stroke-width="2" stroke-dasharray="4 3"/>')
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="26" fill="{fill}"/>')
        label = str(p["rank"]) if p["rank"] else ("-" if p.get("fetched", True) else "?")
        parts.append(f'<text x="{cx}" y="{cy + 5}" text-anchor="middle" font-size="15" font-weight="600" '
                     f'fill="{text_colour(fill)}">{label}</text>')
    y = top + cell * size + 30
    x = side
    for name, colour in bands:
        parts.append(f'<circle cx="{x + 8}" cy="{y}" r="8" fill="{colour}"/>')
        parts.append(f'<text x="{x + 22}" y="{y + 4}" font-size="13" fill="{palette["ink"]}">{name}</text>')
        x += 30 + 8 * len(name) + 24
    parts.append(f'<text x="{x}" y="{y + 4}" font-size="13" fill="{palette["muted"]}">dashed ring = centre</text>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def cmd_render(args):
    src = Path(args.scan)
    if not src.is_file():
        sys.exit(f"Scan file not found: {src}")
    try:
        result = json.loads(src.read_text(encoding="utf-8"))
        result["points"], result["grid_size"]
    except (json.JSONDecodeError, KeyError, TypeError):
        sys.exit(f"{src} is not a map_grid scan file.")
    for name in ("accent", "mid", "low", "unlisted", "ink", "bg"):
        if not re.fullmatch(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?", getattr(args, name)):
            sys.exit(f"--{name} must be a hex colour like #1d4e89.")
    palette = {"podium": args.accent, "mid": args.mid, "low": args.low, "unlisted": args.unlisted,
               "ink": args.ink, "bg": args.bg, "muted": "#6b7280"}
    svg = render_svg(result, palette)
    out = Path(args.out) if args.out else src.with_suffix(".svg")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg, encoding="utf-8")
    print(out)
    if args.html:
        page = out.with_suffix(".html")
        page.write_text(
            "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            f"<title>{html.escape(result['query'])} grid</title>"
            "<style>body {margin:0;padding:24px 16px;background:" + args.bg + ";color:" + args.ink + ";"
            "font-family:system-ui,sans-serif}main{max-width:720px;margin:0 auto}svg{width:100%;height:auto}"
            "p{font-size:14px;line-height:1.5}</style></head><body><main>\n"
            f"{svg}<p>{html.escape(CAVEAT)}</p>\n</main></body></html>\n", encoding="utf-8")
        print(page)
    return 0


def add_grid_flags(p, scan):
    p.add_argument("--center-lat", type=float, required=True)
    p.add_argument("--center-lng", type=float, required=True)
    p.add_argument("--grid-size", type=int, default=7, help="points per side: 3, 5, 7 or 9 (default 7)")
    p.add_argument("--radius-miles", type=float, default=5.0, help="centre to edge (default 5)")
    p.add_argument("--query", action="append", default=[], help="search term (repeatable)")
    p.add_argument("--depth", type=int, default=20, help="results read per point, at most 20")
    p.add_argument("--auto-approve-usd", type=float, default=DEFAULT_AUTO_APPROVE_USD)
    if scan:
        p.add_argument("--place-id", help="the business's place ID (from find)")
        p.add_argument("--out", default="grid")
        p.add_argument("--dry-run", action="store_true")
        p.add_argument("--yes", action="store_true")
        p.add_argument("--refresh", action="store_true", help="fetch again even if raw/ has it")
        p.add_argument("--pause", type=float, default=0.1, help="seconds between calls")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("find", help="look up a place ID")
    f.add_argument("text", help='business name and town, e.g. "Riverside Plumbing Co Springfield IL"')
    f.add_argument("--dry-run", action="store_true")
    f.add_argument("--yes", action="store_true")
    f.add_argument("--auto-approve-usd", type=float, default=DEFAULT_AUTO_APPROVE_USD)
    add_grid_flags(sub.add_parser("plan", help="show the grid and the cost; sends nothing"), scan=False)
    add_grid_flags(sub.add_parser("scan", help="run the grid"), scan=True)
    r = sub.add_parser("render", help="draw a scan as SVG")
    r.add_argument("scan", help="a <query>.json written by scan")
    r.add_argument("--out", help="SVG path (default: next to the scan file)")
    r.add_argument("--html", action="store_true", help="also write an HTML page around the SVG")
    r.add_argument("--accent", default="#1f3a5f", help="colour for ranks 1-3")
    r.add_argument("--mid", default="#6b8bb0", help="colour for ranks 4-10")
    r.add_argument("--low", default="#c3d0de", help="colour for ranks 11-20")
    r.add_argument("--unlisted", default="#e5e5e5", help="colour for points where the business is not listed")
    r.add_argument("--ink", default="#1a1a1a", help="text colour")
    r.add_argument("--bg", default="#ffffff", help="background colour")
    args = ap.parse_args(argv)
    return {"find": cmd_find, "plan": cmd_plan, "scan": cmd_scan, "render": cmd_render}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
