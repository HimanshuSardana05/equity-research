"""Measure the kind of chart at every past case, and what price did next: python3 classes.py (needs ev2.pkl)
Everything in KEYS uses candles up to the signal. The rest looks 20 candles ahead and is only for results."""
import numpy as np, pandas as pd
from concurrent.futures import ProcessPoolExecutor
import engine  # noqa: F401  (adds pipeline to the path)
from prices import load_prices
KEYS = ["mkt", "vol3", "chg", "appr", "react", "room"]
def one(a):
    s, g = a
    d = load_prices(s).dropna(subset=["open", "high", "low", "close"]); d = d[d.volume > 0]
    O, H, L, C = (d[k].to_numpy(float) for k in ("open", "high", "low", "close")); H, L = np.maximum.reduce([O, H, C]), np.minimum.reduce([O, L, C])
    pc = np.r_[C[0], C[:-1]]; tr = np.maximum(H, pc) - np.minimum(L, pc); out = []
    for r in g.itertuples():
        t, k, sd = int(r.t), r.atr, int(r.side); assert d.index[t] == r.date
        # market type: a straight line through the last 60 closes. A trend moves 3 daily ranges or more and explains half the movement
        Y, X = C[t-59:t+1], np.arange(60); b1 = np.polyfit(X, Y, 1)[0]; mk = int(np.sign(b1)) if abs(b1) * 59 > 3 * k and np.corrcoef(X, Y)[0, 1] ** 2 > .5 else 0
        q = k / tr[t-73:t-13].mean(); ap = sd * (C[t] - C[t-5]) / k
        risk = max(sd * ((r.hi if sd > 0 else r.lo) - C[t]), 0) + .5 * k          # from the close to just past the level
        opp = None if pd.isna(r.room_back) else r.room_back * k + sd * (C[t] - pc[t])   # room_back is measured from the previous close
        rr = 9 if opp is None else max(opp, 0) / risk
        # behaviour: which side moved 2 daily ranges from the close first
        beh = 2
        for i in range(t+1, t+21):
            f, b = (H[i] - C[t]) >= 2*k if sd > 0 else (C[t] - L[i]) >= 2*k, (C[t] - L[i]) >= 2*k if sd > 0 else (H[i] - C[t]) >= 2*k
            if f or b: beh = 3 if f and b else 1 if f else 0; break
        z = {}
        for st in (1.5, 2.5):
            for nm, dr in (("b", -sd), ("t", sd)):
                e, best = O[t+1], 0.0
                for i in range(t+1, t+21):
                    if (dr * ((L[i] if dr > 0 else H[i]) - e)) <= -st * k: break
                    best = max(best, dr * ((H[i] if dr > 0 else L[i]) - e) / (st * k))
                z[f"{nm}{int(st*10)}"] = best
        out.append({"i": r.Index, "mkt": mk, "atrp": k / C[t], "chgv": q, "ap": ap, "react": 1 if r.past > 0 else 0 if (r.clv <= .4 if sd > 0 else r.clv >= .6) else 2, "rr": rr, "beh": beh, **z})
    return out
if __name__ == "__main__":
    ev, _ = pd.read_pickle("/tmp/ev/ev2.pkl"); ev = ev.reset_index(drop=True)
    ok = ev[ev.L.notna()]; print(len(ev), len(ok))
    with ProcessPoolExecutor() as p: R = pd.DataFrame([x for l in p.map(one, list(ok.groupby("sym")), chunksize=8) for x in l]).set_index("i")
    e = ok.drop(columns=[c for c in R if c in ok]).join(R)
    a, b = e.atrp.quantile([1/3, 2/3]); print("daily range cut", a, b)
    e["vol3"] = np.select([e.atrp < a, e.atrp > b], [0, 2], 1); e["chg"] = np.select([e.chgv < .85, e.chgv > 1.15], [0, 2], 1)
    e["appr"] = np.select([e.ap < 1, e.ap > 2.5], [0, 2], 1); e["room"] = np.select([e.rr < 1, e.rr < 2, e.rr < 3], [0, 1, 2], 3)
    e["st"] = np.select([e.rs < .3, e.rs > .7], [0, 2], 1); e.attrs = {}
    pd.to_pickle((e, float(a), float(b)), "/tmp/ev/cls.pkl")
    e["new"] = e.date >= "2025"
    for k in ["combo"] + KEYS + ["st"]:
        g = e.groupby([k, "new"]); print("\n", k); o = pd.DataFrame({"n": g.size(), "bounce": g.beh.apply(lambda x: (x == 0).mean()), "thru": g.beh.apply(lambda x: (x == 1).mean()), "side": g.beh.apply(lambda x: (x == 2).mean())})
        for c in ("b15", "t15", "b25", "t25"):
            for m in (1, 2, 3): o[f"{c}>{m}"] = g[c].apply(lambda x: (x >= m).mean())
        print(o.round(2).to_string())
