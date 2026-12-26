"""5-minute, 15-minute and 1-hour candles for the Company chart, with the levels found in each.

All three are built from the stored 5-minute candles (intraday.py), counted from the 09:15 open, so the last 1-hour
candle is the 15 minutes from 15:15. Per Himanshu's levels spec, swing levels and ranges/channels are found in the
chart's own candles. Zones and pivot lines are the same on every time frame: the page takes them from the company file.

minTradedShare (at least 70% of a range's candles traded) is not tested: Nifty 500 stocks trade in nearly every slot.
"""
from __future__ import annotations

import os
from bisect import bisect_left
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from common import ROOT, write_json
from intraday import split_adjusted
from level_indicator import LevelIndicator
from prices import load_prices
from ranges import find_ranges, tick_size

OUT = ROOT / "app" / "data" / "intraday"
FRAMES = {5: 20, 15: 130, 60: 130}   # minutes: sessions sent to the page
OPEN_MINUTE = 9 * 60 + 15


def resample(d: pd.DataFrame, minutes: int) -> pd.DataFrame:
    """Candles of `minutes`, counted from the open of each session."""
    if minutes == 5:
        return d[["open", "high", "low", "close"]]
    step, day = pd.Timedelta(minutes=minutes), d.index.normalize()
    begin = day + pd.Timedelta(minutes=OPEN_MINUTE)
    start = begin + (d.index - begin) // step * step
    return d.groupby(start).agg(open=("open", "first"), high=("high", "max"), low=("low", "min"), close=("close", "last"))


def swings_by_candle(high, low, close, session) -> list[list]:
    """LevelIndicator.swingLevels at every candle, in one pass: [price, side, confirmed, broken, pivot candle, hold]."""
    ind, n = LevelIndicator, len(close)
    bars, first = ind.SWING_PIVOT_BARS, np.flatnonzero(np.r_[True, session[1:] != session[:-1]])
    number = np.searchsorted(first, np.arange(n), "right") - 1
    pivots = []     # in the order the class visits them: by candle, the high first
    for side, v, price in ((1, high, high), (-1, -low, low)):
        for r in range(bars, n - 1):
            if v[r] >= v[r - bars:r].max() and v[r] >= v[r + 1]:
                later = v[r + 1:] > v[r]
                b = r + 1 + int(later.argmax()) if later.any() else n
                pivots.append((r, -side, side, float(price[r]), b))
    pivots.sort()
    rows, out = [p[0] for p in pivots], []
    for t in range(n):
        s = number[t] - ind.SWING_HISTORY_SESSIONS + 1
        start, best = min(first[s] if s >= 0 else 0, max(t + 1 - ind.SWING_HISTORY_BARS, 0)), {}
        for r, _, side, price, b in pivots[bisect_left(rows, start):bisect_left(rows, t)]:
            if b <= t and b <= r + bars:
                continue
            confirmed, broken = r + bars <= t, b <= t
            hold = (b if broken else t) - r
            if price not in best or hold > best[price][5]:
                best[price] = [price, side, confirmed, broken, r, hold]
        if not best:
            out.append([])
            continue
        position = max(1, -(-len(best) * ind.SWING_TOP_PERCENT // 100))
        cutoff = sorted((x[5] for x in best.values()), reverse=True)[position - 1]
        kept, c = sorted((x for x in best.values() if x[5] >= cutoff), key=lambda x: x[0]), close[t]
        above, below = [x for x in kept if x[0] > c], [x for x in kept if x[0] < c]
        out.append(above[:ind.SWING_PER_SIDE] + [x for x in kept if x[0] == c] + below[-ind.SWING_PER_SIDE:])
    return out


def _delta(v) -> list[int]:
    return np.diff(np.asarray(v, dtype=np.int64), prepend=0).tolist()


def frame(d: pd.DataFrame, sessions: int) -> dict:
    """Candles and levels of one time frame. Times are minutes from the first day, prices are paise, and both are
    stored as steps to keep the file small; levels point at candles by position."""
    high, low, close = (d[k].to_numpy(float) for k in ("high", "low", "close"))
    day, n = d.index.normalize(), len(d)
    found = find_ranges(high, low, close, tick_size(close[-1]))
    s = int(day.searchsorted(day.unique()[-sessions:][0]))
    s = max(0, min([s, *(o["start"] - 10 for o in found if o["end"] is None)]))   # a live range is always whole
    swings, open_, segs = swings_by_candle(high, low, close, day.to_numpy()), {}, []
    for i in range(s, n):
        for price, side, _, broken, _, _ in swings[i]:
            k = (price, side, broken)
            if k in open_ and open_[k][4] == i - s - 1:
                open_[k][4] = i - s
            else:
                open_[k] = [round(price, 2), side, int(broken), i - s, i - s]
                segs.append(open_[k])
    w = d.iloc[s:]
    c = (w["close"] * 100).round().astype(np.int64)
    return {
        "day0": w.index[0].strftime("%Y-%m-%d"),
        "t": _delta((w.index - w.index[0].normalize()) // pd.Timedelta(minutes=1)), "c": _delta(c),
        **{k: ((w[name] * 100).round().astype(np.int64) - c).tolist() for k, name in (("o", "open"), ("h", "high"), ("l", "low"))},
        "swings": [[round(p, 2), side, int(conf), int(broken), r - s, hold] for p, side, conf, broken, r, hold in swings[-1]],
        "swing_history": segs,
        "ranges": [{"kind": o["kind"], "from": o["start"] - s, "found": o["id"] - s, "slope": round(o["slope"], 6),
                    "to": None if o["end"] is None else o["end"] - s, "why": o["reason"],
                    "steps": [[x[0] - s, *(round(y, 2) for y in x[1:])] for x in o["steps"]],
                    "touches": [[t - s, 1 if edge == "upper" else -1] for t, edge in o["touches"]]}
                   for o in found if o["start"] >= s]}


def _one(sym: str):
    path = OUT / f"{sym.replace('&', '_')}.json"
    try:
        d = split_adjusted(sym, load_prices(sym))
        if d.index.normalize().nunique() < 5:
            path.unlink(missing_ok=True)
            return sym, "no candles"
        write_json(path, {str(m): frame(resample(d, m), n) for m, n in FRAMES.items()})
        return sym, None
    except Exception as e:
        path.unlink(missing_ok=True)
        return sym, repr(e)[:200]


def build(symbols: list[str]) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    bad = 0
    with ProcessPoolExecutor(max(1, os.cpu_count() or 2)) as ex:
        for sym, err in ex.map(_one, symbols, chunksize=4):
            if err:
                bad += 1
                print("short time frames:", sym, err)
    return len(symbols) - bad
