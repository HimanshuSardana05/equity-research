"""Turnover, distance from highs and market state for every past case, for real.js: python3 extra.py (needs ev2.pkl and cases.json)"""
import json, pandas as pd
from concurrent.futures import ProcessPoolExecutor
import engine  # noqa: F401
from prices import load_prices
e, *_ = pd.read_pickle("/tmp/ev/ev2.pkl")
def one(a):
    s, g = a; d = load_prices(s).dropna(subset=["open", "high", "low", "close"]); d = d[d.volume > 0]; n = len(d); c = d.close
    tv, hi, ma, dt = (c * d.volume).rolling(20).median().to_numpy(), c.rolling(252).max().to_numpy(), c.rolling(200).mean().to_numpy(), d.index; c = c.to_numpy()
    f = lambda v, k=3: None if pd.isna(v) else round(float(v), k); out = []
    for r in g.itertuples():
        t = int(r.t)
        if t + 20 >= n or pd.isna(r.rs): continue
        if dt[t] != r.date: t = dt.get_loc(r.date)
        out.append([s, f(tv[t] / 1e7, 1), f(c[t] / hi[t]), f(c[t] / ma[t] - 1), f(r.mk50), f(r.breadth), f(r.rs20)])
    return out
if __name__ == "__main__":
    with ProcessPoolExecutor() as ex: R = [x for q in ex.map(one, list(e.groupby("sym")), chunksize=8) for x in q]
    n = sum(c[3] is not None for c in json.load(open("/tmp/ev/cases.json"))); print(len(R), n)
    if len(R) == n: json.dump(R, open("/tmp/ev/extra.json", "w"))
