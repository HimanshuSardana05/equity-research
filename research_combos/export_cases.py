"""Every past case as candles in units of its own average range, for plans.js and for the page's test sample."""
import json, sys, numpy as np, pandas as pd
from concurrent.futures import ProcessPoolExecutor
import engine  # noqa: F401  (adds pipeline to the path)
from prices import load_prices
def one(x):
    s, g = x; d = load_prices(s).dropna(subset=["open", "high", "low", "close"]); d = d[d.volume > 0]
    O, H, L, C, V = (d[k].to_numpy(float) for k in ("open", "high", "low", "close", "volume"))
    H, L = np.maximum.reduce([O, H, C]), np.minimum.reduce([O, L, C]); m = pd.Series(V).rolling(20).mean().shift().to_numpy(); out = []
    for e in g.itertuples():
        t = int(e.t); q = slice(t - 3, t + 21); f = lambda a: np.round((a[q] - C[t]) / e.atr * 100).astype(int).tolist()
        if t + 20 >= len(C): continue
        assert d.index[t] == e.date
        out.append([e.combo, int(e.side), e.date.strftime("%Y-%m-%d"), None if pd.isna(e.rs) else round(e.rs, 2), round(C[t] / e.atr * 100), round((e.lo - C[t]) / e.atr * 100), round((e.hi - C[t]) / e.atr * 100),
                    f(O), f(H), f(L), f(C), np.round(np.nan_to_num(V[q] / m[q], nan=1) * 10).astype(int).tolist()])
    return out
if __name__ == "__main__":
    ev, _ = pd.read_pickle("/tmp/ev/ev2.pkl")
    with ProcessPoolExecutor() as ex: R = [r for q in ex.map(one, list(ev.groupby("sym")), chunksize=8) for r in q]
    w = lambda p, a: open(p, "w").write("[\n" + ",\n".join(json.dumps(x, separators=(",", ":")) for x in a) + "\n]\n")
    w("/tmp/ev/cases.json", R)
    rng = np.random.default_rng(7); S = []
    for c in ("zone_swing", "range", "channel", "flip", "break"):
        a = [r for r in R if r[0] == c and r[3] is not None]; S += [a[i] for i in sorted(rng.permutation(len(a))[:600])]
    w("page/cases.json", S); print(len(R), len(S))
