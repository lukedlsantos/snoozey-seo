# Measuring demand and rankings

Five scripts in `scripts/` put numbers on a business's search presence. This file covers the rules they share, then each script as the question it answers. Read it before you run any of them.

## Ground rules

### What it costs

1. Always rehearse first: `--dry-run`, or `map_grid.py plan`. It prints the number of calls and the estimated cost and spends nothing.
2. If the whole job comes to 3 USD or less, go ahead, adding `--yes` when the script asks.
3. Above 3 USD in total, stop. Show the user the estimate and wait for an answer.

A real run exits with code 2 and refuses to start when its estimate is above `--auto-approve-usd` and `--yes` was not given. Saved raw responses are reused, so a rerun pays only for what is missing. Each script keeps its prices in one block at the top, marked "check current pricing", and every estimate it prints says so.

### Keys

Keys live in environment variables. A script also reads a `.env.local` file in the folder you run it from (parent folders are not searched). No script prints a key, writes one into its output or saves one. Never commit `.env.local`.

| Env var | Unlocks | Free or paid | Needs `--yes` |
|---|---|---|---|
| (none) | `page_coverage.py` | Free | Never |
| `APIFY_API_TOKEN` | `local_rank.py`: Maps and Google positions from a town | Paid per result; the free plan has a small monthly credit | When the estimate is above `--auto-approve-usd` (default 0.50) |
| `GEMINI_API_KEY` | `ai_answers.py`: does Gemini name the business | Free tier, rate limited | Only if you raise the price constants |
| `DATAFORSEO_LOGIN` and `DATAFORSEO_PASSWORD` | `keyword_plan.py --dataforseo`: missing search volumes | Paid per request | When the estimate is above `--auto-approve-usd` |
| `GOOGLE_MAPS_API_KEY` | `map_grid.py`: the Maps grid | IDs-only searches use the free SKU; `find` is a cheap paid call [G-places] | When the estimate is above `--auto-approve-usd` |

### Where results go

One audit folder per business, one subfolder per script. Pass the subfolder with `--out`, and read the `.md` file first; the CSV and JSON files are for sorting and charts.

```
<audit>/
  rankings/    local_rank.py      summary.md, summary.csv, config.json, raw/
  grid/        map_grid.py        <query>.json, <query>.svg, summary.md, raw/
  answers/     ai_answers.py      answers.md, summary.md, raw/
  coverage/    page_coverage.py   pages.csv, coverage.csv, towns.csv, report.md
  keywords/    keyword_plan.py    keyword_plan.md, keyword_plan.csv, raw/
```

### Always measure from the client's town

Google weighs relevance, distance and prominence [G-rank], and distance is measured from the person searching. A search from your desk shows your desk's results. "Near me" typed in another city or country says nothing about the client's customers. These scripts search as if from the client's town or from points around the office. Always state where and when: "measured from Springfield, Illinois on 2026-03-02".

## Question 1: where do they rank? (`local_rank.py`)

Positions in Google Maps and Google search, as a searcher in the client's town sees them.

```
python3 scripts/local_rank.py run --config rankings.json --out <audit>/rankings --dry-run
python3 scripts/local_rank.py run --config rankings.json --out <audit>/rankings --yes
python3 scripts/local_rank.py summarize --out <audit>/rankings
```

A minimal `rankings.json`:

```json
{
  "name": "Riverside Plumbing Co",
  "aliases": ["Riverside Plumbing"],
  "domains": ["riversideplumbing.example"],
  "location": "Springfield, Illinois, USA",
  "maps_queries": ["plumber", "drain cleaning"],
  "google_queries": ["plumber springfield il", "drain cleaning springfield"],
  "depth": 10
}
```

Write the location as "Town, State, Country". Maps queries are short service terms without a town, since the location already places the searcher. `--only maps` or `--only google` runs one side. A Maps search costs about 0.05 USD at depth 10 and 0.09 USD at depth 20; one page of ten Google results about 0.01 USD (estimates, check current pricing).

Reading `summary.md`:
- **Position** is matched by the business's name, an alias or its domain. "not in top 10" means it was absent from the results read.
- **FAILED** means the response came back empty. That is a failed fetch, usually a location spelling the scraper could not place, and it is not evidence of a poor ranking. Fix the spelling and rerun with `--refresh`.
- **Top 3** lists the businesses to beat, with rating and review count for Maps.
- **People also ask** gives real questions to answer on the matching page.

