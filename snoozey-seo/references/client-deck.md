# The client report

Whatever a client or prospect sees from an SEO review is a short deck built with the `snoozey-docs` skill. It is organised around the three gates (found, chosen, booked) and ends in a dated roadmap, so a reader can see where the business stands and what happens on which week. The look follows the usual advice for charts and slides: say the point in the title, keep one accent colour, and remove anything that carries no data [SWD].

## Start the deck

```
python3 <snoozey-docs skill>/scripts/docs.py new deck --out <audit>/deck \
  --title "Riverside Plumbing Co: search report" --client "Riverside Plumbing Co"
```

This copies the stylesheet and fonts next to a starter deck. Edit the deck file, never the `-interactive.html` copy, which is rebuilt from it.

## Slide plan

| # | Slide | What it holds |
|---|---|---|
| 1 | Title | Client name, town, measurement date. A plain title such as "Search report for Riverside Plumbing, March 2026". |
| 2 | The three gates | One row per gate (Found, Chosen, Booked) with its status word (Open, Narrow, Shut) and one sentence of why. This is the only summary slide. |
| 3 to n | Evidence | One slide for every gate that is not open, and nothing for gates that are. Each slide's title is the finding as a sentence ("Two pages compete for drain cleaning"). The body is the proof: a grid, a short table, a quote from an AI answer. Add a second slide for a gate only when one cannot hold its proof. |
| n+1 | 90-day roadmap | A table with the columns Week, Task, Who, and How we will know. Group rows as weeks 1 to 2, weeks 3 to 6 and weeks 7 to 12. Include every task the plan needs, shortest first; split the tasks between us and the client in the Who column. |
| n+2 | What we need from you | Access, photos, the service list, the towns, approvals. Each item has a name and a date. |
| n+3 | How we measured | Tools, the town, the dates, and the caveats (grids are a floor, answers vary between runs, expert surveys are opinions). |

A prospect who has only had a snapshot gets slides 1 to 3 and the roadmap's first two rows, with the rest left for the full review.

## Look

- **One accent colour**, used only for what the eye should land on: the client's own line or the one number that matters. Everything else stays grey or ink [SWD].
- **Strip decoration.** No borders, gridlines, 3D or shadows that carry no data. Label lines and bars directly rather than adding a legend.
- **One point per slide.** If a slide needs two titles, split it.
- **Plain words.** Short sentences. Say "searches" and "customers", and explain any term the client would have to look up.
- **Measured, not claimed.** Every position says where and when it was measured. Volume shows its source, and a 0 or 10 reading is called "unmeasured".

## Embedding a grid

Render the grid in the deck's accent colour, then place the SVG as an image:

```
python3 scripts/map_grid.py render <audit>/grid/plumber.json --accent "#1f3a5f" --out <audit>/deck/grid-plumber.svg
```

```html
<section class="slide">
  <h2>Customers north of the river don't see you on Maps</h2>
  <img src="grid-plumber.svg" alt="Maps positions for 'plumber' on a 7 by 7 grid around the office">
  <p class="small">Places API positions, a floor. Measured on 2026-03-02.</p>
</section>
```

Keep the SVG inside the deck folder so the path stays relative. Always add the "floor" line under a grid, and never place it beside another tool's grid.

## Before it goes out

1. Run `docs.py check <deck>.html`. It lints wording and layout, writes a preview image and refreshes the interactive copy.
2. Read the preview slide by slide as the client would.
3. Fix whatever the check or the preview shows, then run the check again. Stop when a full pass finds nothing.

## Showing it

- Open the HTML first: the deck to read, and `<deck>-interactive.html` to present from (one slide at a time, arrow keys or swipe, F for full screen).
- Make the PDF only when the user asks: `docs.py pdf <deck>.html`, printed from the deck and not from the interactive file.
- Never send, upload or host the deck. The user decides how it reaches the client.

Source: SWD in `references/sources.md`.
