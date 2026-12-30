// What past cases that met the version 3 rules did, and the list for the page: node best_odds.js (after best.py)
const {C,v3,R3,go}=require("./real.js"),fs=require("fs"),L=JSON.parse(fs.readFileSync("/tmp/ev/best_raw.json")),l=C.filter(v3),r3=v=>+v.toFixed(3);
const Q=(a,q)=>{a=[...a].sort((x,y)=>x-y);const k=(a.length-1)*q,i=Math.floor(k);return a[i]+(k-i)*((a[i+1]??a[i])-a[i])};
const r=l.map(x=>go(x,1,R3).r),f=r.filter(q=>q.fills.length),n=r.length,cnt=h=>r3(r.filter(h).length/n);
const like={n,in:cnt(q=>q.fills.length),win:cnt(q=>q.r>0),t:cnt(q=>q.exits.some(e=>e.why=="target")),sl:cnt(q=>q.fills.length&&q.why=="stop"),r:r3(r.reduce((s,q)=>s+q.r,0)/n),q:[.1,.25,.5,.75,.9].map(q=>Array.from({length:20},(_,k)=>r3(Q(l.map(c=>c.b.c[4+k]/100),q))))};
fs.writeFileSync("page/best.json","[\n"+[{days:L.days,like},...L.R].map(x=>JSON.stringify(x)).join(",\n")+"\n]\n");console.log({...like,q:0},L.R.length);
