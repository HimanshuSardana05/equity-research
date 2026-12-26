"""Daily prices.

* Backfill / weekly re-sync: Yahoo Finance via yfinance, full history. open/high/low/close are adjusted for splits
  and bonus issues (what charts show). The "adj" column is Yahoo's dividend factor (Adj Close / Close): multiply
  prices by it for total-return figures (the backtest and research do this).
* A daily close that jumps like a split or bonus triggers a Yahoo re-download for that stock the same day.
* Daily append: NSE's official end-of-day bhavcopy (public archive file, out at about 16:33 IST).
* The 16:00 IST run is earlier than that file, so it stores Yahoo's bar for the day and lists those stocks in
  data/raw/provisional.json. The next run that finds the official file overwrites them.
"""
from __future__ import annotations

import io
import zipfile
from datetime import date, datetime, time, timedelta, timezone

import pandas as pd
import requests

from common import PRICES, RAW, UA, read_json, write_json, yf_symbol

BHAV_URL = "https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{d}_F_0000.csv.zip"


IST = timezone(timedelta(hours=5, minutes=30))
SETTLED = time(15, 50)  # market closes 15:30 IST; Yahoo runs up to 15 minutes behind
PROVISIONAL = RAW / "provisional.json"  # {symbol: date} for bars still waiting for NSE's official close

COLS = ["open", "high", "low", "close", "volume", "adj"]


def price_path(sym):
    return PRICES / f"{sym}.csv"


def load_prices(sym) -> pd.DataFrame:
    p = price_path(sym)
    if not p.exists():
        return pd.DataFrame(columns=COLS)
    df = pd.read_csv(p, parse_dates=["date"]).set_index("date").sort_index()
    for c in COLS:
        if c not in df:
            df[c] = float("nan")
    df["adj"] = df["adj"].fillna(1.0)
    return df[~df.index.duplicated(keep="last")][COLS]


def save_prices(sym, df: pd.DataFrame):
    df = df[~df.index.duplicated(keep="last")].sort_index()
    out = df.reindex(columns=COLS).copy()
    out.index.name = "date"
    for c in ("open", "high", "low", "close"):
        out[c] = out[c].round(2)
    out["volume"] = out["volume"].fillna(0).astype("int64")
    out["adj"] = out["adj"].fillna(1.0).round(6)
    out.to_csv(price_path(sym), date_format="%Y-%m-%d")


def drop_unfinished(df: pd.DataFrame, now: datetime | None = None) -> pd.DataFrame:
    """Remove today's bar while the market is still trading: Yahoo serves a half-finished one."""
    now = now or datetime.now(IST)
    if now.time() >= SETTLED:
        return df
    return df[df.index < pd.Timestamp(now.date())]


def provisional_date(sym) -> str | None:
    """Date of the stock's bar that still waits for NSE's official close. Don't cache results for that bar."""
    return (read_json(PROVISIONAL, {}) or {}).get(sym)


def append_yahoo_today(symbols: list[str], batch=50, now: datetime | None = None) -> list[str]:
    """Store today's Yahoo bar, marked provisional, for stocks that have no bar for today yet."""
    import yfinance as yf
    now = now or datetime.now(IST)
    if now.weekday() >= 5 or now.time() < SETTLED:
        return []
    today = pd.Timestamp(now.date())
    prov = read_json(PROVISIONAL, {}) or {}
    need = [s for s in symbols if today not in load_prices(s).index]
    done = []
    for i in range(0, len(need), batch):
        chunk = need[i:i + batch]
        data = yf.download([yf_symbol(s) for s in chunk], period="5d", interval="1d", auto_adjust=False,
                           group_by="ticker", progress=False, threads=True)
        for s in chunk:
            try:
                d = data[yf_symbol(s)].dropna(subset=["Close"])
                d.index = pd.to_datetime(d.index).tz_localize(None).normalize()
                if today not in d.index:  # exchange holiday, or Yahoo has no bar for this stock
                    continue
                r = d.loc[today]
                df = load_prices(s)
                df.loc[today] = [float(r["Open"]), float(r["High"]), float(r["Low"]), float(r["Close"]),
                                 int(r["Volume"]), 1.0]
                save_prices(s, df)
                prov[s] = now.date().isoformat()
                done.append(s)
            except Exception as e:
                print("yf today fail", s, e)
    write_json(PROVISIONAL, prov)
    return done


