---
name: snoozey-seo
description: SEO and local SEO review for any business website. Checks whether the business can be found, gets chosen and gets booked, across the site, Google Business Profile, reviews, listings and AI search, then gives a dated fix plan. Use for "SEO analysis", "SEO audit", "local SEO", "check their SEO", "why don't they show on Google Maps", "how do we rank them", "SEO status", "GBP audit", or a site and a question about what SEO work it needs. Also the website basics checklist ("SEO checklist", "pre-launch SEO check"), including your own builds before launch; search volume and keyword research with rankings measured from the client's town; a Google Maps ranking grid ("grid scan", "geo grid"); and the client SEO deck in the snoozey look. Free checks and free accounts only; it never edits sites or accounts.
---

# snoozey SEO

A local business earns work only if three things happen in a row. This skill checks each one and fixes them in that order.

| Gate | The question | Where the evidence comes from |
|---|---|---|
| **1. Found** | Can search engines and maps list this business for the work it wants? | Site check, Business Profile, page coverage, directories |
| **2. Chosen** | When it is listed, does a searcher pick it over the others? | Reviews, photos, activity, links and mentions, AI answers |
| **3. Booked** | Does the visit turn into a call, a form or a visit? | Phone and form paths, phone speed, offer clarity, tracking |

A shut gate wastes the work behind it. Review work does nothing for a site that tells Google not to index it, and a faster form does nothing for a business nobody can find. So the plan always starts at the first gate that is not open.

## What to read

- `references/profile-setup.md`: the six profile and page setup items used in gate 1, in the order they depend on each other.
- `references/site-basics.md`: the website-side checks, grouped as Reachable, Readable, Quick on a phone and Shareable and verified, used in gates 1 and 3.
- `references/playbook.md`: how local results are ranked, the biggest risks, and how to check and improve each item. Every claim in it is tagged to `references/sources.md`: Google's own pages first, then the Whitespark 2026 survey, Sterling Sky tests and BrightLocal's 2026 review survey. Expert survey factors are opinions, so write "local SEO experts rank this first", never "Google ranks on this".
- `references/demand-and-rankings.md`: the five scripts for volume, rankings from the client's town, page coverage, the Maps grid and AI answers. Read it before running any of them.
- `references/client-deck.md`: how a client-facing report is built. Read it before making one.

Read the playbook, profile-setup and site-basics before the first review in a session. When a client asks "says who?", answer from `sources.md`.

## Inputs

The website address is enough to start. Work out the rest from the site:
- business name, main service, and city or service area;
- storefront (customers come in) or service-area business (staff go out);
- the 3 to 6 towns where they really work;
- who the buyer is.

Ask only when the main service or the city cannot be found on the site. A Business Profile link, screenshots or Search Console data turn "unverified" rows into facts, so use them when given.

## Depth

- **Snapshot** (default for a prospect): the site check, the homepage plus 3 to 5 key pages, the Business Profile if it is visible, two or three searches measured from their town with `local_rank.py` (cents of credit; Chrome instead when there is no key), and one competitor. Roughly 30 minutes of agent work.
- **Full review** (a client, or when asked for "full"): all three gates, up to 15 pages, page coverage for every service and town, the search queue from `keyword_plan.py`, a Maps grid for the two or three money searches, the top three Maps competitors, citations, reviews and AI answers. Build the client report when the result goes to the client.
- **Pre-launch pass** (a site you built, before it is shared): run the site check on the preview link, go through `references/site-basics.md`, fix the flags in the build, and run it again. Previews are `noindex` on purpose, so that one flag is expected until launch; rerun on the live domain. Skip the Business Profile unless asked.

## Run order

1. **Site check.**
   `python3 scripts/site_check.py <url> --city "<city>" --service "<main service>" [--gbp-url <website link on their profile>] [--psi] --out <project>/review/seo-<yyyy-mm-dd>`
   It reads robots.txt, the sitemap and a sample of pages, and writes `site-check.md` and `site-check.json`. Its "Site basics" table groups the checks and marks each OK, Flag, Check by hand or Optional; it tests up to 60 internal links and 25 images. `--psi` asks PageSpeed Insights for phone Core Web Vitals; without a free `PSI_API_KEY` Google often answers 429, so use pagespeed.web.dev by hand. Treat each flag as a lead: open the page and confirm it before you report it.
2. **Risks.** Go through "Biggest risks" in the playbook: a profile link that forwards to another domain, a service-area business showing its address, a service area over about two hours' drive, a keyword-stuffed name, duplicate profiles, a virtual office, AI-made photos. Any hit goes to the top of the plan.
3. **Business Profile.** Search the business name plus city on Google Maps in Chrome (a new tab, closed afterwards). Record the primary category (shown under the name), services, service area or address, hours, phone, website link, photo count, review count and rating, newest review dates, owner replies, posts and Q&A. Extra categories are not public, so mark them "needs owner access" unless you have it. A profile that cannot be found is the biggest finding.
4. **Rankings from their town.** Run `local_rank.py plan`, then `run --only maps`, then `--only google`, for two or three service searches. These positions are what a customer in that town sees. With no `APIFY_API_TOKEN`, search "<service> <city>" in Chrome and label it "in a search from <where you are> on <date>". Distance changes local results, so a far-away search is a sample, never a ranking. Take the top three Maps results and note each one's primary category, rating, review count and whether its site has a page for that service and town.
5. **Reach on the map.** For a full review, run `map_grid.py plan`, then `scan`, for the two or three money searches.
6. **Pages.** For a full review, run `page_coverage.py` with the client's services and towns.
7. **Consistency.** Name, address and phone must match on the site, the schema, the profile and the main directories. List every mismatch and where you saw it.
8. **Reviews.** Count, rating, newest date, how many in the last 90 days, reply rate and tone, and whether reviews name the service and town. BrightLocal 2026 benchmarks: 68% of customers want 4 stars or more, 74% count only the last 3 months, 89% expect replies.
9. **AI search.** For a full review or on request, run `ai_answers.py` with 4 to 6 buyer questions and 2 runs. Add ChatGPT, Perplexity or Google AI Mode in Chrome for "best <service> in <city>" if you can. Note whether the answers name the business and which sources they cite.
10. **Search queue.** For a full review, run `keyword_plan.py` on a keyword export, check the list, then open the live results for each search you plan to act on.

