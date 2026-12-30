# Combination charts and trade logic

Run in this folder, in order: `check.py` (levels match the app's), `run_history.py /tmp/ev/ev.pkl`, `market.py`,
`rules_try.py`, `pick.py` (writes page/examples.json and page/stats.json), then publish `page/`.
`exits.py` compares other stops, targets and holding times. Change BATCH, SEED and FROM in pick.py for the next set.

`page/plan.js` runs a two-entry plan (entries, checks, stop, targets) and is shared by the page and the tests.
`plan_test.js` checks it on hand-worked cases, `export_cases.py` writes every past case, `node plans.js` compares rules on
all of them, `node plans.js page` writes page/plans.json, and `his.js` replays Himanshu's first 11 calls.

New setups view: download the futures lot sizes (nsearchives.nseindia.com, fo_mktlots.csv) to /tmp/ev/lots.csv, then run `live.py`
(setups of the last two sessions) and `node live_odds.js` (what similar past cases did, writes page/live.json). Run `live.py` before
`pick.py`, which now writes two sets: b1 (first 50) and b2 (20 more). `node review.js calls.txt` reviews saved calls in rupees and
`node lessons.js` tests what those calls suggested on every past case. Saved calls stay out of this repository.

The coach in page/index.html (functions coach, coachFirst, alike) comments on each step of a plan from the saved calls and from
similar cases in page/cases.json. A call saves `coach`: open (notes ignored), fixed (notes corrected), first and last side.
