"""5-minute candles, and the support/resistance zones the level indicator was designed to find in them.

Yahoo gives 5-minute candles for the last 60 days only, while zones want 100 sessions. The first run stores what there
is and every later run adds to it, so zones use all stored sessions and reach the full 100 after about two months. The
store lives in data/cache (kept between runs by the workflow's cache, not committed); if it is lost it starts again at 60 days.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from common import ROOT, yf_symbol
from level_indicator import LevelIndicator

STORE = ROOT / "data" / "cache" / "intraday"
KEEP_SESSIONS = 130     # 100 for the zones, one before them for the ATR, the current one, and some to replay
MIN_SESSIONS = 40       # do not find zones in fewer earlier sessions than this
COLS = ["open", "high", "low", "close", "volume"]


def _path(sym):
    return STORE / f"{sym.replace('&', '_')}.csv.gz"


def load_intraday(sym) -> pd.DataFrame:
    p = _path(sym)
    if not p.exists():
        return pd.DataFrame(columns=COLS, index=pd.DatetimeIndex([], name="time"))
    return pd.read_csv(p, parse_dates=["time"], index_col="time")


def _clean(d: pd.DataFrame) -> pd.DataFrame:
    d = d.rename(columns=str.lower)[COLS].dropna(subset=["high", "low", "close"])
    d.index = pd.to_datetime(d.index)
    if d.index.tz is not None:
        d.index = d.index.tz_convert("Asia/Kolkata").tz_localize(None)
    d.index.name = "time"
    return d


def update_intraday(symbols: list[str], batch=50, only_missing=False) -> int:
    """Add the latest 5-minute candles: 60 days for a stock with none (or a gap), otherwise the last few sessions."""
    import yfinance as yf
    STORE.mkdir(parents=True, exist_ok=True)
    groups = {"60d": [], "5d": []}
    recent = pd.Timestamp.now(tz="Asia/Kolkata").tz_localize(None).normalize() - pd.Timedelta(days=5)
    for s in symbols:
        old = load_intraday(s)
        if old.empty or old.index[-1] < recent:
            groups["60d"].append(s)
        elif not only_missing:
            groups["5d"].append(s)
    done = 0
    for period, syms in groups.items():
        for i in range(0, len(syms), batch):
            chunk = syms[i:i + batch]
            try:
                data = yf.download([yf_symbol(s) for s in chunk], period=period, interval="5m", auto_adjust=False,
                                   group_by="ticker", progress=False, threads=True)
            except Exception as e:
                print("5-minute download fail", chunk[0], repr(e), flush=True)
                continue
            for s in chunk:
                try:
                    new = _clean(data[yf_symbol(s)])
                    if new.empty:
                        continue
                    d = pd.concat([load_intraday(s), new])
                    d = d[~d.index.duplicated(keep="last")].sort_index()
                    days = d.index.normalize()
                    d = d[days >= days.unique()[-KEEP_SESSIONS:][0]]
                    d.round(2).to_csv(_path(s))
                    done += 1
                except Exception as e:
                    print("5-minute fail", s, repr(e))
    return done


def split_adjusted(sym, prices: pd.DataFrame) -> pd.DataFrame:
    """Stored candles of sessions that also have a daily candle, on the daily prices' split adjustment."""
    d = load_intraday(sym)
    day = d.index.normalize()
    daily = prices["close"].reindex(day).to_numpy(float)
    d, day, daily = d[daily > 0].copy(), day[daily > 0], daily[daily > 0]
    if d.empty:
        return d
    ratio = daily / d["close"].groupby(day).transform("last").to_numpy(float)
    scale = np.where(abs(ratio - 1) > 0.15, ratio, 1.0)  # stored before a split or bonus: put on today's scale
    for k in ("open", "high", "low", "close"):
        d[k] = (d[k].fillna(d["close"]).to_numpy(float) * scale).round(2)
    d["high"], d["low"] = d[["open", "high", "close"]].max(axis=1), d[["open", "low", "close"]].min(axis=1)
    return d


def _candles(sym, prices: pd.DataFrame) -> pd.DataFrame:
    """The same candles in the columns the level indicator reads."""
    d = split_adjusted(sym, prices)
    # Yahoo gives the 09:15 candle no volume although it traded: only a candle that never moved had no trades
    volume = d["volume"].where(d["high"] == d["low"], d["volume"].clip(lower=1))
    return pd.DataFrame({"time": d.index.strftime("%Y-%m-%d %H:%M"), "session": d.index.strftime("%Y-%m-%d"),
                         "volume": volume.to_numpy(float), **{k: d[k].to_numpy(float) for k in ("high", "low", "close")}})


def zones_by_session(sym, prices: pd.DataFrame) -> dict:
    """{date: zones in play at that day's close}, each found in the sessions before it, plus how many there were."""
    c = _candles(sym, prices)
    if c.empty:
        return {}
    ind, out = LevelIndicator(), {}
    sessions = c["session"].unique()
    for k in range(MIN_SESSIONS, len(sessions)):
        lo, hi = c["session"].searchsorted(sessions[max(0, k - ind.ZONE_SESSIONS - 1)]), c["session"].searchsorted(sessions[k], "right")
        w = c.iloc[lo:hi].reset_index(drop=True)
        w.loc[len(w) - 1, "close"] = float(prices["close"].loc[pd.Timestamp(sessions[k])])  # the official daily close
        z = ind.zones(w)
        for col in ("firstPivotTime", "lastPivotTime"):
            z[col] = z[col].astype(str).str[:10]
        out[sessions[k]] = {"zones": z, "sessions": min(k, ind.ZONE_SESSIONS)}
    return out
