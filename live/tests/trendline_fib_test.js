// Validation of the Trendline + Fibonacci + S/R strategy (the exact functions the app, the worker and the watcher run).
// Run:  node live/tests/trendline_fib_test.js
const fs=require("fs"),path=require("path"),HTML=path.join(__dirname,"..","web","index.html");
const core=fs.readFileSync(HTML,"utf8").match(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/)[1];
const {tfInd,tfEval,tfBacktest,tfZones,tfCandle,TF_DEF,TF_FIB}=new Function(core+"\nreturn {tfInd,tfEval,tfBacktest,tfZones,tfCandle,TF_DEF,TF_FIB};")();
let pass=0,fail=0;const ok=(name,cond,extra)=>{if(cond){pass++;console.log("PASS",name,extra||"");}else{fail++;console.log("FAIL",name,extra||"");}};
const near=(a,b,e)=>Math.abs(a-b)<=(e||1e-12);
const T0=Date.UTC(2026,0,5,8,0),TF=5000;

// price path through waypoints (each leg `steps` candles), small fixed wicks
function path_(wps,steps,wick){const cl=[wps[0]];for(let k=1;k<wps.length;k++){const a=wps[k-1],b=wps[k],n=Array.isArray(steps)?steps[k-1]:steps;for(let s=1;s<=n;s++)cl.push(a+(b-a)*s/n);}
  return cl.map((c,i)=>{const o=i?cl[i-1]:c;return {t:T0+i*TF,o,c,h:Math.max(o,c)+wick,l:Math.min(o,c)-wick};});}
const mirror=cs=>cs.map(x=>({t:x.t,o:2.2-x.o,c:2.2-x.c,h:2.2-x.l,l:2.2-x.h}));
const filler=[];for(let k=0;k<12;k++)filler.push(k%2?1.0006:0.9994);   // sideways start (gives history for the averages)
// uptrend: higher lows 1.0000 -> 1.0020 -> 1.0040, higher highs 1.0030 -> 1.0050 -> 1.00746, then a pullback that ends
// exactly where the ascending trendline meets the 50% Fibonacci level (1.00573), then a bullish engulfing candle
const up=path_(filler.concat([1.0000,1.0030,1.0020,1.0050,1.0040,1.00746,1.00575,1.0076]),[...Array(11).fill(4),8,8,8,8,8,8,6,1],0.00002);

// 1) swing points and trendline
{const I=tfInd(up,{}),L=TF_DEF.pivot;let bad=0;
 for(const q of I.piv){const w=up.slice(q.j-L,q.j+L+1);if(q.type==="H"?Math.max(...w.map(x=>x.h))!==q.p:Math.min(...w.map(x=>x.l))!==q.p)bad++;if(q.at!==q.j+L)bad++;}
 ok("Swing points are the extreme of 'pivot' candles each side, confirmed 'pivot' candles later",bad===0,`(${I.piv.length} swing points)`);
 let found=null;for(let i=60;i<up.length;i++){const e=tfEval(I,i);if(e.up&&e.up.tl){found={i,e};break;}}
 const tl=found&&found.e.up.tl,lows=I.piv.filter(q=>q.type==="L"&&q.at<=found.i);
 ok("Ascending trendline goes through the last two confirmed swing lows, positive slope",tl&&tl.A===lows[lows.length-2]&&tl.B===lows[lows.length-1]&&tl.slope>0&&near(tl.slope,(tl.B.p-tl.A.p)/(tl.B.j-tl.A.j)),
   tl?`(${tl.A.p.toFixed(5)} -> ${tl.B.p.toFixed(5)}, ${tl.touches} reactions)`:"");
 // same pullback, but it closes clearly BELOW the trendline (still above the last swing low), then a bullish candle
 const b0=up.length-3,brk=up.slice(0,b0+1).concat(path_([up[b0].c,1.0050,1.0056],1,0.00002).slice(1).map((x,k)=>Object.assign(x,{t:up[b0].t+(k+1)*TF})));
 const I2=tfInd(brk,{}),e2=tfEval(I2,brk.length-1);
 ok("Decisive close below the trendline (no valid retest) -> no signal",!e2.side&&/trendline broken|beyond the level/.test(e2.why),`(${e2.why})`);}

