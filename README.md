# filing_monitor

Tracks bill filings for the Texas Legislature's 90th Regular Session and sorts them into policy categories.

## How it works

`monitor.py` (standard library only) reads the Legislature's public FTP server, `ftp.legis.state.tx.us/bills/90R/`:

- `billhistory/` gives each bill's caption, authors, filed date, last action and any TLO-assigned subjects.
- `billtext/html/` gives the introduced text, once it is posted.

Each bill is categorized from its full text when the text exists and from its caption when it doesn't. A bill first seen with only a caption is re-scored on the run where its text appears. Files are skipped when their FTP timestamp and size haven't changed, so routine runs only fetch what is new.

The classifier scores every bill against the taxonomy in `CATEGORIES` at the top of `monitor.py`. Three signals feed the score: which statutory codes the text amends (Election Code, Penal Code, Water Code and so on), phrase matches in the body, and phrase matches in the caption, which count triple. The top category is the primary label, close runners-up are kept as secondary labels, and each record stores the matched terms as `evidence`. After editing the taxonomy, bump `CLASSIFIER_VERSION` and every bill is re-scored on the next run.

## Output

- `docs/data/bills.json` one record per bill
- `docs/data/meta.json` totals and category counts
- `docs/data/changes.json` rolling log of new filings, text postings and caption changes
- `docs/index.html` static dashboard reading those files

## Running

    python monitor.py                 # live
    python monitor.py --all-types     # also HCR/SCR/HR/SR
    python monitor.py --source tests/fixtures --out /tmp/out   # offline, synthetic fixtures

The GitHub Action in `.github/workflows/monitor.yml` runs every 15 minutes and commits any changes. To see the dashboard, enable GitHub Pages for the `docs/` folder on `main`.

## Map

The dashboard's Map view shades House or Senate districts by the number of filings from each district's member, using MapLibre with OpenFreeMap tiles. A bill with several authors counts once for each author's district. Selecting a category on the left re-shades the map for that category, and clicking a district filters the list.

- `docs/data/districts_house.geojson`, `districts_senate.geojson`: Census 2024 cartographic boundary files (1:500,000) for Texas state legislative districts at full detail; the map thins them per zoom level.
- `docs/data/members.json`: district roster used to place authors. It is the Open States roster of sitting members with 14 members-elect from the November 2026 election added by hand. Update it when membership changes; any author it can't place is listed under the map.

## Classifier accuracy

The classifier has no labeled training set, so it is checked against the Legislative Reference Library's own subject headings (TLO subjects), which most bills carry once indexed. A bill counts as a match when its primary category corresponds to any of its TLO subjects. In the last check (about 1,050 bills): 89.7% from full text, 87.0% from caption alone, with 11 captions left uncategorized. This agreement is lenient and approximate, since the two taxonomies don't map one-to-one, so use it to compare versions of the classifier rather than as an absolute accuracy figure.

## Coauthors and network

The collector stores each bill's coauthors (and sponsors/cosponsors once bills cross chambers). The Map view has an "Include coauthors" checkbox that counts a bill for its coauthors' districts as well. The Network view links each bill's author to its joint authors and coauthors; it follows the category and search filters.

## Look

The dashboard is styled after the printed Texas bill: Courier (Courier Prime, OFL) for bill numbers, labels and row numbering, Verdana for reading text as on the Legislature's own filed-bills reports, and color only from the state flag (Pantone 281 and 193, Gov't Code 3100.002). Map shading uses tints of the flag blue. Explanations sit beside the thing they explain instead of in a central guide.

## Past sessions, comparison and turnover

The Network section shows one chamber and one session at a time, from the 85th to the live 90th, with a list beside it of who won a seat, retired, sought another office or lost since the session before. *Compare with* draws two sessions side by side with members pinned in place.

- `tools/legiscan_sessions.py` reads LegiScan's public Texas datasets (needs a free `LEGISCAN_API_KEY`) into `docs/data/sessions/<label>.json`. The `past-sessions` workflow reruns it on demand. LegiScan data is CC BY 4.0.
- `tools/roster_2026.py <page.txt>` aligns the House roster in `members.json` with the November 2026 results table on Wikipedia.
- `tools/turnover.py` compares consecutive rosters and reads reasons for leaving from Wikipedia's election pages into `docs/data/sessions/turnover.json`.
