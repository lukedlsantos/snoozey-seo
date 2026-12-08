# Site basics

The 20 checks build on a public reel by Josh Hoeg (see `sources.md`, JH); the grouping and wording here are our own.

The website-side checks a fresh site, especially one assembled quickly with AI tools, tends to miss. They sit in gates 1 and 3 of the review. For a local business, do the profile and page setup in `profile-setup.md` first. These basics fill in the "Site" rows of the checklist.

Two ways to use the list:
- **Audit:** run `site_check.py`. Its "Site basics" table groups each check as Reachable, Readable, Quick on a phone or Shareable and verified, and marks it OK, Flag, Check by hand or Optional. Open the page and confirm each Flag before reporting it.
- **Before launch:** for a site you built, go through every row before it is shared or goes live. The fix happens in the build; this skill only checks.

Where Google says a check matters less than people claim, the note says so. Fix those for customers, but do not sell them as ranking wins.

Each row has a short ID (R for Reachable, D for Readable, P for Quick on a phone, V for Shareable and verified) so a report can cite it.

## Reachable: can crawlers get in and move around?

| ID | Check | Good looks like | How we check | Fix | Note |
|---|---|---|---|---|---|
| R1 | Sitemap | `/sitemap.xml` lists every page that should be found, and only those | script: sitemap URL count | Generate it from the site's pages and submit it in Search Console | [G-start] |
| R2 | robots.txt | Returns 200, blocks nothing important, names the sitemap | script: status, blocks, Sitemap line | Allow what you want found; add `Sitemap: https://domain/sitemap.xml` | A missing file does not block Google, but add it so the sitemap is declared |
| R3 | No stray noindex | No `noindex` on pages that should rank | script: meta robots and `X-Robots-Tag` per page | Remove the tag. AI builders and staging setups often leave it on | Thank-you and private pages may keep it |
| R4 | Canonical tags | One canonical per page, pointing at its own clean URL | script: missing, several, or pointing elsewhere | One `<link rel="canonical">` per page, using the https address | [G-start] |
| R5 | Internal links | Every service and town page is linked from the homepage and from the others, with descriptive text | script: pages with fewer than 3 internal links | Link in the body and footer, not only the menu | Internal linking is a top-six organic factor [WS26] |
| R6 | Broken links | No internal link returns 404 or 5xx | script: tests up to 60 internal links from the sampled pages | Fix the link or add a 301 redirect | Search Console's Pages report shows the rest |
| R7 | URL slugs | Short, lowercase, hyphenated, readable: `/roof-repair/austin/` | script: every sitemap URL for capitals, underscores, spaces, ID queries, long paths | Rename, and 301 the old address to the new one | Do not rename working URLs on a live site unless the gain is clear |
| R8 | HTTPS | `http://` 301s to `https://`; no `http://` images or scripts on https pages | script: redirect, mixed content, HSTS header | Force the redirect at the host; update hard-coded `http://` links | HSTS is a nice extra, not required |

## Readable: does each page say what it is?

| ID | Check | Good looks like | How we check | Fix | Note |
|---|---|---|---|---|---|
| D1 | Titles | A unique title per page, about 25 to 65 characters: service, place, brand | script: missing, length, duplicates | Write each by hand; the title of the profile-linked page is a top-four organic factor | [G-start][WS26] |
| D2 | Meta descriptions | Unique, one or two sentences: offer plus a reason to call | script: missing, duplicates, length | Write each by hand | Optional per Google, which often writes its own. Helps clicks, not rank |
| D3 | One H1 | Exactly one H1 naming the service and place | script: H1 count | Demote extra H1s to H2; add one where there is none | |
| D4 | Heading order | H1, then H2, then H3, no skipped levels | script: skips such as h2 to h4 | Change the tag level, not the look; style with CSS | Google says order does not affect ranking [G-start]. Do it for readers and screen readers |
| D5 | Alt text | Each meaningful image has a short description; decorative ones have `alt=""` | script: images with no alt, images with empty alt | Describe what the image shows, plainly, with no keyword lists | [G-start] |
| D6 | Structured data | The most specific LocalBusiness type with name and address; `Service`, `FAQPage` and `BreadcrumbList` where they are real | script: types found, missing address, self-review stars | See playbook section 5; test at search.google.com/test/rich-results | No `aggregateRating` on their own business [G-schema] |

## Quick on a phone: does it load and behave?

| ID | Check | Good looks like | How we check | Fix | Note |
|---|---|---|---|---|---|
| P1 | Image weight | Images under about 300 KB, in WebP or AVIF, sized for their slot | script: sizes and formats (sample of 25) | Convert, resize, lazy-load below the fold | The biggest speed win on most small-business sites |
| P2 | Core Web Vitals | LCP 2.5 s or less, INP under 200 ms, CLS under 0.1, on a phone | `--psi` asks PageSpeed Insights; otherwise pagespeed.web.dev by hand | Compress images, cut heavy scripts and embeds, set image sizes | Google recommends them but does not call them a large factor [G-cwv] |
| P3 | Mobile layout | Viewport tag; nothing overflows or overlaps at phone width; buttons easy to tap; no pop-up covering content | script: viewport tag only; look in Chrome at 390 px | Fix overflow, font sizes and tap targets | Google indexes the phone version first [G-start] |

## Shareable and verified: can it be previewed and owned?

| ID | Check | Good looks like | How we check | Fix | Note |
|---|---|---|---|---|---|
| V1 | Share image | `og:image` (about 1200 by 630) plus `og:title` on every shareable page | script: missing per page; homepage image loads | Add a branded share image | Affects link previews on Facebook, LinkedIn and Messenger. Not a ranking factor |
| V2 | Search Console | Site verified, sitemap submitted, the owner has added us | script: `google-site-verification` meta tag if present; otherwise ask | Verify by DNS, which covers every version of the domain | DNS verification cannot be seen from outside, so a missing tag proves nothing |
| V3 | llms.txt | A plain summary file at `/llms.txt` | script: present or not | Easy to add on sites we build | Google says it is not needed [G-ai]. Note it, never sell it as a fix |

## How to report it

- In an audit, fold the table into the "Indexing", "Phone speed and layout" and "Pages" rows of the checklist: Open if nothing important is flagged, Narrow otherwise, naming the two or three that matter most.
- Rank fixes by payoff, not by table order. A stray noindex, a robots block, broken pages and a missing sitemap come first, because they stop pages being found at all. Titles, internal links and speed come next. Share image and llms.txt come last.
- In a client version, say what is wrong in plain words ("Google is told not to show your services page") rather than tag names.
