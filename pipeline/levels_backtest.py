"""Backtest of every level of the trade logic (config/trade_levels.json), for the Backtest view of Best setups. Runs in every site build.

Each level is the trade logic as it stood after one round of Himanshu's calls. Every level is run on the same past cases of all stocks:
the frozen history (see level_cases.py) plus the cases since, found again from the latest prices. So the results grow by a day after
each close, and a new level in the config is worked out over the whole history at the next build. The trades themselves are run by
pipeline/levels_backtest.js, because it shares assets/plan.js with Best setups and the charts page.
"""
import gzip
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

from common import RAW, ROOT, SITE_DATA, read_json
from level_cases import CUT, OLD, find

CONFIG = ROOT / "config" / "trade_levels.json"


def build(uni):
    with gzip.open(OLD, "rt") as f:
        old = json.load(f)
    rows, days = find([u["symbol"] for u in uni], f"{pd.Timestamp(CUT) + pd.Timedelta(days=1):%Y-%m-%d}")
    out = SITE_DATA / "levels"
    out.mkdir(parents=True, exist_ok=True)
    data = {"days": old["days"] + days, "rows": old["rows"] + rows, "stocks": len(uni)}
    r = subprocess.run(["node", str(Path(__file__).with_name("levels_backtest.js")), str(CONFIG), str(out)], input=json.dumps(data), text=True, capture_output=True, timeout=600)
    if r.returncode:
        raise RuntimeError(r.stderr[-600:])
    return r.stdout.strip()


if __name__ == "__main__":
    print(build(read_json(RAW / "universe.json")), file=sys.stderr)
