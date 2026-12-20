# snoozey-seo

A Claude Code skill for SEO and local SEO. It checks whether a local business can be found, gets chosen and gets booked, then gives a dated fix plan with how to do each fix and how to check it worked.

Free, from [snoozey](https://snoozeyai.com). More free skills: [snoozey-skills](https://github.com/lukedlsantos/snoozey-skills).

## Who it is for

Web designers, agencies and freelancers who sell websites or local SEO and want a repeatable audit with proof, instead of a generic report.

## What it does

- Runs a read-only site check (`site_check.py`): robots.txt, sitemap, key pages, title, description, H1, canonical, noindex, schema, phone and address, and the site basics grouped as Reachable, Readable, Quick on a phone and Shareable and verified, each marked OK, Flag, Check by hand or Optional.
- Reviews three gates in order, Found, Chosen and Booked, with a checklist marked Open, Narrow, Shut or Unverified and no made-up scores. The profile setup in the first gate runs six items, from primary category to directory listings.
- Measures rankings as a customer in the client's town sees them (`local_rank.py`), and a Google Maps ranking grid (`map_grid.py`).
- Finds which page covers each service and town (`page_coverage.py`) and builds a ranked queue of searches with points and a booking-reach figure (`keyword_plan.py`).
- Asks an AI assistant what it says about the business (`ai_answers.py`).
- Every claim in the playbook is tagged to a source. It never edits a site or account, and it never suggests fake reviews, keyword-stuffed names or bought links.

## See it work

What you get when you use it:

- `site-check.md` and `site-check.json`: what each page tells Google and customers, plus the site basics table.
- A dated report (`seo-<yyyy-mm-dd>.md`) with a line for each gate, the checklist, a fix plan grouped into this week, by day 30, by day 90 and a monthly rhythm, the unknowns, and an evidence log.
- A client deck built with snoozey-docs: a three-gate map, evidence slides for the gates that are not open, and a dated 90-day roadmap.
- A ranking grid rendered as an SVG map when you run `map_grid.py` with a Google Maps key.

## Install

Clone the repo and copy the skill folder into Claude Code's skills folder:

```sh
git clone https://github.com/lukedlsantos/snoozey-seo.git
cp -R snoozey-seo/snoozey-seo ~/.claude/skills/
```

To use it in one project only, copy it into `.claude/skills/` inside that project instead. Start a new Claude Code session so the skill is picked up.

## Requirements

- Claude Code.
- Python 3.9 or newer. The scripts use the standard library only.
- Google Chrome for the checks done by eye in the browser (Business Profile, results from the client's town). Optional.
- Keys are optional. Nothing needs one to start. Optional measurements read them from environment variables, or from a `.env.local` file in the folder you run the script from. The scripts never print a key or write one anywhere.

| Variable | Unlocks |
| --- | --- |
| `APIFY_API_TOKEN` | `local_rank.py`: Google Maps and Google positions as seen from the client's town |
| `GEMINI_API_KEY` | `ai_answers.py`: what an AI assistant says about the business |
| `GOOGLE_MAPS_API_KEY` | `map_grid.py`: a ranking grid from the Places API |
| `DATAFORSEO_LOGIN, DATAFORSEO_PASSWORD` | `keyword_plan.py --dataforseo`: search volumes |
| `PSI_API_KEY` | `site_check.py --psi`: PageSpeed Insights without rate limits |

Every paid or quota-limited call shows its estimated cost first (`--dry-run`, or `map_grid.py plan` for the Maps grid) and refuses to run above a small limit unless you add `--yes`. Prices in the scripts are estimates, so check each service's current pricing.

## Works with other skills

- [snoozey-docs](https://github.com/lukedlsantos/snoozey-docs): builds the client deck described in `references/client-deck.md`. Without it you still get the report, only the deck step needs it.
- [snoozey-design](https://github.com/lukedlsantos/snoozey-design): builds the sites this skill checks before launch.

The scripts and the report work on their own.

## Make it yours

The profile setup, the site basics and the playbook are plain Markdown in `references/`. Edit them to match how you work. The sources list shows where each claim comes from. A brand-free edition for partner agencies is available on request.

## Tests

Five test files cover the scripts with mocked network calls, so they run without keys or internet: AI answer grading, keyword queue scoring, local rank matching and cost limits, the Maps grid and page coverage.

```sh
python3 -m unittest discover -s tests -v
```

## More snoozey skills

Website skills:

- [snoozey-design](https://github.com/lukedlsantos/snoozey-design): design, build and check a website
- [snoozey-website-samples](https://github.com/lukedlsantos/snoozey-website-samples): five page styles, your picks, a local review hub
- [snoozey-quiet-minimal](https://github.com/lukedlsantos/snoozey-quiet-minimal): quiet minimal homepages
- [snoozey-showcase-video](https://github.com/lukedlsantos/snoozey-showcase-video): a cinematic video of a finished site
- [snoozey-docs](https://github.com/lukedlsantos/snoozey-docs): proposals, one-pagers and decks

Other skills:

- [snoozey-reels](https://github.com/lukedlsantos/snoozey-reels)
- [snoozey-carousel](https://github.com/lukedlsantos/snoozey-carousel)
- [snoozey-captions](https://github.com/lukedlsantos/snoozey-captions)
- [snoozey-gtm](https://github.com/lukedlsantos/snoozey-gtm)
- [snoozey-capcut-editor](https://github.com/lukedlsantos/snoozey-capcut-editor)
- [snoozey-reel-copy](https://github.com/lukedlsantos/snoozey-reel-copy)
- [reanimate-snoozey](https://github.com/lukedlsantos/reanimate-snoozey)
- [snoozey-humanizer](https://github.com/lukedlsantos/snoozey-humanizer)

## Licence

MIT, copyright snoozey. Third-party parts keep their own licences; see [NOTICE.md](NOTICE.md).
