# SEO and local SEO playbook

What moves rankings, how to check it for free and how to improve it. Sources are in `sources.md`, and each line below ends with its tag. Researched 2026-11-12; re-check the Whitespark survey and BrightLocal review survey each year.

## How Google ranks local results

Google names three things: **relevance** (how well the profile matches the search), **distance**, and **prominence** (how well known the business is, from reviews, links and mentions). "There's no way to request or pay for a better local ranking." [G-rank]

The top 10 factors in the 2026 survey, by result type [WS26]:

| Map pack | Normal (organic) results | AI search answers |
|---|---|---|
| 1. Primary category | 1. A page for each service | 1. On expert "best of" lists |
| 2. Distance to searcher | 2. City/area words in content | 2. A page for each service |
| 3. Keywords in profile name* | 3. Quality links to the site | 3. Prominent on industry sites |
| 4. Address in the searched city | 4. Keywords in the linked page's title | 4. Press, blog, gov, association mentions |
| 5. Open at time of search | 5. Links from industry sites | 5. Reviews on authoritative third-party sites |
| 6. High Google rating (4 to 5) | 6. Internal linking | 6. City/area words in content |
| 7. Address shown (not hidden) | 7. Service words across the site | 7. Number of press/blog mentions |
| 8. Extra categories | 8. Keywords in the linked page's headings | 8. High Google rating |
| 9. Number of Google reviews with text | 9. Site focused on one niche | 9. Site focused on one niche |
| 10. Map pin placed correctly | 10. Keywords in link anchor text | 10. Scannable pages (headings, lists) |

\*Keywords in the name rank, but Google's rules ban adding them unless they are the real name on signage and paperwork. Never recommend stuffing. Only a real rebrand or DBA counts, and that is the owner's call. [G-guide]

In 2026, review and behaviour signals gained weight, while on-page, link and citation signals lost a little. [WS26]

The short version: the profile wins the map, the website wins the normal results, and mentions plus service pages win AI answers. Reviews help all three.

## Biggest risks: check these first

From the survey's negative and suspension-risk list, plus Google's guidelines [WS26][G-guide]:
- the website link forwards to a different domain (the top negative and suspension risk);
- a service-area business showing its address;
- overlapping service areas across several locations;
- a service area bigger than about 2 hours' drive;
- AI-generated photos, videos or text on the profile;
- keyword stuffing in posts, the description or the business name;
- duplicate profiles, a virtual office or a PO box address.

## 1. Google Business Profile

| Item | Good | How to improve | Source |
|---|---|---|---|
| Verified, owner has access | Yes | Getting access comes before everything else | G-rank |
| Name | The real-world name on signage | Take out added keywords, cities and taglines | G-guide |
| Primary + extra categories | See profile-setup S1 and S2 | | WS26, G-guide |
| Services | See profile-setup S3 | | SSky |
| Address / service area | See profile-setup S4 | | G-guide, WS26 |
| Hours | Correct regular and holiday hours | Set special hours before every holiday. Being "open now" is a top-5 factor | WS26, G-rank |
| Attributes | All that apply (parking, wheelchair access, owner-led and so on) | Fill them all | G-rank |
| Phone | A local number the business controls | Use the same number everywhere; with call tracking, put the tracking number as main and the real one as additional | G-guide |
| Website link | The matching page on their own domain, no redirect | Add UTM tags (`?utm_source=google&utm_medium=organic&utm_campaign=gbp`) | WS26 |
| Description | Plain words about services and areas | No links, prices or promotions (Google bans them); no stuffing | G-guide, WS26 |
| Photos / videos | Real jobs, team, vans and premises, added often | 5 to 10 real photos a month; never AI images | G-rank, WS26 |
| Posts | A real update in the last 30 days | One a week: a finished job with a photo and the town | WS26 |
| Products | The top services as products with photos | Add them | G-rank |
| Messaging / booking | On only if someone answers fast | | |

Free check: the public Maps listing. Calls and clicks are in the Performance tab, which needs owner access.

## 2. Reviews

What customers do, from the 2026 survey [BL26]:
- 97% read reviews and 41% always read them.
- 68% only use a business with 4+ stars; 31% want 4.5+.
- 74% only count reviews from the last 3 months; 32% look at the last 2 weeks.
- 89% expect the owner to reply. Half are put off by templated replies, and 81% expect a reply within a week.
- People use about 6 review sites. Google is at 71%, Apple Maps has jumped to 27%, and 45% now ask AI tools for local picks.

