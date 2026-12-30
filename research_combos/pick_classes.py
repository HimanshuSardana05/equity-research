"""Charts for the classification page: python3 pick_classes.py (run classes.py first)
10 rounds of 10. Each round has two charts of each combination, in random order, spread over small, normal and large daily
ranges. One chart per stock, none from the trading page. What happened next is never looked at when choosing."""
import json, itertools, numpy as np, pandas as pd
import engine as E
from prices import load_prices
from ranges import find_ranges, tick_size
ROUNDS, SEED, FROM, BACK = 10, 20261230, "2025-01-01", 120
e, cutA, cutB = pd.read_pickle("/tmp/ev/cls.pkl"); r2 = lambda x: round(float(x), 2)
used = {x["sym"] for x in json.load(open("page/examples.json"))}; rng = np.random.default_rng(SEED)
pool = e[(e.date >= FROM) & e.rs.notna()]; uni = {u["symbol"]: u for u in json.load(open("../data/raw/universe.json"))}
got = {}
for combo in ("break", "range", "channel", "flip", "zone_swing"):
    got[combo] = []
    for n in range(ROUNDS * 2):
        side = 1 if n % 2 else -1
        for v in ((n // 2 + side) % 3, (n // 2 + side + 1) % 3, (n // 2 + side + 2) % 3):
            p = pool[(pool.combo == combo) & (pool.side == side) & (pool.vol3 == v) & ~pool.sym.isin(used)]
            if len(p): break
        q = p.iloc[int(rng.integers(len(p)))]; used.add(q.sym); got[combo].append(q)
out = []
for k in range(ROUNDS):
    grp = [q for c in got for q in got[c][2*k:2*k+2]]
    for j in rng.permutation(10):
        q = grp[j]; s, t = q.sym, int(q.t); d = load_prices(s).dropna(subset=["open", "high", "low", "close"]); d = d[d.volume > 0]
        O, H, L, C, V = (d[c].to_numpy(float) for c in ("open", "high", "low", "close", "volume")); H, L = np.maximum.reduce([O, H, C]), np.minimum.reduce([O, L, C])
        assert d.index[t] == q.date; a = t - BACK + 1; w = slice(a, t + 21)
        zs = E.fast_zones(H, L, C, V, E.sma_atr(H, L, C), t - 1); sw = E.fast_swings(E.swing_table(H, L), C, t - 1, max(0, t - 600)); rg = []
        for z, o in enumerate(find_ranges(H, L, C, tick_size(C[-1]))):
            if o["id"] <= t - 1 and (o["end"] is None or o["end"] >= t):
                b = E.bands_at(o, t)
                if b: rg.append({"k": o["kind"], "from": o["start"] - a, "b": [r2(x) for x in b[:4]], "sl": round(o["slope"], 5), "on": bool(z == q.rq)})
        u = uni.get(s) or {}
        out.append({"id": f"c{len(out)+1:03d}", "round": k + 1, "sym": s, "name": u.get("name") or u.get("company") or s, "combo": q.combo, "side": int(q.side), "second": q.second,
            "d": [x.strftime("%Y-%m-%d") for x in d.index[w]], "o": [r2(x) for x in O[w]], "h": [r2(x) for x in H[w]], "l": [r2(x) for x in L[w]], "c": [r2(x) for x in C[w]], "v": [int(x) for x in V[w]], "n": BACK,
            "zones": [{"lo": r2(z[0]), "hi": r2(z[1]), "s": z[3]} for z in zs], "sw": [{"p": r2(x[0]), "s": x[1], "bk": bool(x[2]), "at": x[3] - a} for x in sw], "rg": rg,
            "atr": r2(q.atr), "lv": [r2(q.lo), r2(q.hi)], "rs": round(float(q.rs), 2), "atrp": round(float(q.atrp), 4), "chgv": round(float(q.chgv), 2), "ap": round(float(q.ap), 1), "rr": round(float(q.rr), 1),
            "m": {"mkt": int(q.mkt) + 1, "vol": int(q.vol3), "chg": int(q.chg), "appr": int(q.appr), "react": int(q.react), "room": int(q.room), "st": int(q.st)}, "beh": int(q.beh)})
assert len({x["sym"] for x in out}) == 100
w = lambda p, a: open(p, "w").write("[\n" + ",\n".join(json.dumps(x, separators=(",", ":"), ensure_ascii=False) for x in a) + "\n]\n")
w("classify/charts.json", out)
# every past case as one short code: year+month, combination, then the classes, behaviour and reward reached (half steps, at most 9)
CO = ["zone_swing", "range", "channel", "flip", "break"]; h = lambda x: str(min(9, int(x * 2)))
P = [f"{r.date:%y%m}{CO.index(r.combo)}{int(r.mkt)+1}{r.vol3}{r.chg}{r.appr}{r.react}{r.room}{r.st if r.rs == r.rs else 1}{r.beh}{h(r.b15)}{h(r.t15)}{h(r.b25)}{h(r.t25)}" for r in e.sort_values("date").itertuples()]
w("classify/past.json", P); print(len(P), P[0])
D = pd.DataFrame([{**x["m"], "combo": x["combo"], "side": x["side"], "dt": x["d"][119]} for x in out]); print(D.dt.min(), D.dt.max()); [print(D[c].value_counts().to_dict(), c) for c in ("combo", "side", "mkt", "vol", "chg", "appr", "react", "room")]
