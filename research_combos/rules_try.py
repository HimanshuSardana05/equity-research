exec(open("analyse.py").read().split('ev["mk"]=0')[0])
mk,rs,rs20=pd.read_pickle("/tmp/ev/mkt.pkl")
for d in (ev,base):
    for k in mk: d[k]=mk[k].reindex(d.date).values
    a,b=rs.stack(),rs20.stack(); ix=pd.MultiIndex.from_arrays([d.date,d.sym])
    d["rs"]=a.reindex(ix).values; d["rs20"]=b.reindex(ix).values
pd.to_pickle((ev,base),"/tmp/ev/ev2.pkl")
def show(n,D):
    print(f"{n:42s} L",row(D,"L")," S",row(D,"S"))
print()
for nm,D in (("ALL COMBOS",ev),("ORDINARY DAYS",base)):
  print(nm)
  show("market up",D[D.mk50>0]); show("market down",D[D.mk50<=0])
  show("breadth>60",D[D.breadth>.6]); show("breadth<30",D[D.breadth<.3])
  show("rs top30",D[D.rs>.7]); show("rs bottom30",D[D.rs<.3])
  show("mkt up + rs top30",D[(D.mk50>0)&(D.rs>.7)]); show("mkt down + rs bottom30",D[(D.mk50<=0)&(D.rs<.3)])
  show("rs20 top30",D[D.rs20>.7]); show("rs20 bottom30",D[D.rs20<.3])
for c in ["break","range","channel","flip","zone_swing"]:
  for s in (1,-1):
    d=ev[(ev.combo==c)&(ev.side==s)]
    show(f"{c} {'ceil' if s>0 else 'floor'} mktup rs>.5",d[(d.mk50>0)&(d.rs>.5)])
    show(f"{c} {'ceil' if s>0 else 'floor'} mktdn rs<.5",d[(d.mk50<=0)&(d.rs<.5)])
