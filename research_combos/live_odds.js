// What similar past cases did next, for each live setup, and the lessons figures: node live_odds.js
const {B,P,base}=require("./plans.js"),{live}=require("./real.js"),fs=require("fs"),L=JSON.parse(fs.readFileSync("/tmp/ev/live_raw.json"));
const band=r=>r>.7?1:r<.3?-1:0,V2={...base,stop:"wide",t1:2,t2:2},avg=a=>a.reduce((s,v)=>s+v,0)/a.length,r3=v=>+v.toFixed(3);
const Q=(a,q)=>{a=[...a].sort((x,y)=>x-y);const k=(a.length-1)*q,i=Math.floor(k);return a[i]+(k-i)*((a[i+1]??a[i])-a[i])};
const odds=(l,d)=>{const r=l.map(x=>P.run(x.b,P.make(x.b,d,100,V2),live(x).cost,live(x).m));return{in:r3(r.filter(q=>q.fills.length).length/r.length),two:r3(r.filter(q=>q.fills.length==2).length/r.length),t1:r3(r.filter(q=>q.exits.some(e=>e.why=="target")).length/r.length),sl:r3(r.filter(q=>q.why=="stop").length/r.length),r:r3(avg(r.map(q=>q.r)))}};
const out=L.R.map(x=>{const l=B.filter(b=>b.combo==x.combo&&b.side==x.side&&band(b.rs)==band(x.rs));
  return{...x,like:{n:l.length,q:[.1,.25,.5,.75,.9].map(q=>Array.from({length:20},(_,k)=>r3(Q(l.map(c=>c.b.c[4+k]/100),q)))),L:odds(l,1),S:odds(l,-1)}}});
fs.writeFileSync("page/live.json","[\n"+out.map(x=>JSON.stringify(x)).join(",\n")+"\n]\n");
for(const x of out)console.log(x.sym,x.combo,x.side,x.rs,"n",x.like.n,JSON.stringify(x.like.L),JSON.stringify(x.like.S),x.due,x.lot,x.c.length);
