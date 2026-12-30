"""Setups that formed in the last two sessions, with what similar past cases did next: python3 live.py"""
import csv, json, re, numpy as np, pandas as pd
from concurrent.futures import ProcessPoolExecutor
import engine as E
from prices import load_prices, PRICES
from ranges import find_ranges, tick_size
BACK, DAYS = 120, 2
r2 = lambda x: round(float(x), 2)
def arr(s):
    d = load_prices(s).dropna(subset=["open", "high", "low", "close"]); d = d[d.volume > 0]
    O, H, L, C, V = (d[k].to_numpy(float) for k in ("open", "high", "low", "close", "volume"))
    return d.index, O, np.maximum.reduce([O, H, C]), np.minimum.reduce([O, L, C]), C, V
def one(s):
    ix, O, H, L, C, V = arr(s)
    if len(C) < 400: return []
    n, r = len(C), C[-250:]; j = r[1:] / r[:-1]
    if ((j < .6) | (j > 1.7)).any(): return []
    out = []
    for e in E.events(O, H, L, C, V, n - max(40, DAYS + 20)):
        t = e["t"]
        if t < n - DAYS: continue
        a = t - BACK + 1; zs = E.fast_zones(H, L, C, V, E.sma_atr(H, L, C), t - 1); sw = E.fast_swings(E.swing_table(H, L), C, t - 1, max(0, t - 600)); rg = []
        for q, o in enumerate(find_ranges(H, L, C, tick_size(C[-1]))):
            if o["id"] <= t - 1 and (o["end"] is None or o["end"] >= t):
                b = E.bands_at(o, t)
                if b: rg.append({"k": o["kind"], "from": o["start"] - a, "b": [r2(x) for x in b[:4]], "sl": round(o["slope"], 5), "on": bool(q == e["rq"])})
        f = lambda x: [r2(v) for v in x[a:]]
        out.append({"id": f"n-{ix[t]:%Y%m%d}-{s.replace('&', '_')}-{e['combo'][:2]}{'u' if e['side'] > 0 else 'd'}", "live": True, "combo": e["combo"], "second": e["second"], "side": int(e["side"]), "sym": s,
            "d": [x.strftime("%Y-%m-%d") for x in ix[a:]], "o": f(O), "h": f(H), "l": f(L), "c": f(C), "v": [int(x) for x in V[a:]], "n": BACK,
            "zones": [{"lo": r2(z[0]), "hi": r2(z[1]), "n": z[2], "s": z[3]} for z in zs], "sw": [{"p": r2(x[0]), "s": x[1], "bk": bool(x[2]), "at": x[3] - a} for x in sw],
            "rg": rg, "atr": r2(e["atr"]), "lv": [r2(e["lo"]), r2(e["hi"])], "vol": round(float(e["vol"] or 1), 1), "date": ix[t].strftime("%Y-%m-%d")})
    return out
if __name__ == "__main__":
    with ProcessPoolExecutor() as ex: R = [x for q in ex.map(one, sorted(p.stem for p in PRICES.glob("*.csv")), chunksize=8) for x in q]
    mk, rs, _ = pd.read_pickle("/tmp/ev/mkt.pkl"); last = rs.index[-1]
    R = [x for x in R if x["date"] >= str(rs.index[-DAYS].date())]
    uni = {u["symbol"]: u for u in json.load(open("../data/raw/universe.json"))}
    lots = {}
    for q in csv.reader(open("/tmp/ev/lots.csv")):
        q = [c.strip() for c in q]
        if len(q) > 2 and q[2].isdigit(): lots[q[1]] = int(q[2])
    meet = {}
    for l in open("../data/raw/events/board_meetings.jsonl"):
        m = json.loads(l); meet.setdefault(m.get("symbol"), []).append(m)
    for x in R:
        v = rs.loc[x["date"]].get(x["sym"]); x["rs"] = None if pd.isna(v) else round(float(v), 2)
        x["due"] = None
        for m in meet.get(x["sym"], []):
            g = re.search(r"Meeting Date: (\d+-\w+-\d+)", m.get("text", ""))
            if g and "esult" in m["text"] and pd.Timestamp(g[1]) > last: x["due"] = str(pd.Timestamp(g[1]).date())
        x["mk"] = round(float(mk.mk50[x["date"]]), 4); x["name"], x["ind"] = uni.get(x["sym"], {}).get("name", x["sym"]), uni.get(x["sym"], {}).get("industry"); x["lot"] = lots.get(x["sym"])
    json.dump({"R": R, "lots": lots, "last": str(last.date())}, open("/tmp/ev/live_raw.json", "w"))
    print(len(R), last.date(), len(lots)); 
    for x in R: print(x["date"], x["sym"], x["combo"], x["side"], x["rs"], x["lot"], x["c"][119])
