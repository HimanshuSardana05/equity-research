"""Ranges and channels on completed daily candles, per Himanshu's levels spec.

Three walks look for them side by side: one builds flat ranges from reversal swings, two build channels (or ranges,
when price drifts sideways) from pivots with 10 and 12 candles either side. Four alternating turns that pass every
filter start an object; later turns can widen its bands; it ends on a close beyond a band (``break``) or after 120
candles that reach neither band (``expiry``). A walk has at most one live object.

The walks keep state from their first candle, so always pass a stock's history from the same start: a moving start
can change which objects are found.
"""
from __future__ import annotations

import numpy as np

REVERSAL_TICKS, REVERSAL_ATR = 2, 0.5
ATR_PERIOD = 14
CLUSTER_RATIO = 0.1
MIN_WIDTH_ATR, MIN_WIDTH_TICKS = 3.0, 4.5
BREAKOUT_RATIO = 0.05
EXPIRY_BARS = 120
MAX_DRIFT_WIDTHS = 1.0
MIN_CONTAINMENT = 0.9
SIDEWAYS_WIDTHS = 0.25
SLOPE_AGREEMENT_WIDTHS = 0.55
MAX_WICK_BEYOND_WIDTHS = 0.25
MIN_CLOSE_SPREAD_WIDTHS = 0.5
MIN_DURATION_BARS = 15
FLAT_CANDLE_SHARE, FLAT_CANDLE_MIN_BARS = 0.3, 40
TURN_WINDOWS = (10, 12)
DUPLICATE_OVERLAP = 0.5
REARM_ATR, REARM_BARS = 1.0, 12
# minTradedShare is not tested: it compares candles with the slots inside each session, and a session has one daily candle


def tick_size(price: float) -> float:
    """NSE cash-market tick by price (circular NSE/CMTR/67133, in force since 15 April 2025)."""
    for limit, tick in ((1000, 0.05), (5000, 0.10), (10000, 0.50), (20000, 1.0)):
        if price < 250:
            return 0.01
        if price <= limit:
            return tick
    return 5.0


def range_atr(high, low, close):
    prev = np.r_[close[0], close[:-1]]
    tr = np.maximum.reduce([high - low, np.abs(high - prev), np.abs(low - prev)])
    sums = np.r_[0.0, np.cumsum(tr)]
    end = np.arange(1, len(tr) + 1)
    start = np.maximum(0, end - ATR_PERIOD)
    return (sums[end] - sums[start]) / (end - start)


def reversal_turns(high, low, close, atr, tick):
    """{confirming bar: (kind, extreme bar, price)}; kind is 1 for a high and -1 for a low."""
    out, direction, extreme, at = {}, 0, close[0], 0
    for t in range(1, len(close)):
        threshold = max(REVERSAL_TICKS * tick, REVERSAL_ATR * atr[t])
        if direction == 0:
            if high[t] >= extreme + threshold:
                direction, extreme, at = 1, high[t], t
            elif low[t] <= extreme - threshold:
                direction, extreme, at = -1, low[t], t
        elif direction == 1:
            if high[t] > extreme:
                extreme, at = high[t], t
            elif low[t] <= extreme - threshold:
                out[t] = (1, at, float(extreme))
                direction, extreme, at = -1, low[t], t
        elif low[t] < extreme:
            extreme, at = low[t], t
        elif high[t] >= extreme + threshold:
            out[t] = (-1, at, float(extreme))
            direction, extreme, at = 1, high[t], t
    return out


def alternating_pivots(high, low, window):
    """Full-window pivots accepted by alternation, as (confirming bar, kind, extreme bar, price) in order. A same-kind
    pivot is accepted only if at least as extreme as the one it replaces; both stay in the list."""
    n, out, last = len(high), [], None
    if n < 2 * window + 1:
        return out
    view = np.lib.stride_tricks.sliding_window_view
    mid = slice(window, n - window)
    is_high = high[mid] == view(high, 2 * window + 1).max(axis=1)
    is_low = low[mid] == view(low, 2 * window + 1).min(axis=1)
    for k in np.flatnonzero(is_high ^ is_low):
        i = int(k) + window
        kind, price = (1, float(high[i])) if is_high[k] else (-1, float(low[i]))
        if last is not None and last[0] == kind and (price - last[1]) * kind < 0:
            continue
        last = (kind, price)
        out.append((i + window, kind, i, price))
    return out


def _pad(lo, hi, tick):
    gap = max(0.0, (tick - (hi - lo)) / 2)
    return [lo - gap, hi + gap]