def backfill_yf(symbols: list[str], period="max", batch=50):
    """Download (or re-download, re-adjusting for splits) history from Yahoo."""
    import yfinance as yf
    done = []
    for i in range(0, len(symbols), batch):
        chunk = symbols[i:i + batch]
        tickers = [yf_symbol(s) for s in chunk]
        data = yf.download(tickers, period=period, interval="1d", auto_adjust=False,
                           group_by="ticker", progress=False, threads=True)
        for s, t in zip(chunk, tickers):
            try:
                d = data[t] if isinstance(data.columns, pd.MultiIndex) else data  # one stock can come either way
                d = d[["Open", "High", "Low", "Close", "Volume"] + (["Adj Close"] if "Adj Close" in d else [])].dropna(subset=["Close"])
                if d.empty:
                    continue
                d = d.copy()
                d["adj"] = (d["Adj Close"] / d["Close"]).clip(0.01, 1.5) if "Adj Close" in d else 1.0
                # yfinance's Close here is split-adjusted only; scale O/H/L consistently with it
                d = d.rename(columns={"Open": "open", "High": "high", "Low": "low", "Close": "close", "Volume": "volume"}).drop(columns=["Adj Close"], errors="ignore")
                d.index = pd.to_datetime(d.index).tz_localize(None).normalize()
                if period != "max":  # merge recent rows into stored history
                    old = load_prices(s)
                    d = pd.concat([d, old])  # stored (official) bars win; only missing days are added
                d = drop_unfinished(d)
                save_prices(s, d)
                done.append(s)
            except Exception as e:
                print("yf price fail", s, e)
    return done


def fetch_bhavcopy(d: date) -> pd.DataFrame | None:
    url = BHAV_URL.format(d=d.strftime("%Y%m%d"))
    try:
        r = requests.get(url, headers=UA, timeout=30)
        if r.status_code != 200 or not r.content.startswith(b"PK"):
            return None
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            df = pd.read_csv(z.open(z.namelist()[0]))
        df = df[df["SctySrs"].isin(["EQ", "BE", "BZ"])]
        return df[["TckrSymb", "OpnPric", "HghPric", "LwPric", "ClsPric", "TtlTradgVol"]].rename(
            columns={"TckrSymb": "symbol", "OpnPric": "open", "HghPric": "high", "LwPric": "low",
                     "ClsPric": "close", "TtlTradgVol": "volume"})
    except Exception as e:
        print("bhavcopy fail", d, e)
        return None


def append_bhavcopies(symbols: list[str], lookback_days=10) -> list[str]:
    """Append official NSE closes for every trading day missing from stored history."""
    last_dates = {}
    prov = read_json(PROVISIONAL, {}) or {}
    for s in symbols:
        df = load_prices(s)
        if s in prov:  # count a provisional bar as missing, so the official one replaces it
            df = df[df.index < pd.Timestamp(prov[s])]
        last_dates[s] = df.index.max().date() if len(df) else None
    known = [d for d in last_dates.values() if d]
    if not known:
        return []
    start = max(min(known), date.today() - timedelta(days=lookback_days))
    days = [start + timedelta(days=i) for i in range(1, (date.today() - start).days + 1)]
    fetched = []
    for d in days:
        if d.weekday() >= 5:
            continue
        bc = fetch_bhavcopy(d)
        if bc is None:
            continue
        fetched.append(d.isoformat())
        bc = bc.set_index("symbol")
        for s in symbols:
            if s in bc.index and (last_dates[s] is None or last_dates[s] < d):
                row = bc.loc[s]
                if isinstance(row, pd.DataFrame):
                    row = row.iloc[0]
                df = load_prices(s)
                df.loc[pd.Timestamp(d)] = [float(row["open"]), float(row["high"]), float(row["low"]),
                                           float(row["close"]), int(row["volume"]), 1.0]
                save_prices(s, df)
                last_dates[s] = d
                if s in prov and d.isoformat() >= prov[s]:
                    del prov[s]
    if PROVISIONAL.exists():
        write_json(PROVISIONAL, prov)
    return fetched


SPLIT_FALL, SPLIT_RISE = 0.6, 1.7  # a one-day close ratio outside these limits is treated as a split or bonus


def unadjusted_split(df: pd.DataFrame, bars=10) -> bool:
    """Did a close in the last ``bars`` candles move like a split or bonus the history has not been adjusted for?"""
    r = (df["close"] / df["close"].shift()).tail(bars)
    return bool(((r < SPLIT_FALL) | (r > SPLIT_RISE)).any())


def corporate_action_suspects(symbols: list[str]) -> list[str]:
    """Stocks to download again because of a split-like move. Yahoo can adjust its history a day or more after the
    event, so a stock stays on this list for 10 sessions or until its history is adjusted."""
    return [s for s in symbols if unadjusted_split(load_prices(s))]
