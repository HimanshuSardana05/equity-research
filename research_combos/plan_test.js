// Hand-worked cases for plan.js: node plan_test.js
const P=require("./page/plan.js"),A=require("assert");
// two candles of history (high 101, low 99, close 100), then the ones given as [o,h,l,c]
const run=(cs,p,x={})=>{const a=[[100,101,99,100],[100,101,99,100],[100,101,99,100],...cs],g=i=>a.map(r=>r[i]);return P.run({o:g(0),h:g(1),l:g(2),c:g(3),v:a.map(()=>1),lo:98,hi:99,n:3,last:a.length-1,...x},{d:1,e:[100,98],sl:95,t1:1,t2:2,be:true,rev:false,chk:{},who:"both",exp:10,...p})};
let r; // average entry 99, risk 4, first target 103, second 107
r=run([[100,100.5,97.5,98],[98,103.5,98,103],[103,107.5,102,107]]);A.equal(r.fills.length,2);A.equal(r.r,(3+9)/8);
r=run([[100,100.5,97.5,98],[98,103.5,98,103],[103,104,98.5,99]]);A.equal(r.r,(3+1)/8);A.equal(r.why,"entry");  // second (98) out at the average entry, 99
r=run([[100,100.5,97.5,98],[98,99,94,95]]);A.equal(r.r,-1);A.equal(r.why,"stop");                               // both stopped = -1R
r=run([[100,103.5,99,103]]);A.equal(r.fills.length,1);A.equal(r.exits.length,1);A.equal(r.r,3/8);               // second never filled
r=run([[100,104,94,100]]);A.equal(r.r,-1);                                                                      // stop and target in one candle: stop
r=run([[94,96,93,95]]);A.equal(r.why,"gap");A.equal(r.fills.length,0);
r=run([[99.5,100.5,97.5,98],[93,94,92,93]]);A.equal(r.pnl,(93-99.5)+(93-98));                                   // gap through the stop
r=run([[100.2,100.6,99.9,100.1],[100,102.9,99.9,102.8],[102,102.5,99.5,101]],{chk:{green:true}});A.equal(r.when,4);A.equal(r.fills[0].i,5); // waits for the green close
r=run([[100.5,100.9,99.2,100]],{chk:{prev:true}});A.equal(r.fills.length,0);                                    // no breach
r=run([[100.5,102,99.2,101.5]],{e:[101.5,101],sl:99,chk:{prev:true}});A.equal(r.fills.length,2);A.equal(r.fills[0].p,101.5);A.equal(r.fills[1].p,101); // fills on the way through
r=run([[100,100.5,99,100],[100,103.2,99.5,103]],{e:[98,97],sl:95});A.equal(r.fills.length,0);                   // never came down
r=run([[100,100.5,97.5,98]],{who:"second",chk:{green:true}});A.equal(r.fills.length,1);
const S={d:-1,e:[100,102],sl:105,t1:1,t2:2,be:true,rev:false,chk:{},who:"both",exp:10};
r=run([[100,102.5,99.5,102],[102,102,96.5,97],[97,98,92.5,93]],S);A.equal(r.r,(3+9)/8);A.ok(Math.abs(run([[100,102.5,99.5,102],[102,106,101,105]],S,{}).r+1)<1e-9);
r=run([[100,100.5,97.5,98],[98,103.5,98,103],[103,106,102,105],[105,106.5,101,102]],{t2:"trail"});A.equal(r.exits.length,2);
r=run([[100,103.2,99,103],[102,102,97.5,98],[98,99,97.8,98.5]],{e:[98,97],sl:95});A.equal(r.fills.length,1);A.equal(r.fills[0].p,98);A.equal(r.fills[0].i,4); // reaching the first target early keeps the orders open
console.log("plan tests pass");