Raw responses are kept in `raw/`, and `summarize` rebuilds the summary from them for free, so you can adjust aliases or domains without paying again.

## Question 2: how far does their reach go? (`map_grid.py`)

A grid of points around the office, with the business's position at each point, much like the paid geo-grid tools.

```
python3 scripts/map_grid.py find "Riverside Plumbing Co Springfield IL"
python3 scripts/map_grid.py plan --center-lat 39.7817 --center-lng -89.6501 --grid-size 7 \
  --radius-miles 5 --query plumber --query "drain cleaning"
python3 scripts/map_grid.py scan --place-id <id from find> --center-lat 39.7817 --center-lng -89.6501 \
  --grid-size 7 --radius-miles 5 --query plumber --query "drain cleaning" --out <audit>/grid
python3 scripts/map_grid.py render <audit>/grid/plumber.json --html
```

`find` prints the place ID, name, address and coordinates; use the business's own coordinates as the centre. `--grid-size` is the points per side (3, 5, 7 or 9) and `--radius-miles` the distance from the centre to the edge. Each point runs one Text Search per query, biased to a small circle around the point, and asks only for place IDs, which keeps it in the free SKU [G-places]. `--depth` reads up to 20 results per point, the most one call returns.

Reading it:
- `summary.md` gives, per search, how many points have the business on the podium (1-3), on the first page (1-10) or unlisted, the mean rank where it is listed, and a **Reach** percentage: the share of points on the first page.
- `render` draws an SVG with one circle per point, coloured by band (1-3, 4-10, 11-20, unlisted), the position inside, and the centre ringed. `--accent`, `--mid`, `--low`, `--unlisted`, `--ink` and `--bg` set the colours to match a deck. It uses no map tiles and no network.

Say these three things whenever a grid is shown:
- **A floor.** The Places API ranks differently from the Google Maps app, so its positions understate or differ from what a customer sees.
- **Keep tools apart.** Never set these numbers beside another grid tool's, or beside an earlier grid from a different tool.
- **Reach, not demand.** A grid shows how far the business is visible. It says nothing about how many people search.

### First-time setup for the Places API key

1. Open the Google Cloud console and create a project for this work.
2. Link a billing account. The API needs one, even when the calls fall inside the free usage.
3. Set a small budget alert on that billing account (for example 5 USD), so a mistake can't run up a bill unnoticed.
4. In APIs and Services, enable **Places API (New)**. The older "Places API" is a different product.
5. In Credentials, create an API key. Restrict it to Places API (New), and to your IP address if you can.
6. Put it in the environment as `GOOGLE_MAPS_API_KEY`, or in `.env.local`.
7. Test it with `map_grid.py find "<business name and town>"`.

If `find` returns HTTP 403, Places API (New) is not enabled for the key's project, billing is not linked, or the key's restrictions block it. If Python reports an SSL certificate error on macOS, run the "Install Certificates.command" that comes with python.org installs (in the Python folder under Applications), then try again.

## Question 3: do AI assistants name them? (`ai_answers.py`)

Asks the buyer's questions and checks whether the answer names the business.

```
python3 scripts/ai_answers.py --questions questions.txt --name "Riverside Plumbing Co" \
  --alias "Riverside Plumbing" --domain riversideplumbing.example --runs 2 --search \
  --out <audit>/answers
```

Write 4 to 6 questions a real buyer would type, such as "Who is the best plumber in Springfield, Illinois?". `--search` turns on Google Search grounding, so each answer comes with the pages it used. The default model name may be retired; pass `--model` with a current one if the call fails with 404.

The free tier is rate limited. The script waits `--pause` seconds (6 by default) between calls. On HTTP 429 it stops, keeps every answer so far and says what is saved; rerun later to continue.

Reading it:
- `summary.md` shows, for each question and run, whether the business is **named**, **where** (first, middle or late), and whether a cited source is on the business's own domain.
- `answers.md` holds every answer in full with its sources. Read a few, and note which other businesses and directories are named, because those sources feed the answers.

Answers change from run to run. Report "named in 3 of 8 answers", never a ranking.

## Question 4: which page serves each search? (`page_coverage.py`)

A free crawl that shows which page on the site is built around each service and each town.

