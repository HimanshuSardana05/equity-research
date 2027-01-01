/* Runs every level of the trade logic (config/trade_levels.json) on every past case: node levels_backtest.js config.json out_dir < cases.json
   Trades fill by the same rules as Best setups (app/assets/plan.js). Results are rupees on a fixed amount in each trade. */
const fs=require("fs"),path=require("path"),P=require(path.join(__dirname,"../app/assets/plan.js"));
const level=(cfg,i)=>{let r={};cfg.levels.slice(0,i+1).forEach(l=>{r={...r,...l.rules};(l.steps||[]).forEach(s=>Object.assign(r,s[1]))});return r};
const side=(x,r)=>r.skip_combos.includes(x.combo)||(r.range_max!=null&&x.grown>r.range_max)||x.crore<r.turnover_min_cr?0:r.long_over!=null&&x.rank>r.long_over?1:r.short_under!=null&&x.rank<r.short_under?-1:0;
// one case under one set of rules: null = no setup; fill "" = no order filled (or none could yet)
function trade(x,r,C,amount){
  const d=side(x,r);if(!d)return null;const c=x.b.c,n=4,len=c.length,after=len-n,px=x.close/x.atr*100;
  if(!after)return{d,st:"new",pnl:0,end:0,fills:0};
  const open=r.first_entry==="open",at=open?x.b.o[n]:0,e=[open?at:-d*r.first_entry*100,open?at:-d*r.second_entry*100];
  const b={...x.b,n,last:Math.min(len-1,n+r.hold_days-1),lo:x.lo,hi:x.hi},chk=r.check?{[r.check]:1}:{};
  const p={d,e,sl:P.stopAt(b,d,e,100,r.stop),t1:r.t1,t2:r.t2,be:r.move_stop,rev:false,chk,who:"both",exp:r.order_days};
  const q=P.run(b,p,v=>(C.charges+(open?C.slip:0))*(v+px),{thru:v=>C.through*(v+px),slip:v=>C.slip*(v+px)}),f=q.fills.length,full=after>=r.hold_days;
  if(!f)return{d,st:full||after>=r.order_days||q.why==="early"||q.why==="gap"?"none":"new",pnl:0,end:0,fills:0};
  const live=!full&&(q.exits.some(z=>z.why==="time")||(f<2&&!open&&after<r.order_days&&!q.exits.length)),end=Math.max(...q.exits.map(z=>z.i))-n+1;
  return{d,st:live?"open":q.exits.every(z=>z.why==="target")?"target":q.exits.some(z=>z.why==="stop")?"stop":"closed",pnl:q.pnl/(e[0]+e[1]+2*px)*amount,end,start:Math.min(...q.fills.map(z=>z.i))-n+1,fills:f}}
function main(){
  const cfg=JSON.parse(fs.readFileSync(process.argv[2])),out=process.argv[3],D=JSON.parse(fs.readFileSync(0)),days=D.days,at=new Map(days.map((d,i)=>[d,i])),C=cfg.costs,A=cfg.amount;
  const X=D.rows.map(r=>({sym:r[0],date:r[1],i:at.get(r[1]),combo:r[2],side:r[3],rank:r[4],grown:r[5],crore:r[6],close:r[7],atr:r[8],lo:r[9],hi:r[10],b:{o:r[11],h:r[12],l:r[13],c:r[14],v:r[15].map(v=>v/10)}}));
  const last=cfg.levels.length-1,cut=Math.max(0,days.findIndex(d=>d>="2025"));
  const run=r=>{const o=[];for(const x of X){const t=trade(x,r,C,A);if(t)o.push({x,...t})}return o};
  // all: [filled trades, rupees, won]
  const sum=(T,f=()=>1)=>{const l=T.filter(t=>t.fills&&f(t));return[l.length,Math.round(l.reduce((s,t)=>s+t.pnl,0)),l.filter(t=>t.pnl>0).length]};
  const stats=(T,live)=>({all:sum(T),old:sum(T,t=>t.x.date<"2025"),new:sum(T,t=>t.x.date>="2025"),...(live?{live:sum(T,t=>t.x.date>live)}:{})});
  const when=t=>Math.min(days.length-1,t.x.i+t.end),res={as_of:days.at(-1),from:days[0],stocks:D.stocks,amount:A,costs:C,cases:X.length,months:[...new Set(days.map(d=>d.slice(0,7)))],levels:[],tried:[]};
  const mi=new Map(res.months.map((m,i)=>[m,i]));
  cfg.levels.forEach((l,i)=>{const rules=level(cfg,i),T=run(rules),F=T.filter(t=>t.fills),m=res.months.map(()=>0),years={},use=new Int32Array(days.length+1);
    for(const t of F){const k=days[when(t)];m[mi.get(k.slice(0,7))]+=t.pnl;years[k.slice(0,4)]=(years[k.slice(0,4)]||0)+t.pnl;use[t.x.i+t.start]++;if(when(t)+1<=days.length)use[when(t)+1]--}
    let run0=0,peak=0,c=0,top=0,dd=0;for(const v of use){run0+=v;peak=Math.max(peak,run0)}
    for(const v of m){c+=v;top=Math.max(top,c);dd=Math.max(dd,top-c)}
    const o={n:l.n,date:l.date,name:l.name,...stats(T,l.date),setups:T.length,long:F.filter(t=>t.d>0).length,peak,dip:Math.round(dd),months:m.map(Math.round),years:Object.entries(years).sort().map(([y,v])=>[+y,Math.round(v)]),
      state:["new","open"].map(k=>T.filter(t=>t.st===k).length)};
    if(l.start)o.start=l.start;if(l.steps){let r=level(cfg,i-1);o.steps=[];for(const[name,set,was,now]of l.steps){r={...r,...set};o.steps.push({name,was,now,...stats(run(r))})}}
    res.levels.push(o);
    // every setup, for the dots and the month list: [symbol, session, long or short, state, rupees, sessions held]
    fs.writeFileSync(path.join(out,`level${l.n}.json`),JSON.stringify({days,rows:T.map(t=>[t.x.sym,t.x.i,t.d,t.st,Math.round(t.pnl),t.end])}))});
  const now=level(cfg,last);res.tried=cfg.tried.map(([g,name,set])=>({g,name,...stats(run({...now,...set}))}));
  fs.writeFileSync(path.join(out,"levels.json"),JSON.stringify(res));
  console.log(res.levels.map(l=>`level ${l.n}: ${l.all[0]} trades, Rs ${l.all[1]}`).join("; "))}
module.exports={level,side,trade};
if(require.main===module)main();
