"""Add a set of 20 charts to page/examples.json: python3 pick_next.py b3, then b4 (after pick.py and classes.py)
Built around what the first 70 calls left open: daily range shrinking, steady or growing in near equal numbers, five stocks with no
clear strength (the ones to skip), and fast moves into the level for the half-candle idea. New stocks only.
b4 has eight stocks in the strongest 10%, so that charts which pass and fail the version 3 rules are mixed.
What happened next is never looked at when choosing."""
import json, sys, numpy as np, pandas as pd
import engine as E
from prices import load_prices
from ranges import find_ranges, tick_size
BATCH, FROM, BACK = sys.argv[1], "2025-07-01", 120
SEED = {"b3": 20261231, "b4": 20270101}[BATCH]
e, *_ = pd.read_pickle("/tmp/ev/cls.pkl"); r2 = lambda x: round(float(x), 2); rng = np.random.default_rng(SEED)
old = [x for x in json.load(open("page/examples.json")) if not x["id"].startswith(BATCH)]
used = {x["sym"] for x in old} | {x["sym"] for x in json.load(open("classify/charts.json"))}
pool = e[(e.date >= FROM) & e.rs.notna()]
# combination, number of charts; breakouts are few because neither side has paid
combos = [c for c, n in (("break", 2), ("range", 4), ("channel", 4), ("flip", 5), ("zone_swing", 5)) for _ in range(n)]
got = []
for i, c in enumerate(combos):
    side, chg = (1, -1)[i % 2], (0, 2, 1)[i % 3]
    st = 1 if i % 5 == 4 else (0, 2)[(i // 2) % 2]                # weak, strong, and every fifth in the middle
    fast = c != "break" and i % 3 != 2
    p = pool[(pool.combo == c) & (pool.side == side) & ~pool.sym.isin(used)]
    if BATCH == "b4" and i % 5 in (1, 3): p, st = p[p.rs > .9], 2
    for f in (lambda q: (q.chg == chg) & (q.st == st) & ((q.ap > 2) | (not fast)), lambda q: (q.chg == chg) & (q.st == st), lambda q: (q.chg == chg) & ((q.st == 1) == (st == 1)), lambda q: q.chg == chg, lambda q: q.st == st):
        q = p[f(p)]
        if len(q): break
    if not len(q): q = pool[(pool.combo == c) & ~pool.sym.isin(used)]
    r = q.iloc[int(rng.integers(len(q)))]; used.add(r.sym); got.append(r)
lots = json.load(open("/tmp/ev/live_raw.json"))["lots"]; uni = {u["symbol"]: u for u in json.load(open("../data/raw/universe.json"))}; out = []
for j in rng.permutation(len(got)):
    q = got[j]; s, t = q.sym, int(q.t); d = load_prices(s).dropna(subset=["open", "high", "low", "close"]); d = d[d.volume > 0]
    O, H, L, C, V = (d[k].to_numpy(float) for k in ("open", "high", "low", "close", "volume")); H, L = np.maximum.reduce([O, H, C]), np.minimum.reduce([O, L, C])
    assert d.index[t] == q.date; a = t - BACK + 1; w = slice(a, t + 21)
    zs = E.fast_zones(H, L, C, V, E.sma_atr(H, L, C), t - 1); sw = E.fast_swings(E.swing_table(H, L), C, t - 1, max(0, t - 600)); rg = []
    for z, o in enumerate(find_ranges(H, L, C, tick_size(C[-1]))):
        if o["id"] <= t - 1 and (o["end"] is None or o["end"] >= t):
            b = E.bands_at(o, t)
            if b: rg.append({"k": o["kind"], "from": o["start"] - a, "b": [r2(x) for x in b[:4]], "sl": round(o["slope"], 5), "on": bool(z == q.rq)})
    u = uni.get(s) or {}
    out.append({"id": f"{BATCH}-{len(out)+1:02d}", "combo": q.combo, "second": q.second, "side": int(q.side), "sym": s, "name": u.get("name") or u.get("company") or s, "ind": u.get("industry"),
        "d": [x.strftime("%Y-%m-%d") for x in d.index[w]], "o": [r2(x) for x in O[w]], "h": [r2(x) for x in H[w]], "l": [r2(x) for x in L[w]], "c": [r2(x) for x in C[w]], "v": [int(x) for x in V[w]], "n": BACK,
        "zones": [{"lo": r2(z[0]), "hi": r2(z[1]), "n": z[2], "s": z[3]} for z in zs], "sw": [{"p": r2(x[0]), "s": x[1], "bk": bool(x[2]), "at": x[3] - a} for x in sw], "rg": rg,
        "atr": r2(q.atr), "lot": lots.get(s), "lv": [r2(q.lo), r2(q.hi)], "L": [round(q.L, 2), int(q.L_end) - a, q.L_why], "S": [round(q.S, 2), int(q.S_end) - a, q.S_why],
        "rs": round(float(q.rs), 2), "mk": round(float(q.mk50), 4), "vol": round(float(q.vol), 1), "past": round(float(q.past), 2)})
    assert len(out[-1]["c"]) == BACK + 20 and out[-1]["c"][BACK-1] == r2(C[t])
with open("page/examples.json", "w") as f: f.write("[\n" + ",\n".join(json.dumps(x, separators=(",", ":"), ensure_ascii=False) for x in old + out) + "\n]\n")
D = pd.DataFrame(got); print(D[["combo", "side", "chg", "st", "ap", "vol3", "date"]].to_string()); print(D.chg.value_counts().to_dict(), D.st.value_counts().to_dict(), D.side.sum(), (D.ap > 2).sum())
assert len({x["sym"] for x in old + out}) == len(old + out)
