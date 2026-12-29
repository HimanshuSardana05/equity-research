"""fast_levels must give exactly what the app's DailyLevelIndicator gives."""
import random, sys
import engine as E
from levels import DailyLevelIndicator, _candles
from prices import load_prices, PRICES
ind, bad, n = DailyLevelIndicator(), 0, 0
random.seed(1)
for s in random.sample(sorted(p.stem for p in PRICES.glob("*.csv")), 25):
    d = load_prices(s).dropna(subset=["open", "high", "low", "close"])
    d = d[d.volume > 0]
    if len(d) < 700: continue
    H, L, C, V = (d[k].to_numpy(float) for k in ("high", "low", "close", "volume"))
    A, tab = E.sma_atr(H, L, C), E.swing_table(H, L)
    for t in random.sample(range(620, len(d)), 12):
        c = _candles(d.iloc[:t + 1], 600)
        z = [(r.low, r.high, r.touches, {"above": 1, "below": -1}.get(r.side, 0)) for r in ind.zones(c).itertuples()]
        w = [(r.price, 1 if r.side == "high" else -1, bool(r.broken)) for r in ind.swingLevels(c).itertuples()]
        fz = E.fast_zones(H, L, C, V, A, t); fw = [x[:3] for x in E.fast_swings(tab, C, t, max(0, t - 599))]
        n += 1
        if [tuple(map(float, x)) for x in z] != [tuple(map(float, x)) for x in fz] or [tuple(map(float,x)) for x in w] != [tuple(map(float,x)) for x in fw]:
            bad += 1
            if bad < 4: print(s, t, z, fz, w, fw, sep="\n ")
print(f"{n} days compared, {bad} differ")
