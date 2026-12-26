"""Pivot zones: horizontal lines that divide a stock's whole price history, per Himanshu's levels spec.

The spec reads 15-minute candles over the whole history with 48 either side. Free 15-minute data goes back only 60
days, so this uses daily candles over the whole history with 2 either side: 48 fifteen-minute candles are 1.9 NSE
sessions, and a daily high or low is the same price as the 15-minute one that made it.

A session's lines use only the candles before it, and are rebuilt from nothing for the next one.
"""
from __future__ import annotations

from bisect import bisect_left, insort

import numpy as np

from ranges import alternating_pivots

PIVOT_WINDOW = 2       # daily candles either side
RANGE_DIVISOR = 8
MIN_WIDTH_TICKS = 4
MIDDLE_HALF = True
MOVED_OUT_FIRST = False


class Replay:
    """Applies the acceptance rules to pivots in confirmation order."""

    def __init__(self, width, middle_half=MIDDLE_HALF, moved_out_first=MOVED_OUT_FIRST):
        self.width, self.middle_half, self.moved_out_first = width, middle_half, moved_out_first
        self.prices, self.lines, self.latest = [], {}, {}

    def add(self, kind, bar, price):
        self.latest[kind] = price
        if self._accepts(kind, price):
            insort(self.prices, price)
            self.lines[price] = (kind, bar)

    def _accepts(self, kind, price):
        p = self.prices
        if not p:
            return True
        if price > p[-1]:
            return price - p[-1] >= self.width
        if price < p[0]:
            return p[0] - price >= self.width
        i = bisect_left(p, price)
        if p[i] == price:
            return False
        lower, upper = p[i - 1], p[i]
        if min(price - lower, upper - price) < self.width:
            return False
        if self.middle_half and not 0.25 <= (price - lower) / (upper - lower) <= 0.75:
            return False
        if self.moved_out_first:
            opposite = self.latest.get(-kind)
            out = 0.0 if opposite is None else opposite - upper if kind < 0 else lower - opposite
            if out < self.width:
                return False
        return True


def lines_by_session(high, low, tick, sessions, window=PIVOT_WINDOW) -> list[list]:
    """For each of the last ``sessions`` candles, the lines in force during it: [price, kind, bar of the pivot]."""
    high, low = np.asarray(high, float), np.asarray(low, float)
    pivots, prev = [], None
    for p in alternating_pivots(high, low, window):
        if prev is None or p[1:2] + p[3:] != prev:
            pivots.append(p)
        prev = p[1:2] + p[3:]
    tops, bottoms = np.maximum.accumulate(high), np.minimum.accumulate(low)
    out, replay, used = [], None, 0
    for s in range(max(1, len(high) - sessions), len(high)):
        width = max((tops[s - 1] - bottoms[s - 1]) / RANGE_DIVISOR, MIN_WIDTH_TICKS * tick)
        if replay is None or width != replay.width:  # a new high or low changes the spacing: start again
            replay, used = Replay(width), 0
        while used < len(pivots) and pivots[used][0] < s:
            replay.add(*pivots[used][1:])
            used += 1
        out.append([[p, *replay.lines[p]] for p in replay.prices])
    return out
