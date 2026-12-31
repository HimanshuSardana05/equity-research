"""Market state for each day, from the stocks themselves: an equal-weight index and each stock's 12-1 month strength rank."""
import pandas as pd, numpy as np
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import engine
from prices import load_prices, PRICES
def c(s): 
    d=load_prices(s); return s, d["close"][(d.volume>0)&(d.index>="2014-06-01")]
def build(path="/tmp/ev/mkt.pkl"):
    with ProcessPoolExecutor() as ex: P=pd.DataFrame(dict(ex.map(c, sorted(p.stem for p in PRICES.glob("*.csv")), chunksize=8)))
    P=P[P.notna().sum(axis=1)>100]
    r=P.pct_change(fill_method=None).clip(-.25,.25).mean(axis=1); ix=(1+r.fillna(0)).cumprod()
    mk=pd.DataFrame({"mk50":ix/ix.rolling(50).mean()-1,"mk20":ix/ix.shift(20)-1,"breadth":(P>P.rolling(50).mean()).sum(axis=1)/P.notna().sum(axis=1)})
    rs=(P.shift(21)/P.shift(252)-1).rank(axis=1,pct=True); rs20=(P/P.shift(20)-1).rank(axis=1,pct=True)
    pd.to_pickle((mk,rs,rs20),path)
if __name__=="__main__": build()
