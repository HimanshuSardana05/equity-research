// Review saved calls (a db_list file, one JSON object per line): node review.js calls.txt
const P=require("./page/plan.js"),fs=require("fs"),X=require("./page/examples.json");
const C=Object.fromEntries(fs.readFileSync(process.argv[2],"utf8").split("\n").filter(l=>l.startsWith("{")).map(JSON.parse).filter(o=>o.id&&o.data?.call).map(o=>[o.id,o.data]));
const b=x=>({o:x.o,h:x.h,l:x.l,c:x.c,v:x.v.map((v,i)=>i<20?1:v/(x.v.slice(i-20,i).reduce((a,c)=>a+c)/20)),lo:x.lv[0],hi:x.lv[1],n:x.n,last:x.n+19});
const cost=p=>.0015*p,R=[];
for(const x of X){const c=C[x.id];if(!c||c.call=="K")continue;const d=c.call=="L"?1:-1,B=b(x);let q,cap,p=c.plan;
 if(p){q=P.run(B,p,cost);cap=p.e[0]+p.e[1]}else{const s=x[c.call],e=x.o[x.n],k=1.5*x.atr;q={r:s[0],pnl:s[0]*k*2,fills:[{i:x.n,p:e},{i:x.n,p:e}],exits:[{i:s[1]}],why:s[2]};cap=2*e}
 const far=q.fills.length?Math.max(...q.exits.map(e=>e.i)):0,from=q.fills[0]?.i,avg=q.fills.reduce((a,f)=>a+f.p,0)/q.fills.length;
 let mfe=0,mae=0;if(from)for(let i=from;i<=B.last;i++){mfe=Math.max(mfe,d*((d>0?x.h[i]:x.l[i])-avg)/x.atr);mae=Math.max(mae,-d*((d>0?x.l[i]:x.h[i])-avg)/x.atr)}
 let after=null;if(q.fills.length&&/stop/.test(q.why)){after=0;for(let i=far;i<=B.last;i++)after=Math.max(after,d*((d>0?x.h[i]:x.l[i])-avg)/x.atr)}
 const st=x.rs>.7?(d>0?"with":"against"):x.rs<.3?(d<0?"with":"against"):"mid";
 R.push({id:x.id,x,d,p,q,pct:q.pnl/cap*100,n:q.fills.length,why:q.why,r:q.r,combo:x.combo,st,bounce:d==-x.side,stopAtr:p?P.risk(p)/x.atr:1.5,mfe,mae,after,gap:p?d*(p.e[1]-p.e[0])/-x.atr:0,days:far?far-x.n+1:0,def:P.run(B,P.make(B,d,x.atr,{g1:0,g2:.5,stop:"wide",t1:1,t2:2,be:true,rev:false,chk:{},who:"both",exp:10}),cost)})}
module.exports={R,X,C,b,P,cost};
if(require.main===module){for(const t of R)console.log(t.id,t.combo.slice(0,6).padEnd(6),t.x.sym.padEnd(11),t.d>0?"L":"S",t.bounce?"bnc":"thr",t.st.padEnd(7),"fill",t.n,t.why.padEnd(9),"R",t.r.toFixed(2).padStart(5),"%",t.pct.toFixed(1).padStart(5),"stop",t.stopAtr.toFixed(1),"mfe",t.mfe.toFixed(1),"mae",t.mae.toFixed(1),t.after!=null?"after "+t.after.toFixed(1):"",t.p?Object.entries(t.p.chk).filter(k=>k[1]).map(k=>k[0]).join("+"):"noplan","t",t.p?.t1,t.p?.t2,"def",t.def.r.toFixed(2));
const g=(n,f)=>{const k={};R.forEach(t=>{const v=f(t);if(v!=null)(k[v]??=[]).push(t)});console.log("\n"+n);for(const[v,l]of Object.entries(k)){const m=a=>a.reduce((s,q)=>s+q,0)/l.length;console.log(" ",v.padEnd(26),"n",l.length,"traded",l.filter(t=>t.n).length,"R",m(l.map(t=>t.r)).toFixed(2),"%",m(l.map(t=>t.pct)).toFixed(2),"won",l.filter(t=>t.r>0).length,"def",m(l.map(t=>t.def.r)).toFixed(2))}};
g("all",()=>"all");g("plan",t=>t.p?"plan":"first ones");g("dir",t=>t.d>0?"L":"S");g("combo",t=>t.combo);g("bounce",t=>t.bounce?"bounce":"through");g("strength",t=>t.st);g("fills",t=>t.p?"f"+t.n:null);g("why",t=>t.why);g("mode",t=>t.p?t.p.mode:null);g("stop size",t=>t.p?(t.stopAtr<1?"<1":t.stopAtr<2?"1-2":">2"):null);g("checks",t=>t.p?Object.entries(t.p.chk).filter(k=>k[1]).length+" checks":null);g("combo+bounce",t=>t.combo+(t.bounce?" bnc":" thr"));g("month",t=>t.x.d[119].slice(0,7))}