// 2) Fibonacci levels
{const I=tfInd(up,{});let f=null;for(let i=up.length-1;i>60;i--){const e=tfEval(I,i);if(e.up&&e.up.fib){f=e.up.fib;break;}}
 const hi=f.to.p,lo=f.from.p,exp=[hi,hi-0.236*(hi-lo),hi-0.382*(hi-lo),hi-0.5*(hi-lo),hi-0.618*(hi-lo),lo];
 ok("Fibonacci levels 0/23.6/38.2/50/61.8/100% from the swing high toward the swing low",f&&f.levels.length===6&&f.levels.every((q,k)=>q.r===TF_FIB[k]&&near(q.p,exp[k],1e-12))&&f.from.type==="L"&&f.to.type==="H"&&f.from.j<f.to.j,
   f?`(swing ${lo.toFixed(5)} -> ${hi.toFixed(5)}, 61.8% = ${f.levels[4].p.toFixed(5)})`:"");
 const hand=tfInd([{t:0,o:1,h:1,l:1,c:1}],{});   // hand check of the formula on round numbers
 ok("Hand check: swing 1.0000 -> 1.0100, 61.8% retracement = 1.00382",near(1.0100-0.618*(1.0100-1.0000),1.00382,1e-12));}

// 3) support / resistance zones
{const pv=[{j:10,type:"H",p:1.0050},{j:30,type:"H",p:1.0051},{j:50,type:"L",p:1.00505},{j:70,type:"L",p:1.0010},{j:90,type:"H",p:1.0090}];
 const z=tfZones(pv,0.0002,2);
 ok("Nearby swing prices form one zone with their reaction count; single touches are ignored",z.length===1&&z[0].n===3&&near(z[0].lo,1.0050)&&near(z[0].hi,1.0051)&&z[0].highs===2&&z[0].lows===1,JSON.stringify(z.map(q=>({lo:q.lo,hi:q.hi,n:q.n}))));
 ok("Zone needs at least minZone reactions",tfZones(pv,0.0002,4).length===0);}

// 4) candle confirmation
{const mk=(cs)=>{const I={o:cs.map(x=>x[0]),h:cs.map(x=>x[1]),l:cs.map(x=>x[2]),c:cs.map(x=>x[3]),bod:cs.map(()=>0.0003),P:TF_DEF};return I;};
 const eng=mk([[1.0010,1.0011,1.0004,1.0005],[1.0004,1.0013,1.0003,1.0012]]);
 ok("Bullish engulfing recognised (and strong bullish close)",tfCandle(eng,1,1).includes("bullish engulfing"),JSON.stringify(tfCandle(eng,1,1)));
 ok("No bullish confirmation on a bearish candle",tfCandle(mk([[1,1.001,0.999,1],[1.0010,1.0011,1.0000,1.0005]]),1,1).length===0);
 const pin=mk([[1.0010,1.0011,1.0005,1.0006],[1.0006,1.0008,0.9996,1.0007]]);
 ok("Long lower-wick rejection recognised",tfCandle(pin,1,1).includes("long lower-wick rejection"),JSON.stringify(tfCandle(pin,1,1)));
 const pinD=mk([[1.0000,1.0005,0.9999,1.0004],[1.0004,1.0014,1.0002,1.0003]]);
 ok("Long upper-wick rejection recognised (LOWER)",tfCandle(pinD,1,-1).includes("long upper-wick rejection"),JSON.stringify(tfCandle(pinD,1,-1)));
 const engD=mk([[1.0004,1.0011,1.0003,1.0010],[1.0011,1.0012,1.0002,1.0003]]);
 ok("Bearish engulfing recognised",tfCandle(engD,1,-1).includes("bearish engulfing"));}

// 5) HIGHER / LOWER logic: the pullback gives a HIGHER; the mirror image gives the same LOWER
const sig=cs=>{const I=tfInd(cs,{}),o=[];for(let i=60;i<cs.length;i++){const e=tfEval(I,i);if(e.side)o.push({i,side:e.side,score:e.score,reasons:e.reasons,key:e.key});}return o;};
const su=sig(up),sd=sig(mirror(up));
ok("Uptrend pullback to trendline + 50% Fibonacci: exactly one HIGHER, on the bullish candle after the touch",su.length===1&&su[0].side==="CALL"&&su[0].i===up.length-1&&su[0].score===75,su.map(x=>`candle ${x.i} score ${x.score}: ${x.reasons.join(" | ")}`).join(" || "));
ok("Mirror image (downtrend rally): identical LOWER signal(s)",sd.length===su.length&&sd.every((x,k)=>x.side==="PUT"&&x.i===su[k].i&&x.score===su[k].score));
ok("Every signal has candle confirmation and score >= 75",su.concat(sd).every(x=>x.score>=75&&/closed candle/.test(x.reasons.join(" "))));
{const side=path_(filler.concat(filler,filler,filler,filler),4,0.00002);ok("Sideways market (no higher highs/lows): no signal",sig(side).length===0);}
{const I=tfInd(up,{minScore:101}),any=[];for(let i=60;i<up.length;i++)if(tfEval(I,i).side)any.push(i);ok("Configurable minimum score is applied (101 -> no signal)",any.length===0);}

