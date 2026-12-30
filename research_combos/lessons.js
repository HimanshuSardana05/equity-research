// Test what the first 50 calls suggested, on every past case: node lessons.js
const {B,P,base,st}=require("./plans.js");const V2={...base,stop:"wide"},co=x=>p=>.0015*(p+x.px),q=d=>d.slice(0,4)+Math.floor((+d.slice(5,7)-1)/3);
const str=(x,d)=>x.rs>.7?(d>0?"with":"against"):x.rs<.3?(d<0?"with":"against"):"mid";
const T=[];for(const x of B)for(const d of[1,-1]){const p=P.make(x.b,d,100,V2),r=P.run(x.b,p,co(x));T.push({x,d,p,r,s:str(x,d),bn:d==-x.side,k:q(x.date),nw:x.date>="2025"})}
const row=(n,l,f=t=>t.r.r)=>console.log(n.padEnd(38),String(l.length).padStart(6),"win",(l.filter(t=>f(t)>0).length/l.length).toFixed(2),st(l.filter(t=>!t.nw).map(t=>[f(t),t.k])),st(l.filter(t=>t.nw).map(t=>[f(t),t.k])));
console.log("by fills, with strength");const W=T.filter(t=>t.s=="with"&&t.x.combo!="break");for(const n of[0,1,2])row("filled "+n,W.filter(t=>t.r.fills.length==n));
console.log("strength x way");for(const s of["with","mid","against"])for(const b of[true,false])row(s+(b?" bounce":" through"),T.filter(t=>t.s==s&&t.bn==b&&t.x.combo!="break"));
console.log("combo, bounce");for(const c of["zone_swing","range","channel","flip","break"])for(const b of[true,false])for(const s of["with","all"])row(c+(b?" bounce ":" through ")+s,T.filter(t=>t.x.combo==c&&t.bn==b&&(s=="all"||t.s==s)));
// entry at the next open instead of the last close
console.log("entry at next open");const alt=(t,f)=>{const p=f(t);return P.run(t.x.b,p,co(t.x)).r};
row("last close + 0.5",W);row("next open + 0.5",W,t=>alt(t,t=>{const o=t.x.b.o[4],e=[o,o-t.d*50];return{...t.p,e,sl:P.stopAt(t.x.b,t.d,e,100,"wide")}}));
console.log("stop size");for(const m of[.75,1,1.5,2,2.5,3,4])row("stop "+m,W,t=>alt(t,t=>({...t.p,sl:(t.p.e[0]+t.p.e[1])/2-t.d*m*100})));
// go in again after a stop, when a strong candle forms back on the right side of the level
console.log("re-entry (bounce trades, any strength)");
for(const[n,l]of[["all bounces",T.filter(t=>t.bn&&t.x.combo!="break")],["bounce with strength",W.filter(t=>t.bn)]]){const re=[];for(const stop of["atr","wide"]){const out=[];for(const t of l){const b=t.x.b,p=P.make(b,t.d,100,{...V2,stop}),r=P.run(b,p,co(t.x));let a=0,did=0;if(/stop|early|gap/.test(r.why)){const i0=r.exits.length?r.exits.at(-1).i:4;for(let i=i0;i<=18;i++)if(P.strong(b,i,t.d)&&(t.d>0?b.c[i]>b.lo:b.c[i]<b.hi)){const b2={...b,n:i+1};a=P.run(b2,P.make(b2,t.d,100,{...V2,stop}),co(t.x)).r;did=1;break}}out.push({...t,a,did,o:r.r})}
 row(n+" "+stop+" first",out,t=>t.o);row(n+" "+stop+" 2nd only",out.filter(t=>t.did),t=>t.a);}}