```
python3 scripts/page_coverage.py --site https://riversideplumbing.example \
  --terms services.txt --towns "Springfield, Shelbyville, Capital City" --out <audit>/coverage
```

`services.txt` holds one search term per line, such as `drain cleaning` or `water heater repair`: the client's own services, nothing else. The script obeys robots.txt, reads the sitemap (or follows links when there is none) and fetches up to `--max-pages` pages (120 by default). Add `--delay 1` on small or slow hosts.

Each term gets a placement on each page, and the report shows the best one:
- **owned**: the term is in the title or H1 and in one more of title, H1 and URL. That page is built for it.
- **featured**: it appears in the title, H1, URL or an H2, but not strongly. Often the page to improve.
- **passing** or **absent**: the term is only in body text, or nowhere. No page is built for it, so it is a candidate for a new page if the search is worth it.

Other sections of `report.md`:
- **Overlap** appears when two or more pages are built around the same term. Pick one to own it and point the others at it.
- **Towns never named in a title, H1 or URL** lists towns the client serves but never names in those places.
- **Light HTML** lists pages with under 60 words of text in the raw HTML. They may be assembled in the browser, so check them in Chrome before calling them thin.

## Question 5: which searches deserve a page? (`keyword_plan.py`)

Turns a keyword list into a ranked build queue. It works offline unless you add DataForSEO.

```
python3 scripts/keyword_plan.py --csv planner-export.csv --brand-term riverside \
  --exclude-term jobs --exclude-term salary --service "drain cleaning" --service plumber \
  --town Springfield --town-optional --out <audit>/keywords
```

The input is a CSV with a `keyword` column and an optional `volume` column, or a Google Keyword Planner export as it comes (ranges such as "100 - 1K" are kept, and the low end is used for ordering). The script drops branded searches and excluded words. With `--service` it keeps only searches that name a listed service. With `--town` it keeps only searches naming a listed town; add `--town-optional` to keep searches with no town as well. It cannot recognise other towns, so read the list and add them as `--exclude-term`. It stops above `--max-searches` (50) unless you pass `--force`, which keeps the list focused.

`--dataforseo` fills in missing volumes, up to 1000 keywords per request. It is paid, so rehearse with `--dry-run`.

How each search is scored:
- **Job.** The wording says what the searcher wants done: `book` (a provider booked: service plus place, emergency, repair, quote), `price` (what it costs), `choose` (pick between providers: best, reviews, vs) or `learn` (know-how: how to, what is, DIY). This is a first pass from the words alone.
- **Points.** The job's weight (book 8, price 5, choose 4, learn 1) times a volume band from 1 (unmeasured or no data) to 5 (10,000 a month or more). The queue is sorted by points.
- **Volume.** A bare 0 or 10 is printed as "unmeasured" and a blank as "no data". Tools round small local searches down, so neither means nobody types the search.

**Booking reach** is the headline figure. Pass your measured positions as `--ranked-csv` (columns `keyword,position`, from `local_rank.py` or Search Console) and the report states "Booking reach: X of Y booking searches (Z%)", counting the booking searches where the business sits at or above `--reach-within` (default 10). Without positions there is no reach figure.

## From numbers to pages

1. **Start from Search Console when you can.** Its queries are what people really typed, with real clicks. Use keyword tools to fill the gaps.
2. **Work the queue from the top.** A booking search for a service the client sells beats a larger learning search, because the searcher is about to hire. Take choosing and pricing searches next, and learning searches only when the client wants guides.
3. **Check the live results.** The job label is a guess. If Google shows directories, guides or a map pack for a search, that is what it rewards, so plan the page to match.
4. **Cluster before building.** If the live results for two searches show mostly the same pages, one page can serve both. Give each cluster one page about one service, or one service in one town, with roughly 400 to 500 words of specific text: what the job involves, local details, price ranges if the client shares them, real photos, reviews and the questions buyers ask. Link it from the menu or a service hub.
5. **Avoid doorway pages.** Many near-copies that swap only the town name are spam under Google's policies [G-spam]. A town page needs real local content or should not exist. Fewer, better pages win.
6. **Stay inside the client's work.** The queue only covers services they offer in places they serve. Never add anything else.
7. **Respect small numbers.** An unmeasured or no-data search can still bring booked jobs. Report it as "unmeasured", not "no demand".

Sources: G-rank, G-spam and G-places in `references/sources.md`.
