/* Runs one staggered trade plan on daily candles. Used by the page and by plans.js (the full-history test).
   b: {o,h,l,c,v} arrays (v = volume against its 20-day average), n = first candle after the signal, last = last candle, lo/hi = the level.
   p: {d:1|-1, e:[first,second], sl, t1, t2 (multiples of the risk, t2 may be "trail"), be, rev, chk:{green,prev,vol,level,half}, who:"both"|"second", exp}
   cost(price) = cost of one quantity. Where a daily candle can't show which price came first, the worse order is used. */
const Plan={
  strong(b,i,d){const r=b.h[i]-b.l[i];if(!(r>0))return false;const pos=(b.c[i]-b.l[i])/r;return d*(b.c[i]-b.o[i])>=.5*r&&(d>0?pos>=.7:pos<=.3)},
  prev(b,i,d){return d>0?b.h[i]>b.h[i-1]:b.l[i]<b.l[i-1]},
  /* a later day closes on the trade's side of the middle of the signal candle */
  half(b,i,d){return i>=b.n&&d*(b.c[i]-(b.h[b.n-1]+b.l[b.n-1])/2)>0},
  ok(b,i,p){const k=p.chk,d=p.d;return(!k.green||Plan.strong(b,i,d))&&(!k.prev||Plan.prev(b,i,d))&&(!k.vol||b.v[i]>=1.2)&&(!k.level||(d>0?b.c[i]>b.hi:b.c[i]<b.lo))&&(!k.half||Plan.half(b,i,d))},
  risk:p=>Math.abs((p.e[0]+p.e[1])/2-p.sl),
  target:(p,m)=>(p.e[0]+p.e[1])/2+p.d*m*Plan.risk(p),
  /* m: live-market conditions. thru(price) = how far past a limit or a target price has to trade before it fills, slip(price) = what a market order or a stop gives away */
  run(b,p,cost=()=>0,m={thru:()=>0,slip:()=>0}){
    const{d,e}=p,D=Plan.risk(p),any=p.chk.green||p.chk.prev||p.chk.vol||p.chk.level||p.chk.half,only=p.chk.prev&&!p.chk.green&&!p.chk.vol&&!p.chk.level&&!p.chk.half;
    const T1=Plan.target(p,p.t1),T2=p.t2=="trail"?null:Plan.target(p,p.t2),past=(x,y)=>d*(x-y)>=0,best=i=>d>0?b.h[i]:b.l[i],worst=i=>d>0?b.l[i]:b.h[i];
    const pend=[0,1].map(k=>({k,wait:any&&(p.who=="both"||k==1),type:null})),pos=[],fills=[],exits=[];
    let stop=p.sl,conf=any&&Plan.ok(b,b.n-1,p),when=conf?b.n-1:null,first=false,flag=false,pnl=0,why="";
    const out=(q,i,x,w)=>{if(w!="target")x-=d*m.slip(x);pnl+=d*(x-q.p)-cost(q.p);exits.push({i,p:x,why:w,k:q.k});pos.splice(pos.indexOf(q),1)},all=(i,x,w)=>{[...pos].forEach(q=>out(q,i,x,w));pend.length=0;why=why||w};
    for(let i=b.n;i<=b.last&&(pos.length||pend.length);i++){
      if(flag){all(i,b.o[i],"reversal");break}
      if(past(stop,b.o[i])){if(pos.length)all(i,b.o[i],first&&p.be?"entry":"stop");else why="gap";break}
      if(i-b.n>=p.exp)pend.length=0;
      for(const q of [...pend]){
        let from=null;
        if(q.wait&&!conf){if(!only)continue;const ph=d>0?b.h[i-1]:b.l[i-1];
          if(d*(b.o[i]-ph)>0){}else if(d*(best(i)-ph)>0&&past(e[q.k],ph))from=ph;else continue}
        if(!q.type)q.type=past(b.c[i-1],e[q.k])?"limit":"stop";
        const x=e[q.k];let at=null,op=false;
        if(q.type=="limit"){if(from!=null)continue;if(past(x,b.o[i])){at=b.o[i];op=true}else if(d*(x-worst(i))>=m.thru(x))at=x}
        else if(past(b.o[i],x)&&from==null){at=b.o[i]+d*m.slip(x);op=true}else if(past(best(i),x))at=x+d*m.slip(x);
        if(at!=null){pos.push({k:q.k,p:at,i,op});fills.push({k:q.k,i,p:at});pend.splice(pend.indexOf(q),1)}}
      if(past(stop,worst(i))){if(pos.length)all(i,stop,first&&stop!=p.sl?(p.t2=="trail"?"trail":"entry"):"stop");else why="early";break}
      const can=pos.filter(q=>q.i<i||q.op);
      if(!first&&can.length&&d*(best(i)-T1)>=m.thru(T1)){first=true;pend.length=0;out(can.shift(),i,d*(b.o[i]-T1)>0?b.o[i]:T1,"target");
        if(p.be&&pos.length){const a=fills.reduce((s,f)=>s+f.p,0)/fills.length;if(d*(a-stop)>0)stop=a}}
      if(first&&T2!=null)for(const q of [...can])if(d*(best(i)-T2)>=m.thru(T2))out(q,i,d*(b.o[i]-T2)>0?b.o[i]:T2,"target");
      if(!pos.length&&!pend.length)break;
      if(any&&!conf&&Plan.ok(b,i,p)){conf=true;when=i}
      if(first&&p.t2=="trail"){const s=[i,i-1,i-2].map(worst),m=d>0?Math.min(...s):Math.max(...s);if(d*(m-stop)>0)stop=m}
      if(p.rev&&pos.length&&Plan.strong(b,i,-d))flag=true}
    if(pos.length)all(b.last,b.c[b.last],"time");
    return{r:fills.length?pnl/(2*D):0,pnl,fills,exits,why:fills.length?why||"target":why||"unfilled",conf,when,any}},
  /* prices for a direction from rules, in the chart's own units; atr = 14-day average range */
  stopAt(b,d,e,atr,mode){const far=d>0?Math.min(...e):Math.max(...e),t=b.n-1,mid=(e[0]+e[1])/2;
    let s=mode=="level"?(d>0?b.lo:b.hi)-d*.25*atr:mode=="wick"?(d>0?Math.min(b.l[t],b.l[t-1],b.l[t-2]):Math.max(b.h[t],b.h[t-1],b.h[t-2]))-d*.25*atr:mid-d*(mode=="wide"?2.5:1.5)*atr;
    return d*(far-s)<.5*atr?far-d*.5*atr:s},
  make(b,d,atr,s){const c=b.c[b.n-1],e=[c-d*s.g1*atr,c-d*s.g2*atr];return{d,e,sl:Plan.stopAt(b,d,e,atr,s.stop),t1:s.t1,t2:s.t2,be:s.be,rev:s.rev,chk:s.chk,who:s.who,exp:s.exp}}};
if(typeof module!="undefined")module.exports=Plan;
