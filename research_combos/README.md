# Combination charts and trade logic

Run in this folder, in order: `check.py` (levels match the app's), `run_history.py /tmp/ev/ev.pkl`, `market.py`,
`rules_try.py`, `pick.py` (writes page/examples.json and page/stats.json), then publish `page/`.
`exits.py` compares other stops, targets and holding times. Change BATCH, SEED and FROM in pick.py for the next set.

`page/plan.js` runs a two-entry plan (entries, checks, stop, targets) and is shared by the page and the tests.
`plan_test.js` checks it on hand-worked cases, `export_cases.py` writes every past case, `node plans.js` compares rules on
all of them, `node plans.js page` writes page/plans.json, and `his.js` replays Himanshu's first 11 calls.
