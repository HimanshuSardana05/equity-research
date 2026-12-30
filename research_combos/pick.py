"""Pick a batch of recent examples at random and write them for the page: python3 pick.py
Random within combination and side, one per stock, and only from events whose 20 following candles have all traded.
What happened next is never looked at when choosing."""
import json, numpy as np, pandas as pd
import engine as E
from prices import load_prices
from ranges import find_ranges, tick_size
BATCH, SEED, FROM, BACK = "b1", 20261229, "2026-06-01", 120
ev, base = pd.read_pickle("/tmp/ev/ev2.pkl")
rec = ev[(ev.date >= FROM)].reset_index(drop=True)
rng, used, chosen = np.random.default_rng(SEED), set(), []
for combo in ("break", "range", "channel", "flip", "zone_swing"):   # rarest first, so its stocks are still free
    for side in (1, -1):
        p, k = rec[(rec.combo == combo) & (rec.side == side)], 0
        for i in rng.permutation(p.index):
            if k == 5: break
            if p.loc[i, "sym"] in used: continue
            used.add(p.loc[i, "sym"]); chosen.append(p.loc[i]); k += 1
        assert k == 5, (combo, side, k)
# second set: strength gives an answer on every chart; for each combination and side, one strong stock and one weak
r2_ = ev[(ev.date >= "2026-01-01")].reset_index(drop=True); g2, second = np.random.default_rng(SEED + 1), []
for combo in ("break", "range", "channel", "flip", "zone_swing"):
    for side in (1, -1):
        for strong in (True, False):
            p = r2_[(r2_.combo == combo) & (r2_.side == side) & ((r2_.rs > .7) if strong else (r2_.rs < .3)) & ~r2_.sym.isin(used)]
            i = g2.permutation(p.index)[0]; used.add(p.loc[i, "sym"]); second.append(p.loc[i])
lots = json.load(open("/tmp/ev/live_raw.json"))["lots"]
uni = {u["symbol"]: u for u in json.load(open("../data/raw/universe.json"))}
order = ["zone_swing", "range", "channel", "flip", "break"]
out = []
r2 = lambda x: round(float(x), 2)
for batch, combo in [(b, c) for b in (BATCH, "b2") for c in order]:
    grp = [e for e in (chosen if batch == BATCH else second) if e["combo"] == combo]
    for n, j in enumerate(rng.permutation(len(grp)), 1):
        e = grp[j]; s, t = e.sym, int(e.t)
        d = load_prices(s).dropna(subset=["open", "high", "low", "close"]); d = d[d.volume > 0]
        O, H, L, C, V = (d[k].to_numpy(float) for k in ("open", "high", "low", "close", "volume"))
        H, L = np.maximum.reduce([O, H, C]), np.minimum.reduce([O, L, C])
        assert d.index[t] == e.date
        a = t - BACK + 1
        zs = E.fast_zones(H, L, C, V, E.sma_atr(H, L, C), t - 1)
        sw = E.fast_swings(E.swing_table(H, L), C, t - 1, max(0, t - 600))
        rg = []
        for q, o in enumerate(find_ranges(H, L, C, tick_size(C[-1]))):
            if o["id"] <= t - 1 and (o["end"] is None or o["end"] >= t):
                b = E.bands_at(o, t)
                if b: rg.append({"k": o["kind"], "from": o["start"] - a, "b": [r2(x) for x in b[:4]], "sl": round(o["slope"], 5), "on": bool(q == e.rq)})
        lo, hi = e.lo - 1e-6, e.hi + 1e-6
        out.append({"id": f"{batch}-{sum(o['id'].startswith(batch) for o in out)+1:02d}", "combo": combo, "second": e.second, "side": int(e.side), "sym": s,
            "name": (uni.get(s) or {}).get("name") or (uni.get(s) or {}).get("company") or s, "ind": (uni.get(s) or {}).get("industry"),
            "d": [x.strftime("%Y-%m-%d") for x in d.index[a:t + 21]], "o": [r2(x) for x in O[a:t+21]], "h": [r2(x) for x in H[a:t+21]],
            "l": [r2(x) for x in L[a:t+21]], "c": [r2(x) for x in C[a:t+21]], "v": [int(x) for x in V[a:t+21]], "n": BACK,
            "zones": [{"lo": r2(z[0]), "hi": r2(z[1]), "n": z[2], "s": z[3]} for z in zs],
            "sw": [{"p": r2(x[0]), "s": x[1], "bk": bool(x[2]), "at": x[3] - a} for x in sw], "rg": rg,
            "atr": r2(e.atr), "lot": lots.get(s), "lv": [r2(e.lo), r2(e.hi)], "L": [round(e.L, 2), int(e.L_end) - a, e.L_why], "S": [round(e.S, 2), int(e.S_end) - a, e.S_why],
            "rs": None if pd.isna(e.rs) else round(float(e.rs), 2), "mk": round(float(e.mk50), 4), "vol": round(float(e.vol), 1), "past": round(float(e.past), 2)})
        x = out[-1]; assert len(x["c"]) == BACK + 20 and x["c"][BACK-1] == r2(C[t])
with open("page/examples.json", "w") as f: f.write("[\n" + ",\n".join(json.dumps(x, separators=(",", ":"), ensure_ascii=False) for x in out) + "\n]\n")
print(len(out), len(used)); D = pd.DataFrame(out)
print(D.groupby("combo")[["side"]].sum().T.to_string()); print(D[["id","sym","name","rs"]].head(3)); print("no rs", D.rs.isna().sum())
D["dt"] = [x["d"][119] for x in out]; print(D.dt.min(), D.dt.max()); print("L", D.L.str[0].mean(), "S", D.S.str[0].mean())

# ---- figures for the Trade logic view
ev["w"] = np.where(ev.rs > .7, ev.L, np.where(ev.rs < .3, ev.S, np.nan)); ev["ag"] = np.where(ev.rs > .7, ev.S, np.where(ev.rs < .3, ev.L, np.nan))
ev["mid"] = np.where((ev.rs >= .3) & (ev.rs <= .7), (ev.L + ev.S) / 2, np.nan)
g = ev.dropna(subset=["w"]); m = lambda s: [round(float(s.mean()), 3), int(s.count()), round(float((s > 0).mean()), 3)]
st = {"years": [[int(y), round(q.w.mean(), 3), round(q.ag.mean(), 3), len(q)] for y, q in g.groupby(g.date.dt.year)],
      "with": {k: m(g.w[c]) for k, c in (("old", g.date < "2025"), ("new", g.date >= "2025"))},
      "against": {k: m(g.ag[c]) for k, c in (("old", g.date < "2025"), ("new", g.date >= "2025"))},
      "combo": {c: {"n": len(q), "L": m(q.L), "S": m(q.S), "w": m(q.w.dropna()), "ag": m(q.ag.dropna())} for c, q in ev.groupby("combo")},
      "n": len(ev), "stocks": int(ev.sym.nunique()), "base": {"L": m(base.L), "S": m(base.S)}, "allL": m(ev.L), "allS": m(ev.S)}
v1 = ev[(ev.combo != "break")].w.dropna(); st["v1"] = m(v1)
json.dump(st, open("page/stats.json", "w")); print(json.dumps(st))