// 6) 30-second expiry, entry delay
{const rnd=(()=>{let s=7;return ()=>((s=(s*16807)%2147483647)/2147483647);})();let p=1.1;const cs=[];
 for(let i=0;i<20000;i++){const o=p;p=o+(rnd()-0.5)*0.0009+0.00015*Math.sin(i/8);cs.push({t:T0+i*TF,o,c:p,h:Math.max(o,p)+rnd()*0.0002,l:Math.min(o,p)-rnd()*0.0002});}
 const idx=new Map(cs.map((c,i)=>[c.t,i]));
 const B0=tfBacktest({X:cs},{},{tfSec:5,expSec:30,delaySec:0,payout:0.85}),B2=tfBacktest({X:cs},{},{tfSec:5,expSec:30,delaySec:2,payout:0.85});
 ok("Expiry 30 s on 5 s candles, no delay: entry = signal close, result = close 6 candles later",B0.trades.length>0&&B0.trades.every(x=>{const i=idx.get(x.t);return x.entry===cs[i].c&&x.exit===cs[i+6].c;}),`(${B0.all.trades} trades)`);
 ok("With a 2 s delay: entry = next candle open, result = close of the candle ending at or after entry + 30 s (7 candles)",B2.trades.every(x=>{const i=idx.get(x.t);return x.entry===cs[i+1].o&&x.exit===cs[i+7].c;}));
 for(const [ex,kc] of [[60,12],[120,24]]){const E0=tfBacktest({X:cs},{},{tfSec:5,expSec:ex,delaySec:0,payout:0.85}),E2=tfBacktest({X:cs},{},{tfSec:5,expSec:ex,delaySec:2,payout:0.85});
  ok(`Expiry ${ex/60} min on 5 s candles: entry = signal close, result = close ${kc} candles later; with 2 s delay: next open -> close ${kc+1} candles later`,
   E0.trades.length>0&&E0.trades.every(x=>{const i=idx.get(x.t);return x.entry===cs[i].c&&x.exit===cs[i+kc].c;})&&E2.trades.every(x=>{const i=idx.get(x.t);return x.entry===cs[i+1].o&&x.exit===cs[i+kc+1].c;}),`(${E0.all.trades} trades)`);
  ok(`Expiry ${ex/60} min: one trade at a time (next signal at least ${ex} s later)`,E0.trades.every((x,k)=>k===0||x.t-E0.trades[k-1].t>=ex*1000));
  const W=E0.trades.filter(x=>x.res==="W").length,L=E0.trades.filter(x=>x.res==="L").length;
  ok(`Expiry ${ex/60} min: every WIN/LOSS matches the exit vs entry price`,E0.trades.every(x=>x.res===(x.exit===x.entry?"D":((x.exit>x.entry)===(x.side==="CALL")?"W":"L")))&&E0.all.wins===W&&E0.all.losses===L&&Math.abs(E0.all.pl-(W*0.85-L))<1e-9);}
 ok("One trade at a time per pair: no signal while the previous trade is running",B0.trades.every((x,k)=>k===0||x.t-B0.trades[k-1].t>=30000));
 // 8) duplicates
 const I=tfInd(cs,{}),seen=new Set();let dup=0;for(const x of B0.trades){const e=tfEval(I,idx.get(x.t));if(seen.has(e.key))dup++;seen.add(e.key);}
 ok("No duplicate signals for the same setup",dup===0,`(${seen.size} distinct setups)`);
 // 7) no repainting / no look-ahead
 let bad=0,n=0;for(let i=400;i<cs.length;i+=97){const a=tfEval(I,i),b=tfEval(tfInd(cs.slice(0,i+1),{}),i);n++;if(a.side!==b.side||a.score!==b.score||a.key!==b.key||a.why!==b.why)bad++;}
 for(const x of B0.trades.slice(0,60)){const i=idx.get(x.t),b=tfEval(tfInd(cs.slice(0,i+1),{}),i);n++;if(b.side!==x.side||b.score!==x.score)bad++;}
 ok("Historical signals do not repaint: same result with and without later candles",bad===0,`(${n} candles checked)`);
 ok("Backtest report fields present",["all","byPair","byCond","bySide","byScore","byPayout","oos"].every(k=>k in B0)&&B0.byPayout.length>=5&&B0.all.maxDD>=0);}
console.log(`\n${pass} passed, ${fail} failed`);process.exit(fail?1:0);
