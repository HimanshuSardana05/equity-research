"""Combination events: where two or more of the app's chart markings meet, on daily candles, with no look-ahead.

On each day the levels are the ones the app would have shown at the PREVIOUS close (same rules as
pipeline/level_indicator.py with the daily settings in levels.py, and pipeline/ranges.py). `fast_levels` is a quicker
version of DailyLevelIndicator; check.py compares the two. An event is recorded when today's candle reaches a place
where two markings meet. Nothing about what follows is used to pick it.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
import numpy as np
from ranges import find_ranges, range_atr, tick_size  # noqa: E402

ZS, ZP, SUP, ATRP, SWB, SWH = 250, 10, 10, 20, 20, 120
BARS = 600


def sma_atr(h, l, c, n=ATRP):
    pc = np.r_[np.nan, c[:-1]]
    tr = np.fmax(h - l, np.fmax(np.abs(h - pc), np.abs(l - pc)))
    tr[0] = 0
    s = np.r_[0.0, np.cumsum(tr)]
    out = np.full(len(c), np.nan)
    out[n:] = (s[n + 1:] - s[1:-n]) / n
    return out


def fast_zones(H, L, C, V, A, t):
    """Zones shown at the close of t, from the 250 candles before t. [lo, hi, touches, side]"""
    a = max(0, t - ZS)
    h, l = H[a:t], L[a:t]
    n = len(h)
    if n < 3:
        return []
    at = A[a + 19:t] if a else A[:t]   # the app's band ATR skips the first 19 candles of the window
    at = at[~np.isnan(at)]
    if not len(at) or at.mean() <= 0:
        return []
    band = at.mean()
    unit = A[t - 1] if A[t - 1] > 0 else band
    ph, pl = np.full(n + 2 * ZP, -np.inf), np.full(n + 2 * ZP, np.inf)
    ph[ZP:-ZP], pl[ZP:-ZP] = h, l
    W = np.lib.stride_tricks.sliding_window_view
    mh, ml = W(ph, ZP).max(1), W(pl, ZP).min(1)
    ish = (h >= mh[:n]) & (h >= mh[ZP + 1:ZP + 1 + n])
    isl = (l <= ml[:n]) & (l <= ml[ZP + 1:ZP + 1 + n])
    ish[[0, -1]] = isl[[0, -1]] = False
    ps, anchor = [], None
    for r in np.flatnonzero(ish ^ isl):
        s, p = (1, h[r]) if ish[r] else (-1, l[r])
        if anchor and anchor[0] == s and anchor[1] == p and r - anchor[2] <= SUP:
            continue
        ps.append(p)
        anchor = (s, p, r)
    ps = np.sort(ps)
    rows, i, last = [], 0, C[t]
    while i < len(ps):
        j = int(np.searchsorted(ps, ps[i] + band, "right"))
        lo, hi, k = ps[i], ps[j - 1], j - i
        if k >= 2 and max(lo - last, last - hi, 0) / unit <= 3:
            rows.append((float(lo), float(hi), k, 1 if lo > last else -1 if hi < last else 0))
        i = j
    rows.sort(key=lambda r: -round(1 - np.exp(-r[2] / 7.163), 2))
    return rows[:3]


def swing_table(H, L):
    """Every bar that is a left-side swing candidate, with the bar that breaks it (or a big number)."""
    n, out = len(H), []
    for side, v in ((1, H), (-1, -L)):
        for r in range(SWB, n - 1):
            if v[r] < v[r - SWB:r].max() or v[r] < v[r + 1]:
                continue
            b = np.flatnonzero(v[r + 1:] > v[r])
            out.append((r, side, float(H[r] if side > 0 else L[r]), r + 1 + int(b[0]) if len(b) else 10**9))
    out.sort(key=lambda x: (x[0], x[1] == -1))
    return out


def fast_swings(tab, C, t, first):
    """[price, side, broken, pivot bar, break bar] shown at the close of t; first = first bar of the 600-candle window."""
    start = max(first + SWB, t + 1 - SWH)
    best = {}
    for r, side, p, br in tab:
        if r < start:
            continue
        if r >= t:
            break
        b = br if br <= t else None
        if b is not None and b <= r + SWB:
            continue
        conf = r + SWB < t + 1
        broken = conf and b is not None
        hold = (b if broken else t) - r
        if p not in best or hold > best[p][5]:
            best[p] = (p, side, broken, r, b, hold)
    if not best:
        return []
    k = max(1, -(-len(best) * 50 // 100))
    cut = sorted((x[5] for x in best.values()), reverse=True)[k - 1]
    kept = [x for x in best.values() if x[5] >= cut]
    c = C[t]
    up = sorted((x for x in kept if x[0] > c), key=lambda x: x[0])[:1]
    eq = [x for x in kept if x[0] == c]
    dn = sorted((x for x in kept if x[0] < c), key=lambda x: -x[0])[:1]
    return [x[:5] for x in up + eq + dn]


def bands_at(o, t):
    """Bands of a range at bar t as known at the close of t-1."""
    st = [s for s in o["steps"] if s[0] <= t - 1]
    if not st:
        return None
    s, m = st[-1], o["slope"] * (t - o["id"])
    return s[1] + m, s[2] + m, s[3] + m, s[4] + m, st[-1]


TOUCH, MEET = 0.25, 0.5     # ATRs: how near counts as reaching a level; how near two markings must be to meet
STOP, TARGET, HOLD = 1.5, 3.0, 20
COST = 0.0015


def outcome(O, H, L, C, atr, t, d):
    """R multiple of a trade opened at the next open: stop 1.5 ATR, target 3 ATR, else out after 20 candles.
    A candle that reaches both counts as the stop."""
    if t + HOLD >= len(C):   # wait for all 20 candles, or trades that ended early would be over-counted
        return None
    e, k = O[t + 1], atr[t]
    risk = STOP * k
    stop, tgt = e - d * risk, e + d * TARGET * k
    for i in range(t + 1, t + 1 + HOLD):
        if d * (O[i] - stop) <= 0:
            return d * (O[i] - e) / risk - COST * e / risk, i, "stop"
        if (L[i] <= stop) if d > 0 else (H[i] >= stop):
            return -1 - COST * e / risk, i, "stop"
        if (H[i] >= tgt) if d > 0 else (L[i] <= tgt):
            return TARGET / STOP - COST * e / risk, i, "target"
    return d * (C[t + HOLD] - e) / risk - COST * e / risk, t + HOLD, "time"


def near(a, b, tol):
    return max(a[0], b[0]) - min(a[1], b[1]) <= tol


def events(O, H, L, C, V, start):
    n = len(C)
    A, atr = sma_atr(H, L, C), range_atr(H, L, C)
    tab, rngs = swing_table(H, L), find_ranges(H, L, C, tick_size(C[-1]))
    v20 = np.convolve(np.where(V > 0, V, 0), np.ones(20), "full")[:n] / 20
    out, last = [], {}
    for t in range(max(start, 260), n):
        p, k = C[t - 1], atr[t - 1]
        if not k > 0:
            continue
        first = max(0, t - BARS)
        zs = fast_zones(H, L, C, V, A, t - 1)
        sw = fast_swings(tab, C, t - 1, first)
        live = []
        for q, o in enumerate(rngs):
            if o["id"] <= t - 1 and (o["end"] is None or o["end"] >= t):
                b = bands_at(o, t)
                if b:
                    live.append((q, o["kind"], b))
        tol, meet = TOUCH * k, MEET * k
        for side in (1, -1):  # 1: a level above price (ceiling), -1: below (floor)
            z = [x for x in zs if (x[3] == side)]
            s = [(x[0], x[0], x[1], x[2], x[3], x[4]) for x in sw if (x[0] - p) * side > 0]
            r = [(b[0], b[1], q, kd) if side > 0 else (b[2], b[3], q, kd) for q, kd, b in live]
            r = [x for x in r if ((x[0] - p) if side > 0 else (p - x[1])) > 0]
            reach = lambda x: (H[t] >= x[0] - tol) if side > 0 else (L[t] <= x[1] + tol)
            z, s, r = [x for x in z if reach(x)], [x for x in s if reach(x)], [x for x in r if reach(x)]
            own = [x for x in s if x[2] == side and not x[3]]           # SH above / SL below, unbroken
            flip = [x for x in s if x[2] == -side and x[3] and 3 <= t - x[5] <= 60]  # broken SL above / broken SH below
            cand = []
            zs_ = next(((a, b) for a in z for b in own if near(a, b, meet)), None)
            rz = next(((a, b) for a in r for b in z if a[3] == "range" and near(a, b, meet)), None)
            rs = next(((a, b) for a in r for b in own if a[3] == "range" and near(a, b, meet)), None)
            cz = next(((a, b) for a in r for b in own + z if a[3] != "range" and near(a, b, meet)), None)
            fz = next(((a, b) for a in flip for b in z if near(a, b, meet)), None)
            edge = r[0] if r else None
            brk = False
            if edge:
                w = next(b for q, _, b in live if q == edge[2])
                slack = 0.05 * (w[1] - w[2])
                brk = C[t] > edge[1] + slack if side > 0 else C[t] < edge[0] - slack
            crossed = [x for x in own + z if (C[t] > x[1] if side > 0 else C[t] < x[0])]
            if brk and crossed:
                cand.append(("break", edge, crossed[0]))
            elif rz or rs:
                cand.append(("range", *(rz or rs)))
            elif cz:
                cand.append(("channel", *cz))
            elif fz:
                cand.append(("flip", *fz))
            elif zs_:
                cand.append(("zone_swing", *zs_))
            for combo, a, b in cand:
                if t - last.get((combo, side), -99) < 10:   # one event per visit
                    last[(combo, side)] = t
                    continue
                last[(combo, side)] = t
                lo, hi = min(a[0], b[0]), max(a[1], b[1])
                rg = H[t] - L[t]
                past = (C[t] - hi) / k if side > 0 else (lo - C[t]) / k
                opp = [x for x in zs if x[3] == -side] + [(x[0], x[0]) for x in sw if (x[0] - p) * side < 0]
                back = min([((p - x[1]) if side > 0 else (x[0] - p)) / k for x in opp], default=None)
                e = {"t": t, "combo": combo, "side": side, "lo": lo, "hi": hi, "past": past, "atr": atr[t],
                     "second": "swing" if len(b) == 6 else "zone", "touches": max([x[2] for x in z], default=0),
                     "rkind": a[3] if combo in ("range", "channel", "break") else None,
                     "rq": a[2] if combo in ("range", "channel", "break") else None,
                     "n_marks": len(z) + len(own) + len(r) + len(flip),
                     "clv": (C[t] - L[t]) / rg if rg > 0 else 0.5,
                     "body": (C[t] - O[t]) / k,
                     "vol": V[t] / v20[t - 1] if v20[t - 1] > 0 else None,
                     "tr20": (C[t] / C[t - 20] - 1), "tr50": C[t] / C[t - 49:t + 1].mean() - 1,
                     "tr200": C[t] / C[t - 199:t + 1].mean() - 1,
                     "mom": C[t - 21] / C[t - 252] - 1, "room_back": back, "atrp": atr[t] / C[t]}
                for d, nm in ((1, "L"), (-1, "S")):
                    x = outcome(O, H, L, C, atr, t, d)
                    e[nm] = x[0] if x else None
                    e[nm + "_end"], e[nm + "_why"] = (x[1], x[2]) if x else (None, None)
                out.append(e)
    return out
