// Compare plan rules on every past case: node plans.js
const P=require("./page/plan.js"),fs=require("fs");
const R=JSON.parse(fs.readFileSync("/tmp/ev/cases.json")).filter(r=>r[3]!=null);
const B=R.map(r=>({combo:r[0],side:r[1],date:r[2],rs:r[3],px:r[4],b:{lo:r[5],hi:r[6],o:r[7],h:r[8],l:r[9],c:r[10],v:r[11].map(x=>x/10),n:4,last:23}}));
const base={g1:0,g2:.5,stop:"atr",t1:1,t2:2,be:true,rev:false,chk:{},who:"both",exp:10};
const dirs={with:x=>x.rs>.7?1:x.rs<.3?-1:0,bounce:x=>-x.side,thru:x=>x.side};
function st(x){const n=x.length,m=x.reduce((s,a)=>s+a[0],0)/n,g={};x.forEach(a=>g[a[1]]=(g[a[1]]||0)+a[0]-m);return`${m>=0?"+":""}${m.toFixed(3)}±${(Math.sqrt(Object.values(g).reduce((s,v)=>s+v*v,0))/n).toFixed(3)}`}
function test(s,dir,f=()=>1){const o={old:[],new:[]};let fl=0,two=0,n=0,w=0;for(const x of B){const d=dirs[dir](x);if(!d||!f(x))continue;const r=P.run(x.b,P.make(x.b,d,100,s),p=>.0015*(p+x.px));n++;if(r.fills.length){fl++;w+=r.r>0}if(r.fills.length>1)two++;o[x.date<"2025"?"old":"new"].push([r.r,x.date.slice(0,4)+Math.floor((+x.date.slice(5,7)-1)/3)])}
  return{n,fill:fl/n,two:two/n,win:w/fl,old:st(o.old),new:st(o.new)}}
module.exports={B,P,base,dirs,test,st};
if(require.main===module){const V={
 "base":{}, "one entry at close":{g2:0},"wider gap 1.0":{g2:1},"0.5 & 1":{g1:.5,g2:1},"add on strength +.5":{g2:-.5},"both above .25/.5":{g1:-.25,g2:-.5},
 "stop level":{stop:"level"},"stop wick":{stop:"wick"},"stop wide":{stop:"wide"},
 "t 1/1":{t2:1},"t 1.5/1.5":{t1:1.5,t2:1.5},"t 2/2":{t1:2},"t1 1 trail":{t2:"trail"},"t 1/3":{t2:3},"t .5/.5":{t1:.5,t2:.5},"no BE":{be:false},"rev exit":{rev:true},
 "green":{chk:{green:1}},"prev":{chk:{prev:1}},"vol":{chk:{vol:1}},"level":{chk:{level:1}},"green+prev":{chk:{green:1,prev:1}},
 "green 2nd":{chk:{green:1},who:"second"},"prev 2nd":{chk:{prev:1},who:"second"},"prev, stop entries":{chk:{prev:1},g1:-.25,g2:-.5},"green strength add 2nd":{chk:{green:1},who:"second",g2:-.5}};
 for(const d of Object.keys(dirs)){console.log("\n"+d);for(const k in V){const r=test({...base,...V[k]},d);console.log(k.padEnd(24),String(r.n).padStart(6),"fill",r.fill.toFixed(2),"both",r.two.toFixed(2),"win",r.win.toFixed(2),r.old,r.new)}}}
if(require.main===module&&process.argv[2]=="page"){const s={...base,stop:"wide"},f=x=>x.combo!="break",o={},go=(k,v,g=f)=>{let t={old:[],new:[]},n=0,fl=0,w=0;for(const x of B){const d=dirs.with(x);if(!d||!g(x))continue;const r=P.run(x.b,P.make(x.b,d,100,{...s,...v}),p=>.0015*(p+x.px));n++;if(r.fills.length){fl++;w+=r.r>0}t[x.date<"2025"?"old":"new"].push(r.r)}const m=a=>+(a.reduce((p,c)=>p+c,0)/a.length).toFixed(3);o[k]={n,fill:+(fl/n).toFixed(3),win:+(w/fl).toFixed(3),old:m(t.old),new:m(t.new),all:m([...t.old,...t.new])}};
go("v2",{});go("one",{g2:0});go("add",{g2:-.5});go("s_atr",{stop:"atr"});go("s_level",{stop:"level"});go("s_wick",{stop:"wick"});go("t11",{t2:1});go("t22",{t1:2});go("t55",{t1:.5,t2:.5});go("trail",{t2:"trail"});go("green",{chk:{green:1}});go("prev",{chk:{prev:1}});go("vol",{chk:{vol:1}});go("level",{chk:{level:1}});go("green2",{chk:{green:1},who:"second"});
fs.writeFileSync("page/plans.json",JSON.stringify(o));console.log(o)}
