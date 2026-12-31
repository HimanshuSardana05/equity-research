import pandas as pd, numpy as np, sys
ev, base = pd.read_pickle("/tmp/ev/ev.pkl")
ev = ev.dropna(subset=["L","S"]).copy(); ev["m"]=ev.date.dt.to_period("Q")
ev["fade"]=np.where(ev.side>0,ev.S,ev.L); ev["thru"]=np.where(ev.side>0,ev.L,ev.S)
ev["state"]=np.where(ev.past>0.1,"beyond",np.where(ev.past<-0.25,"held","at"))
def st(x):
    r=x[0]; 
    if len(r)<30: return f"n={len(r):5d}   -          "
    g=r.groupby(x[1]).agg(["sum","size"]); m=r.mean(); se=np.sqrt((((g["sum"]-m*g["size"])**2).sum()))/len(r)
    return f"n={len(r):5d} {m:+.3f}±{se:.3f} win{(r>0).mean()*100:3.0f}%"
def row(d,c): 
    a=d[d.date<"2025"]; b=d[d.date>="2025"]; return st((a[c],a.m))+"  |  "+st((b[c],b.m))
base["m"]=base.date.dt.to_period("Q")
print("ordinary L",row(base,"L")); print("ordinary S",row(base,"S"))
ev["mk"]=0
for c in ["break","range","channel","flip","zone_swing"]:
  for s in (1,-1):
    for stt in ("held","at","beyond"):
      d=ev[(ev.combo==c)&(ev.side==s)&(ev.state==stt)]
      if len(d)<30: continue
      print(f"{c:10s} {'ceil' if s>0 else 'floor'} {stt:6s} LONG",row(d,"L")," SHORT",row(d,"S"))