def _candidate(turns, t, channel, high, low, close, atr, tick, others):
    """The object four trailing turns make at bar t, or None if a filter rejects it."""
    if len(turns) < 4:
        return None
    first = turns[0][1]
    life = t - first
    bars = np.arange(first, t + 1)
    c = close[first:t + 1]

    def edges(slope):
        at_t = [(kind, price - slope * (b - t)) for kind, b, price in turns]
        return [p for k, p in at_t if k > 0], [p for k, p in at_t if k < 0]

    slope = 0.0
    if channel:
        num = den = 0.0
        for kind in (1, -1):
            b = np.array([x[1] for x in turns if x[0] == kind], float)
            p = np.array([x[2] for x in turns if x[0] == kind])
            b -= b.mean()
            num += float((b * (p - p.mean())).sum())
            den += float((b * b).sum())
        slope = num / den if den else 0.0
    highs, lows = edges(slope)
    if channel:
        width = min(highs) - max(lows)
        if width <= 0:
            return None
        x = bars - bars.mean()
        drift = float((x * (c - c.mean())).sum() / (x * x).sum()) * life
        if abs(drift) < SIDEWAYS_WIDTHS * width:
            channel, slope = False, 0.0
            highs, lows = edges(0.0)
        elif abs(slope * life - drift) / width > SLOPE_AGREEMENT_WIDTHS:
            return None
    tolerance = CLUSTER_RATIO * (max(highs) - min(lows))
    width = min(highs) - max(lows)
    if (max(highs) - min(highs) > tolerance or max(lows) - min(lows) > tolerance or width <= 0
            or (channel and abs(slope) * life / width > MAX_DRIFT_WIDTHS)
            or width < MIN_WIDTH_ATR * atr[t] or round(width / tick, 6) < MIN_WIDTH_TICKS or life < MIN_DURATION_BARS):
        return None
    h, l = high[first:t + 1], low[first:t + 1]
    if np.mean(h == l) >= FLAT_CANDLE_SHARE and life < FLAT_CANDLE_MIN_BARS:
        return None
    shift = slope * (bars - t)
    c, h, l = c - shift, h - shift, l - shift
    upper, lower = _pad(min(highs), max(highs), tick), _pad(min(lows), max(lows), tick)
    top, bottom = upper[1], lower[0]
    p10, p90 = np.percentile(c, [10, 90])
    if (c.max() > top + BREAKOUT_RATIO * width or c.min() < bottom - BREAKOUT_RATIO * width
            or np.mean((c >= bottom) & (c <= top)) < MIN_CONTAINMENT
            or max(h.max() - top, bottom - l.min()) / width > MAX_WICK_BEYOND_WIDTHS
            or (p90 - p10) / width < MIN_CLOSE_SPREAD_WIDTHS):
        return None
    for o in others:
        move = o["slope"] * (t - o["id"])
        o_top, o_bottom = o["upper"][1] + move, o["lower"][0] + move
        union = max(top, o_top) - min(bottom, o_bottom)
        if union > 0 and (min(top, o_top) - max(bottom, o_bottom)) / union >= DUPLICATE_OVERLAP:
            return None
    return {"kind": "range" if not channel else "rising" if slope > 0 else "falling", "slope": slope, "start": first,
            "id": t, "upper": upper, "lower": lower, "steps": [(t, *upper, *lower)], "touches": [],
            "end": None, "reason": None, "quiet": 0, "wait": {}}


def _touch(o, t, high, low, close, atr, bands):
    """Edge touches: a candle that reaches a band from outside it, once per visit."""
    prev = close[t - 1]
    for edge, (lo, hi) in bands.items():
        w = o["wait"].get(edge)
        if w:
            if w["out"] is not None:
                away = max(w["lo"] - prev, prev - w["hi"])
                if away >= w["rearm"] or t >= w["out"] + REARM_BARS:
                    w = o["wait"][edge] = None
            elif close[t] < w["lo"] or close[t] > w["hi"]:
                w["out"] = t
            if w:
                continue
        if lo <= prev <= hi or low[t] > hi or high[t] < lo:
            continue
        o["touches"].append((t, edge))
        o["wait"][edge] = {"lo": lo, "hi": hi, "rearm": REARM_ATR * atr[t], "out": None}


def find_ranges(high, low, close, tick) -> list[dict]:
    """Every range and channel, oldest first. Bands are prices at the identification bar ``id``; at bar t they are
    ``slope * (t - id)`` higher. ``steps`` lists (bar whose close set them, upper low, upper high, lower low, lower high)."""
    high, low, close = (np.asarray(x, float) for x in (high, low, close))
    if len(close) < 2:
        return []
    atr = range_atr(high, low, close)
    walks = [{"channel": False, "turns": reversal_turns(high, low, close, atr, tick), "tail": [], "live": None}]
    for window in TURN_WINDOWS:
        confirmed = {t: (kind, b, p) for t, kind, b, p in alternating_pivots(high, low, window)}
        walks.append({"channel": True, "turns": confirmed, "tail": [], "live": None})
    found = []
    for t in range(1, len(close)):
        for w in walks:
            o = w["live"]
            if not o:
                continue
            move = o["slope"] * (t - o["id"])
            bands = {k: (o[k][0] + move, o[k][1] + move) for k in ("upper", "lower")}
            _touch(o, t, high, low, close, atr, bands)
            slack = BREAKOUT_RATIO * (bands["upper"][1] - bands["lower"][0])
            if close[t] > bands["upper"][1] + slack or close[t] < bands["lower"][0] - slack:
                o["end"], o["reason"] = t, "break"
            else:
                reached = any(low[t] <= hi and high[t] >= lo for lo, hi in bands.values())
                o["quiet"] = 0 if reached else o["quiet"] + 1
                if o["quiet"] >= EXPIRY_BARS:
                    o["end"], o["reason"] = t, "expiry"
            if o["end"] is not None:
                w["live"], w["tail"] = None, []
        for w in walks:
            turn = w["turns"].get(t)
            if not turn or high[turn[1]] == low[turn[1]]:
                continue
            o = w["live"]
            if o:
                price = turn[2] - o["slope"] * (turn[1] - o["id"])
                band = o["upper"] if turn[0] > 0 else o["lower"]
                slack = CLUSTER_RATIO * (o["upper"][1] - o["lower"][0])
                if band[0] - slack <= price <= band[1] + slack and not band[0] <= price <= band[1]:
                    band[0], band[1] = min(band[0], price), max(band[1], price)
                    o["steps"].append((t, *o["upper"], *o["lower"]))
                continue
            tail = w["tail"]
            if tail and tail[-1][0] == turn[0]:
                tail[-1] = turn
            else:
                tail.append(turn)
                del tail[:-4]
            others = [x["live"] for x in walks if x is not w and x["live"]]
            w["live"] = _candidate(tail, t, w["channel"], high, low, close, atr, tick, others)
            if w["live"]:
                found.append(w["live"])
    for o in found:
        del o["quiet"], o["wait"]
    return found
