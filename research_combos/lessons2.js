// Test what the second set of calls and the classification notes suggested, on every past case: node lessons2.js (join_classes.py first)
const {B,P,base,st}=require("./plans.js"),K=require("/tmp/ev/kinds.json");const V2={...base,stop:"wide"},co=x=>p=>.0015*(p+x.px),q=d=>d.slice(0,4)+Math.floor((+d.slice(5,7)-1)/3);
B.forEach((x,i)=>x.k=K[i]);const C=B.filter(x=>x.k),fit=(x,d)=>x.rs>.7?d:x.rs<.3?-d:0;
const row=(n,l)=>{const g=nw=>l.filter(t=>(t.x.date>="2025")==nw).map(t=>[t.r.r,q(t.x.date)]);if(l.length<40)return console.log(n.padEnd(44),l.length,"too few");console.log(n.padEnd(44),String(l.length).padStart(6),"win",(l.filter(t=>t.r.r>0).length/(l.filter(t=>t.r.fills.length).length||1)).toFixed(2),st(g(false)),st(g(true)))};
const run=(x,d,s=V2)=>({x,d,r:P.run(x.b,P.make(x.b,d,100,s),co(x))});
const N=C.filter(x=>x.combo!="break"),W=N.filter(x=>fit(x,1));const wd=x=>x.rs>.7?1:-1;
console.log("1. half of the latest candle: after a strong move into the level, the next close holds the reversal side of its middle");
const later=(x,d)=>{const b={...x.b,n:5};return{x,d,r:P.run(b,P.make(b,d,100,V2),co(x))}};
for(const[n,f]of[["strong move (over 2.5 ranges in 5 days)",x=>x.k.ap>2.5],["any move",x=>1]]){const l=N.filter(f),hold=x=>-x.side*(x.b.c[4]-(x.b.h[3]+x.b.l[3])/2)>0;
 for(const[m,g]of[["all",x=>1],["with strength",x=>fit(x,-x.side)>0]]){const a=l.filter(g);row(n+", "+m+": at once",a.map(x=>run(x,-x.side)));row("   held the half, enter then",a.filter(hold).map(x=>later(x,-x.side)));row("   did not hold, enter then",a.filter(x=>!hold(x)).map(x=>later(x,-x.side)))}}
console.log("2. breakouts: bet against or with");const br=C.filter(x=>x.combo=="break");
for(const[n,f]of[["all",x=>1],["strong or weak stock",x=>fit(x,1)]]){const l=br.filter(f);row("against the break, "+n,l.map(x=>run(x,-x.side)));row("with the break, "+n,l.map(x=>run(x,x.side)))}
console.log("3. targets, with strength, by change in daily range (0 smaller, 1 same, 2 bigger)");
for(const c of[0,1,2])for(const[a,b]of[[.5,1],[1,1],[1,2],[1.5,1.5],[1.5,2],[2,2],[2,3]])for(const be of[true,false])row(`change ${c}, targets ${a}/${b}${be?", stop moves":""}`,W.filter(x=>x.k.chg==c).map(x=>run(x,wd(x),{...V2,t1:a,t2:b,be})));
console.log("4. his usual exit (1.5 then 2) by stop, with strength");for(const s of["level","atr","wide"])row("stop "+s,W.map(x=>run(x,wd(x),{...V2,stop:s,t1:1.5,t2:2})));
console.log("5. bounces at a channel edge");for(const f of[1,0,-1])row("channel bounce, fit "+f,N.filter(x=>x.combo=="channel"&&fit(x,-x.side)==f).map(x=>run(x,-x.side)));
console.log("6. how large the daily range is (0 low, 2 high), with strength");for(const v of[0,1,2])row("daily range "+v,W.filter(x=>x.k.vol==v).map(x=>run(x,wd(x))));
console.log("7. trend of the last 60 days");for(const m of[1,0,-1])row("strength, 60-day trend "+(m>0?"agrees":m<0?"disagrees":"none"),W.filter(x=>x.k.mkt*wd(x)==m).map(x=>run(x,wd(x))));
