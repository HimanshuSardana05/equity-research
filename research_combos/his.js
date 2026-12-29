// His blind calls, replayed with different plans: node his.js (calls typed in from the page's saved answers)
const P=require("./page/plan.js"),X=require("./page/examples.json");
const b=x=>({o:x.o,h:x.h,l:x.l,c:x.c,v:x.v.map((v,i)=>i<20?1:v/(x.v.slice(i-20,i).reduce((a,c)=>a+c)/20)),lo:x.lv[0],hi:x.lv[1],n:x.n,last:x.n+19});
const C=[..."LSLSKLSSLLL"].map((d,i)=>[X[i],d=="L"?1:d=="S"?-1:0]).filter(q=>q[1]);
const s0={g1:0,g2:.5,stop:"wide",t1:1,t2:2,be:true,rev:false,chk:{},who:"both",exp:10};
for(const[n,o]of Object.entries({v2:{},"1.5 stop":{stop:"atr"},level:{stop:"level"},"both 1R":{t2:1},"half R":{t1:.5,t2:.5},green:{chk:{green:1}},prev:{chk:{prev:1}}})){const r=C.map(([x,d])=>P.run(b(x),P.make(b(x),d,x.atr,{...s0,...o}),p=>.0015*p));console.log(n.padEnd(10),(r.reduce((a,q)=>a+q.r,0)/r.length).toFixed(2),r.map(q=>q.fills.length+":"+q.r.toFixed(2)+q.why).join(" "))}
