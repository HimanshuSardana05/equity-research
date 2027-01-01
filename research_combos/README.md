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

The coach in page/index.html (functions coach, coachDraw, alike) comments on each step of a plan from the saved calls and from
similar cases in page/cases.json. A call saves `coach`: open (notes ignored), fixed (notes corrected), first and last side.

Classification page (`classify/`, its own artifact, answers in db collection `labels`): `classes.py` measures the kind of chart at
every past case and what followed, then `pick_classes.py` writes 10 rounds of 10 charts and past.json. The code layout of a
past.json row is in pick_classes.py. On the trading page the coach runs only when asked, and saves the plan as it was before.
It uses past cases that ended before the chart's last candle, so it can't know what followed.

Third set (b3): run `classes.py`, then `pick_next.py`, which adds 20 charts to page/examples.json and leaves b1 and b2 as they are.
For another set, change BATCH and SEED there, and SETN and the load order at the end of page/index.html. `join_classes.py` and then
`node lessons2.js` test what the first 70 calls suggested. Best lead: after the daily range has shrunk (below 85% of the 60 days
before), going with strength and selling both at 1.5 times the risk. The `half` check in plan.js is Himanshu's half-candle idea.

Live-market conditions and version 3: `extra.py`, then `node real.js` (0.25% charges, 0.1% trade-through for limits and targets, 0.15%
slippage on stops and closes; the third argument of Plan.run in plan.js is the cost and the fourth these conditions). `node real.js page`
writes page/plans.json. Don't run `plans.js page` after it.
Best setups is a page of the research site, not of this one: `pipeline/best_setups.py` runs in every site build with the rules in
`config/best_setups.json`, and keeps each pick in `data/raw/best_picks.json`. When the calls change the logic: edit that file, raise
`version`, set `made_live` to the day and `past` to the new test result, copy it to page/rules.json, and merge to main. The merge
rebuilds the site, so Best setups follows at once. Then update the charts page (Trade logic text, plans.json). A rule of a new kind
also needs code in best_setups.py, viewBest in app/page.html and `rule` in page/index.html. page/plan.js and app/assets/plan.js
must stay the same file; tests/test_best_setups.py checks both copies. New setups view: `market.py`, `live.py`, `live_odds.js`.

Levels (`#levels` in the site, "Backtest" beside Best setups): every version of the logic on the same past cases, in rupees. When the logic
changes, add a level to `config/trade_levels.json` (n = version, date = made_live, steps = what changed, in order) in the same change as
best_setups.json; a test fails otherwise. Move ideas that were tested and dropped into `tried`. `pipeline/levels_backtest.py` runs it in
every site build. The history to 30 Nov 2026 is frozen in data/backtest/cases.json.gz; rebuild it with `python pipeline/level_cases.py`
(about a minute) if pipeline/combos.py changes. A new kind of rule needs code in pipeline/levels_backtest.js (side or trade).