## Gate checklist

Mark each row **Open** (working), **Narrow** (works, with gaps), **Shut** (blocking), or **Unverified** (say why). Never invent number scores.

**Gate 1, Found**

| Row | What good looks like |
|---|---|
| Risks | Nothing from the risk list; profile verified and live |
| Indexing | No `noindex` or robots block on pages that should rank; sitemap present |
| Primary category | Matches the main money service, worded as customers search |
| Other categories and services | Every real service line has a category, and every service under it is ticked or added |
| Address and service area | Only real places; real address if they have one; pin on the building |
| Pages | One real, unique page per main service and per main town (`page_coverage.py`) |
| Directories and consistency | Main directories claimed and filled once, same name, address and phone |

**Gate 2, Chosen**

| Row | What good looks like |
|---|---|
| Reviews | Count and pace compare well with the top three; replies; service and town named |
| Profile activity | Real photos, recent posts, answered Q&A, correct regular and holiday hours |
| Links and mentions | Local links, chamber, suppliers, sponsors, press |
| AI answers | Named by AI assistants; on "best of" lists; the site states facts an assistant can quote |
| Search reach | Booking reach from `keyword_plan.py` (share of booking searches where they appear on page one) |

**Gate 3, Booked**

| Row | What good looks like |
|---|---|
| Phone and form path | Tap-to-call on every page, a visible form or booking link, phone number matches the profile |
| Phone speed and layout | Core Web Vitals pass on a phone; nothing overflows or hides the button |
| Offer clarity | The service, the place, the proof and the next step are clear in the first screen |
| Tracking | Profile link tagged; calls and form sends can be counted |

## Fix plan

1. Order by gate first: everything shut in gate 1, then gate 2, then gate 3. Inside the profile setup, follow its own order (S1 to S6), since a wrong primary category outweighs everything below it.
2. Inside a gate, order by payoff against effort. For new or reworked pages, use the queue from `keyword_plan.py`: booking searches with the most points first.
3. For each fix write: what to change and where; why, tied to what you saw; effort (quick, half a day, ongoing) and who does it (you, or the owner when it needs their login); and how you will know it worked (for example, grid reach for "<service> <town>" after four weeks, or profile calls).

Group the fixes by when they land: **This week**, **By day 30**, **By day 90**, and **Monthly rhythm**. Keep to what the evidence supports. "Limited opportunity here" is a valid finding.

## Write-up

Save `seo-<yyyy-mm-dd>.md` beside the site check in the project's `review/` folder (or wherever deliverables live when there is no project). Its parts, in order:
1. The gate line: one sentence each for Found, Chosen and Booked, with the status.
2. The checklist.
3. The fix plan.
4. Unknowns, and which access would settle them (profile manager, Search Console, Analytics).
5. Evidence log: date, URL or search, what was seen.

**Client report.** Anything a client or prospect sees is a deck in the snoozey look, built with `snoozey-docs` and shaped as `references/client-deck.md` describes: the three-gate map, one evidence slide per gate that is not open, a dated 90-day roadmap, and a close with what you need from them and how you measured. Open the HTML and keep editing until the owner says to convert; print the PDF only then. A prospect's snapshot can stay in the `.md`. Never send, upload or host the deck.

Write in short sentences and plain words, and run a polish pass on anything a client will read. Never name clients who asked to stay anonymous. Don't promise rankings. Never claim traffic, search volume or rank positions you did not measure. Say "measured from <town> on <date>" for script positions and "in a search from <where you are> on <date>" for Chrome checks. Show volume with its source, and call a 0 or 10 reading "unmeasured", never "no demand".

## Limits

- Read only. Never log into a client's Business Profile, change listings, post reviews, submit forms or contact the business.
- Free accounts by default: the Apify free plan (a small monthly credit shared by Maps and Google), the Gemini free tier, the free Places API quota behind `map_grid.py`, and free grid trackers and Search Console when the owner gives access. DataForSEO and other paid credits only when asked. Run `--dry-run` first (`map_grid.py plan` for the grid); go ahead at 3 USD or less in total, otherwise show the estimate and ask. Keys live in environment variables (see the README) and are never printed or committed.
- Never suggest fake or paid reviews, review gating, staff reviews, keyword-stuffed business names, fake addresses, virtual offices, bought links or bulk town-swap pages. Google bans them (suspensions, manual actions) and the FTC can fine fake-review schemes.