How to boost:
- **Ask every customer.** Send the profile's review link by text right after the job, and hand out a QR card too.
- **Keep a steady pace.** Aim to beat the top 3's last-90-day count. A burst followed by silence looks odd and fades fast, since recency matters.
- **Reply to every review within a week**, in their own words, not a template.
- **Spread reviews out.** Get some on Facebook, Yelp, Apple Maps and the main industry site. Reviews on trusted third-party sites are an AI factor. [WS26]

Never do these (Google bans them [G-reviews] and the FTC can fine for them [FTC]):
- pay, discount or give gifts for reviews;
- ask only happy customers (review gating);
- have staff or family post reviews;
- request specific wording;
- write fake or AI reviews, or buy followers.

## 3. Website pages

Google's starter guide [G-start]:
- **Title:** unique and clear on every page. It can include the service, the place and the brand, for example "Roof Repair in Austin, TX | Smith Roofing". The title of the page the profile links to is a top-4 organic factor. [WS26]
- **Meta description:** one or two sentences, unique, with the offer and a reason to call. It's optional, since Google often writes its own.
- **Headings:** an H1 that names the service and place. The number of headings and their order don't affect ranking, but readers and screen readers need them.
- **Content:** original, current, helpful, written the way customers talk. "There's no magical word count." Judge whether a page answers what the buyer needs: what, where, how much, how long, why them, and proof.
- **URLs:** readable, like `/roof-repair/austin/`. Keywords in the domain barely matter.
- **Links:** descriptive link text, with every service and city page linked from the homepage and from each other.
- **Images:** sharp and close to the related text, with descriptive alt text.
- **Ignore:** meta keywords, the E-E-A-T "score" (Google says it's not a ranking factor) and exact keyword counts. Keyword stuffing is spam. [G-start][G-spam]

Local extras:
- name, address and phone in the footer, a tap-to-call button and a map on the contact page;
- a projects or reviews page with real jobs;
- a site focused on one niche (a top-10 organic and AI factor) [WS26].

## 4. Technical basics

The full website list, with how to check and fix each item, is `site-basics.md`. The table below is the short version.

| Check | Tool | Source |
|---|---|---|
| Indexed | `site:example.com`; Search Console Pages report and URL Inspection | G-start |
| Not blocked: robots.txt, noindex, CDN bot blocking | `site_check.py`; Search Console | G-ai |
| Sitemap | `site_check.py`; submit in Search Console | G-start |
| One version of each page: https and www or not, 301 redirects or canonical | `site_check.py` | G-start |
| Profile link doesn't forward to another domain | `site_check.py` (`--gbp-url`) | WS26 |
| Core Web Vitals: LCP 2.5s or less, INP under 200ms, CLS under 0.1 | pagespeed.web.dev | G-cwv |
| Phone layout: no pop-ups covering content | Chrome at phone width | G-start |
| Broken pages | `site_check.py` sample; Search Console | |

Google "highly recommends" good Core Web Vitals but doesn't say they are a big ranking factor. Fix slow pages for customers first. [G-cwv]

## 5. Schema (structured data)

Per Google's LocalBusiness docs [G-schema]:
- **Required:** `name` and `address`.
- **Recommended:** `geo` (5+ decimals), `openingHoursSpecification`, `telephone` with country code, `url`, `priceRange` (under 100 characters), `image`, plus `sameAs` links to the profile and socials.
- Use the most specific type, such as `RoofingContractor`, `Plumber` or `Dentist`.
- **No `aggregateRating` on their own business.** Google only supports it on sites that review *other* businesses, so self-review stars won't show.
- Schema must match the visible page. Mismatched schema can get a manual action. [G-ai]
- Add `Service` on service pages, `FAQPage` where there are real FAQs, and `BreadcrumbList`.
- Test at search.google.com/test/rich-results.
- Missing schema is an improvement to suggest, not a broken site. Marked-up content scores as a conversion factor. [WS26]

## 6. Citations and directories

Claim and fill each one once, with the same name, address and phone (profile-setup S6).
- **Must:** Google Business Profile, Apple Business Connect, Bing Places, Facebook, Yelp, Better Business Bureau, Nextdoor.
- **US data aggregators:** Data Axle, Neustar Localeze, Foursquare. They feed hundreds of smaller sites.
- **Industry sites:** Angi, HomeAdvisor, Houzz, Thumbtack (trades); Healthgrades, Zocdoc (health); Avvo, Justia (law); TripAdvisor, OpenTable (food).
- **Local:** chamber of commerce, city directory, local association.
- **Philippines:** Google, Facebook page, Apple Maps, Waze, Foursquare, Yellow Pages PH, industry sites.

To find existing listings and mismatches, search `"business name" "phone"` and `"business name" city`. Don't buy low-quality directory packages: Google calls those links spam. [G-spam]

## 7. Links and mentions

Quality and industry-relevant links are top-5 organic factors. Press, blog and association mentions plus "best of" lists lead AI answers. [WS26]
- **Local:** chamber, suppliers' and manufacturers' "find an installer" pages, sponsorships, local news, partner businesses, community groups.
- **Lists:** get on curated "best <service> in <city>" lists by local media and bloggers. Find them by searching that phrase, then ask to be reviewed.
- **Unlinked mentions:** search `"business name" -site:example.com`, then ask for a link.
- **Free check:** Ahrefs' free backlink checker shows the top links.
- **Never:** buy links or swap them at scale. Paid links need `rel="sponsored"`. [G-spam]

## 8. AI search (AEO / GEO)

- **Google:** "No additional requirements" for AI Overviews or AI Mode. Normal SEO applies: indexable pages, important content as text, internal links, schema that matches the page, and a current Business Profile. No special files or schema are needed. AI traffic shows in Search Console under "Web". [G-ai]
- **Customers:** 45% now use AI tools for local picks. [BL26]
- **What gets a business named** [WS26]:
  - "best of" lists;
  - a page per service;
  - mentions on industry sites and in the press;
  - reviews on trusted sites;
  - city words in content;
  - a high rating;
  - a niche focus;
  - scannable pages.
- **Write so it can be quoted:** clear facts in plain sentences (what, where, since when, price range, guarantees), with the answer first in each FAQ.
- **Don't block AI crawlers** (GPTBot, OAI-SearchBot, PerplexityBot, ClaudeBot, Google-Extended) unless the owner wants that. Blocking Google-Extended doesn't remove them from Google Search. [G-ai]
- **llms.txt:** Google says it's not needed. Note whether it exists, but don't sell it.
- **Check:** ask ChatGPT, Perplexity, Gemini and Google AI Mode "best <service> in <city>". Record the answer, the date and the cited sources. `ai_answers.py` does this twice per question on a free Gemini key and saves every answer (`demand-and-rankings.md`).

## 9. Measure

- **Grid rank** for "<service> <city>": use the free tiers of GTrack (Wiremo) or Semrush Map Rank Tracker. A scan uses one credit per point, so use a 5x5 grid. Scan once before and again 4 to 8 weeks after. [GRID]
- **Rank from their town:** rerun `local_rank.py` with the same settings 4 to 8 weeks later. Saved responses are reused, so pass `--refresh` for fresh positions. Positions are measured from the client's town, not from where you sit.
- **Search Console:** queries, clicks, indexing and AI traffic. The owner adds us as a user.
- **Profile Performance tab:** calls, directions and website clicks. Needs owner access.
- **Analytics:** add the UTM-tagged profile link.
- **Leads by source:** calls and forms, if they track them.

## Common problems and the fix

| They say | Usually | Fix |
|---|---|---|
| "We don't show on Maps" | Wrong primary category, not verified, profile suspended, or far from the searcher | Six-steps 1 and 4; check verification and status |
| "Worse competitors rank above us" | Review count and pace, missing categories or services, keywords in their name | Review system; profile-setup S2 and S3; report a stuffed name through Google's "suggest an edit" |
| "Profile gets views, site gets none" | No service or city pages; few links | Six-steps 5, titles, internal links, local links |
| "We rank at the office but not the next town" | Distance | A real city page, reviews and jobs from that town, local links. A bigger service area won't fix it |
| "Calls dropped suddenly" | Suspension, a Google or user edit, a duplicate listing, or a broken website link | Check the profile status and edits; fix the redirect; merge duplicates |
| "ChatGPT recommends competitors" | Not on "best of" lists, thin service pages, few mentions | Section 8 |
