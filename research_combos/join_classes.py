"""Add the measured kind of chart to every past case, for lessons2.js: python3 join_classes.py (needs cls.pkl and cases.json)"""
import json, pandas as pd
from collections import defaultdict
e, *_ = pd.read_pickle("/tmp/ev/cls.pkl"); by = defaultdict(list)
for r in e.itertuples(): by[(r.combo, int(r.side), r.date.strftime("%Y-%m-%d"))].append(r)
out = []; miss = 0
for c in json.load(open("/tmp/ev/cases.json")):
    if c[3] is None: continue
    q = [(abs(c[4] + c[5] - r.lo / r.atr * 100) + abs(c[4] + c[6] - r.hi / r.atr * 100) + 100 * abs(c[3] - (r.rs if r.rs == r.rs else 9)), r) for r in by[(c[0], c[1], c[2])]]
    d, r = min(q, key=lambda x: x[0]) if q else (99, None)
    if d > 4: miss += 1; out.append(None); continue
    out.append({"ap": round(float(r.ap), 2), "chg": int(r.chg), "vol": int(r.vol3), "mkt": int(r.mkt), "rr": round(float(r.rr), 1)})
json.dump(out, open("/tmp/ev/kinds.json", "w")); print(len(out), "cases,", miss, "without a class")
