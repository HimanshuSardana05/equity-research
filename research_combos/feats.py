exec(open("analyse.py").read().split('ev["mk"]=0')[0])
print()
for s in (1,-1):
  e=ev[ev.side==s]
  print("SIDE",s)
  for f,cuts in {"mom":[-9,-.1,.1,.4,99],"tr200":[-9,-.05,.05,.2,99],"tr20":[-9,-.05,.03,.08,99],"vol":[0,.7,1.2,2,999],"clv":[-1,.3,.6,.8,1.01],"n_marks":[0,2,3,9],"touches":[-1,1,2,3,99],"room_back":[-9,1,2,4,99],"atrp":[0,.02,.03,.04,1]}.items():
    for a,b in zip(cuts,cuts[1:]):
      d=e[(e[f]>a)&(e[f]<=b)]
      print(f"{f:9s} {a:5}..{b:5} LONG",row(d,"L")," SHORT",row(d,"S"))
