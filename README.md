# Nifty 500 Research Desk

A personal equity research app for Nifty 500 companies. It keeps a growing history of prices,
fundamentals, filings and results expectations, then flags companies that look over- or
undervalued and says why. Research tooling only; this is not investment advice.

## What's in it

The pages sit in five sections: Charts, Movers, Company, Screen and More (`app/assets/nav.js`). On a phone the sections are at the bottom.

| Page | What it answers |
|---|---|
| Charts: At a level | The landing page: a full-screen feed of charts, one sliding over the other, for stocks whose latest candles broke, held or turned back at a zone, swing level, range or channel. Tap a chart for the possible reasons and figures; the button at the top right filters (pipeline/reasons.py). On the Company chart, double tap a range or channel to carry it on to the right until the chart is closed |
| Movers: Movers | Main gainers, losers and volume of the day, week (5 sessions) and month (21 sessions), each with the headline that best fits the move; market breadth, sectors, saved stocks and results expected soon (pipeline/movers.py) |
| Setups | Recent candle patterns at support or resistance and the evidence behind each. Every card shows the last 30 candles with zones and levels; the Chart / Text switch brings back the written reasons |
| Surprises | Stocks to watch because unexpected news and an unusual move arrived together, each with its headlines and a chart with support and resistance (pipeline/surprises.py) |
| Ranges | Stocks moving inside a range or channel now, or that broke out of one in the last 20 sessions, each with its chart (pipeline/ranges.py). Also stocks close to an edge, with the edges of ranges that ended in the last year extended to today, and where two edges meet (pipeline/range_edges.py) |
| Screen | Which companies pass the Coffee Can filter, how they score on Buffett-style quality, and which look cheap or expensive |
| Company | Price chart, valuation history (PE, P/B, EV/EBITDA, P/S) against its own median and the sector median, fundamentals by year, reverse DCF, fair-value range, Coffee Can grid, Buffett checks, where the return came from, how it differs from peers, results expectations, filings |
| Sector peers | Sector median valuation through time, what the market rewards in the sector, peer fundamentals by year, a peer table with quality-justified PE |
| Factor vs factor | Scatter any two measures across the universe or one sector, coloured by valuation verdict |
| Movers: Filings | NSE filings for Nifty 500 companies, accumulated daily. Routine compliance notices are hidden until asked for |
| Method | The valuation logic and its assumptions |
| Zones (zones.html) | Zone-to-zone behaviour: for any stock, each deflection, whether it reached the opposite zone, time spent in zones and zones broken per breakout; plus a deflecting vs directional screener (pipeline/zones.py) |

## Levels on the Company chart

| Level | Read from | Code |
|---|---|---|
| 5-minute zones (drawn lighter, tagged 5m) | 5-minute candles, up to 100 sessions. Yahoo serves only the last 60 days, so `data/cache/intraday` collects them and the window fills up over the first two months | `pipeline/intraday.py`, `pipeline/level_indicator.py` |
| Daily zones (tagged R and S) | Daily candles, 250 sessions. Setups, Surprises, Backtest, Research and Zones all use these, because 5-minute history is too short to test on | `pipeline/levels.py` |
| Swing levels | Daily candles | `pipeline/level_indicator.py` |
| Ranges and channels | Daily candles, from the first one stored | `pipeline/ranges.py` |
| 1-hour, 15-minute and 5-minute charts (Company page) | Swing levels and ranges come from the chart's own candles, built from the stored 5-minute ones up to the last close; zones and pivot lines are the daily chart's | `pipeline/timeframes.py` |
| Pivot lines | Daily candles over the whole history with 2 either side, standing in for 15-minute candles with 48 either side | `pipeline/pivot_lines.py` |

Check the detectors with `python -m unittest discover tests`.

Charts use TradingView's open-source [lightweight-charts](https://github.com/tradingview/lightweight-charts).

## Data sources and terms of use

* **Google News RSS**: headlines per company, linked to the original publisher.
* **NSE**: the Nifty 500 constituents CSV, the daily bhavcopy (official closing prices) and the public RSS feeds for announcements, results and board meetings. These are static public files.
* **Yahoo Finance via yfinance**: split-adjusted price history, about 4 annual years plus recent quarters of statements, and analyst estimates. It's unofficial and meant for personal research.
* **Screener.in**: Screener's terms don't allow automated scraping, so the app never fetches it. To get 10-12 years of history (needed for the full Coffee Can test), open a company on screener.in while logged in, click **Export to Excel**, and commit the file to `data/screener_exports/` (naming it `SYMBOL.xlsx` is easiest). The next run imports it, and those years take priority over Yahoo's.

## How it updates

`.github/workflows/update.yml` runs:

* **16:00 IST, Monday to Friday**: stores the day's closes, collects new filings, refreshes fundamentals for companies that just reported plus a rotating slice of the others, rebuilds every metric and redeploys the site. NSE publishes its official closing file at about 16:33 IST, so this run uses Yahoo's closes for the day.
* **16:45 IST, Monday to Friday**: the same update again, replacing Yahoo's closes with NSE's official ones. GitHub can start scheduled runs hours late.
* **Saturday morning**: a full price re-sync from Yahoo (which picks up split adjustments) and a larger fundamentals refresh.
* **On push** of a Screener export or app change: a rebuild.

Raw history (`data/raw/`) is committed so the record keeps growing. It includes a weekly record of every verdict (`data/raw/verdicts.csv`), so verdicts can later be checked against prices. The site's JSON is regenerated on every run and deployed to GitHub Pages; it isn't committed.

## Run locally

```bash
pip install -r requirements.txt
python pipeline/run.py full        # first time: full backfill
python pipeline/run.py daily       # everyday update
python pipeline/build_site.py && cd dist && python -m http.server 8000
```

Valuation assumptions (risk-free rate, equity risk premium, terminal growth, Coffee Can thresholds) are in `pipeline/common.py` under `CONFIG`.

## Valuation logic

1. **Coffee Can (primary)**: revenue growth above 10% and ROCE above 15% in every one of the last 10 years (ROE for lenders).
2. **Buffett-style quality**: durable ROE, low debt, stable margins, free cash generation, cash conversion, and the retained-earnings test.
3. **Damodaran-style valuation**: reverse DCF (the growth the price implies), a two-stage FCFE value range, and relative value against the company's own history and a quality-adjusted sector regression.

The verdict blends the three valuation signals and lists the reasons behind it.

## Daily PDF

`node report/daily_pdf.js out.pdf --date YYYY-MM-DD` makes the PDF that is emailed after market close: Ranges, Surprises and
Best setups, one big chart a page with short notes under it, then the levels of the trade logic. It opens the published `site`
branch and uses the site's own drawing code and data, so changes to levels, ranges or the trade logic show up without changing it.
Exit code 3 means the site has no prices for that day (holiday, or the update has not finished). It needs Playwright with Chromium.
