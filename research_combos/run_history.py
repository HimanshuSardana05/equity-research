"""Find every event in every stock since 2016 and save them with their outcomes: python3 run_history.py out.pkl"""
import sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd
import engine as E
from prices import load_prices, PRICES, unadjusted_split

def one(sym):
    d = load_prices(sym).dropna(subset=["open", "high", "low", "close"])
    d = d[d.volume > 0]
    if len(d) < 400: return [], []
    O, H, L, C, V = (d[k].to_numpy(float) for k in ("open", "high", "low", "close", "volume"))
    H, L = np.maximum.reduce([O, H, C]), np.minimum.reduce([O, L, C])
    dt = d.index
    start = max(260, int(np.searchsorted(dt, pd.Timestamp("2016-01-01"))))
    jump = np.r_[False, (C[1:] / C[:-1] < 0.6) | (C[1:] / C[:-1] > 1.7)]
    ev = [e for e in E.events(O, H, L, C, V, start) if not jump[max(0, e["t"] - 250):e["t"] + 22].any()]
    for e in ev: e["sym"], e["date"] = sym, dt[e["t"]]
    atr = E.range_atr(H, L, C); base = []
    rng = np.random.default_rng(abs(hash(sym)) % 2**32 if False else sum(map(ord, sym)))
    for t in rng.integers(start, len(C), 60) if len(C) > start else []:   # ordinary days, for comparison
        if jump[max(0, t - 250):t + 22].any(): continue
        a, b = E.outcome(O, H, L, C, atr, t, 1), E.outcome(O, H, L, C, atr, t, -1)
        if a and b: base.append({"sym": sym, "date": dt[t], "L": a[0], "S": b[0]})
    return ev, base

if __name__ == "__main__":
    ev, base = [], []
    with ProcessPoolExecutor() as ex:
        for a, b in ex.map(one, sorted(p.stem for p in PRICES.glob("*.csv")), chunksize=4): ev += a; base += b
    pd.to_pickle((pd.DataFrame(ev), pd.DataFrame(base)), sys.argv[1])
    d = pd.DataFrame(ev); print(len(d), d.groupby(["combo", "side"]).size().unstack())
