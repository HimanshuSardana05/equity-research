import pandas as pd, numpy as np
from concurrent.futures import ProcessPoolExecutor
import engine as E
from prices import load_prices
ev,_=pd.read_pickle("/tmp/ev/ev2.pkl")
X={"1.5/3/20":(1.5,3,20,0),"1.5/1.5/10":(1.5,1.5,10,0),"2/6/40":(2,6,40,0),"2/trail3/60":(2,99,60,3)}
def sim(O,H,L,C,a,t,d,s,g,h,tr):
    if t+1+h>=len(C): return np.nan
    e=O[t+1]; r=s*a; st=e-d*r; tg=e+d*g*a; b=e; cost=E.COST*e/r
    for i in range(t+1,t+1+h):
        if d*(O[i]-st)<=0: return d*(O[i]-e)/r-cost
        if (L[i]<=st if d>0 else H[i]>=st): return d*(st-e)/r-cost
        if (H[i]>=tg if d>0 else L[i]<=tg): return g/s-cost
        if tr:
            b=max(b,H[i]) if d>0 else min(b,L[i]); st=max(st,b-tr*a) if d>0 else min(st,b+tr*a)
    return d*(C[t+h]-e)/r-cost
def one(x):
    s,g=x; d=load_prices(s).dropna(subset=["open","high","low","close"]); d=d[d.volume>0]
    O,H,L,C=(d[k].to_numpy(float) for k in ("open","high","low","close"))
    return [(i,*[sim(O,H,L,C,a,int(t),sd,*p) for p in X.values() for sd in (1,-1)]) for i,t,a in g]
if __name__=="__main__":
    ev=ev.reset_index(drop=True)
    with ProcessPoolExecutor() as ex: R=[r for q in ex.map(one,[(s,list(zip(g.index,g.t,g.atr))) for s,g in ev.groupby("sym")],chunksize=8) for r in q]
    R=pd.DataFrame(R).set_index(0).sort_index()
    def st(v,m):
        k=v.notna(); v,m=v[k],m[k]; g=v.groupby(m).agg(["sum","size"]); u=v.mean(); return f"n={len(v):5d} {u:+.3f}±{np.sqrt(((g['sum']-u*g['size'])**2).sum())/len(v):.3f}"
    for j,nm in enumerate(X):
        L_,S_=R[1+2*j],R[2+2*j]
        for per,q in (("16-24",ev.date<"2025"),("25-26",ev.date>="2025")):
            hi,lo=q&(ev.rs>.7),q&(ev.rs<.3)
            # both directions pooled, so the market's own drift largely cancels
            w=pd.concat([L_[hi],S_[lo]]);a=pd.concat([S_[hi],L_[lo]]); m=ev.m
            print(nm,per,"strongL",st(L_[hi],m[hi]),"weakS",st(S_[lo],m[lo]),"WITH",st(w,m[w.index]),"AGAINST",st(a,m[a.index]))
        
    ev["w"]=np.where(ev.rs>.7,ev.L,np.where(ev.rs<.3,ev.S,np.nan)); ev["ag"]=np.where(ev.rs>.7,ev.S,np.where(ev.rs<.3,ev.L,np.nan))
    ev["y"]=ev.date.dt.year; print(ev.groupby("y")[["w","ag"]].mean().round(3).T.to_string())
    print(ev.groupby("combo")[["w","ag"]].agg(["mean","count"]).round(3).to_string())
    r=ev[(ev.date>="2026-06-01")&(ev.date<="2026-11-27")]; print(r.groupby(["combo","side"]).size().unstack())
