// Validation of the ALMA + Choppiness strategy code (the exact functions the app, the worker and the watcher run)
// Run:  python3 live/tests/alma_chop_ref.py && node live/tests/alma_chop_test.js
const fs=require("fs"),path=require("path"),HTML=path.join(__dirname,"..","web","index.html");
const core=fs.readFileSync(HTML,"utf8").match(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/)[1];
const {almaArr,chopArr,alInd,alEval,alBacktest,AL}=new Function(core+"\nreturn {almaArr,chopArr,alInd,alEval,alBacktest,AL};")();
let pass=0,fail=0;const ok=(name,cond,extra)=>{if(cond){pass++;console.log("PASS",name,extra||"");}else{fail++;console.log("FAIL",name,extra||"");}};
const near=(a,b,eps)=>Math.abs(a-b)<=eps;

// 1) ALMA against an independent Python implementation + hand checks
const R=JSON.parse(fs.readFileSync(path.join(__dirname,"alma_chop_ref.json")));
const f=almaArr(R.c,9,0.85,6),s=almaArr(R.c,10,0.85,6);let md=0,cnt=0;
for(let i=0;i<R.c.length;i++){if(R.f[i]!=null){md=Math.max(md,Math.abs(f[i]-R.f[i]));cnt++;}if(R.s[i]!=null){md=Math.max(md,Math.abs(s[i]-R.s[i]));cnt++;}}
ok("ALMA 9 and 10 match the independent reference on 500 candles",md<1e-12,`(max difference ${md.toExponential(2)} over ${cnt} values)`);
ok("ALMA 9 first value at candle 9, ALMA 10 at candle 10",!isNaN(f[8])&&isNaN(f[7])&&!isNaN(s[9])&&isNaN(s[8]));
ok("ALMA of a constant series = the constant",almaArr(Array(20).fill(1.2345),9,0.85,6).slice(8).every(v=>near(v,1.2345,1e-12)));
// hand calculation: weights w_k = exp(-(k-m)^2/(2 s^2)), m = 0.85*(9-1) = 6.8, s = 9/6 = 1.5; on 0..8 ALMA = sum(k*w_k)/sum(w_k)
{const m=6.8,sg=1.5;let num=0,den=0;for(let k=0;k<9;k++){const w=Math.exp(-((k-m)**2)/(2*sg*sg));num+=k*w;den+=w;}
 const v=almaArr([0,1,2,3,4,5,6,7,8],9,0.85,6)[8];ok("ALMA 9 hand calculation on 0..8 (weighted toward the newest candles)",near(v,num/den,1e-12)&&v>6&&v<7,`(= ${v.toFixed(6)})`);}

// 2) Choppiness Index formula and thresholds
const ch=chopArr(R.h,R.l,R.c,2);let mc=0;for(let i=0;i<ch.length;i++)if(R.ch[i]!=null)mc=Math.max(mc,Math.abs(ch[i]-R.ch[i]));
ok("Choppiness(2) matches the independent reference",mc<1e-9,`(max difference ${mc.toExponential(2)})`);
{// hand: TR1 = 0.0010, TR2 = 0.0010, range = 1.0020-1.0005 = 0.0015 -> 100*log10(0.0020/0.0015)/log10(2) = 41.50
 const v=chopArr([1.0010,1.0015,1.0020],[1.0000,1.0005,1.0010],[1.0005,1.0012,1.0018],2)[2];ok("Choppiness hand calculation = 41.50 (neutral zone)",near(v,41.5037,1e-3),`(= ${v.toFixed(4)})`);
 const w=chopArr([1.001,1.001,1.001],[1.000,1.000,1.000],[1.0005,1.0005,1.0005],2)[2];ok("Two identical overlapping candles: Choppiness = 100 (choppy, above 61.8)",near(w,100,1e-9));
 const t=chopArr([1.001,1.002,1.003],[1.000,1.001,1.002],[1.001,1.002,1.003],2)[2];ok("Two stacked trend candles: Choppiness = 0 (trending, below 38.2)",near(t,0,1e-9));
 ok("Levels are exactly 61.8 and 38.2, ALMA 9/10, offset 0.85, sigma 6, Chop 2",AL.hi===61.8&&AL.lo===38.2&&AL.fast===9&&AL.slow===10&&AL.offset===0.85&&AL.sigma===6&&AL.chop===2);
 ok("Choppiness(2) stays within 0..100",ch.every(v=>isNaN(v)||(v>=-1e-9&&v<=100+1e-9)));}

// synthetic candles: closes fall, then rise (bullish crossover); wicks control the Choppiness on chosen candles
const T0=Date.UTC(2026,0,5,8,0);
function series(closes,wick){const cs=[];for(let i=0;i<closes.length;i++){const o=i?closes[i-1]:closes[0],c=closes[i],w=wick?wick(i):0;
  cs.push({t:T0+i*60000,o,c,h:Math.max(o,c)+w,l:Math.min(o,c)-w});}return cs;}
const fallRise=[];let p=1.1;for(let i=0;i<25;i++){fallRise.push(+p.toFixed(5));p-=0.0001;}for(let i=0;i<25;i++){p+=0.0003;fallRise.push(+p.toFixed(5));}
const riseFall=fallRise.map(x=>+(2.2-x).toFixed(5));
const sigs=cs=>{const I=alInd(cs),o=[];for(let i=AL.slow;i<cs.length;i++){const e=alEval(I,i);if(e.side)o.push({i,side:e.side,chop:e.chop,fast:e.fast,slow:e.slow});}return o;};
const crosses=cs=>{const I=alInd(cs),o=[];for(let i=AL.slow;i<cs.length;i++){const e=alEval(I,i);if(e.crossUp||e.crossDn)o.push({i,up:e.crossUp,chop:e.chop});}return o;};

// 3) bullish crossover
const up=series(fallRise),cu=crosses(up),su=sigs(up);
ok("Bullish: exactly one crossover in the series",cu.length===1&&cu[0].up,JSON.stringify(cu.map(x=>({i:x.i,chop:+x.chop.toFixed(1)}))));
ok("Bullish: one HIGHER signal, on the crossover candle, Chop < 38.2",su.length===1&&su[0].side==="CALL"&&su[0].i===cu[0].i&&su[0].chop<38.2,
  su[0]?`(candle ${su[0].i}, fast ${su[0].fast.toFixed(5)} > slow ${su[0].slow.toFixed(5)}, chop ${su[0].chop.toFixed(1)})`:"");
{const I=alInd(up),i=cu[0].i;ok("Bullish crossover definition: fast<=slow before, fast>slow on the candle",I.fast[i-1]<=I.slow[i-1]&&I.fast[i]>I.slow[i]);}
// 4) bearish crossover
const dn=series(riseFall),cd=crosses(dn),sd=sigs(dn);
ok("Bearish: one LOWER signal on the crossover candle, Chop < 38.2",cd.length===1&&!cd[0].up&&sd.length===1&&sd[0].side==="PUT"&&sd[0].i===cd[0].i&&sd[0].chop<38.2);
// 5) same crossover, Choppiness above 61.8 -> no signal
{const i=cu[0].i,chp=series(fallRise,k=>k===i||k===i-1?0.002:0),c2=crosses(chp),s2=sigs(chp);
 ok("Chop above 61.8 at the crossover: no signal (crossover itself unchanged)",c2.length===1&&c2[0].i===i&&c2[0].chop>61.8&&s2.length===0,`(chop ${c2[0]&&c2[0].chop.toFixed(1)})`);}
// 6) Choppiness between 38.2 and 61.8 -> no signal
{const i=cu[0].i;let found=null;for(let w=0.00001;w<0.001;w+=0.00001){const cs=series(fallRise,k=>k===i||k===i-1?w:0),c=crosses(cs);if(c.length===1&&c[0].chop>38.2&&c[0].chop<61.8){found={cs,c};break;}}
 ok("Chop between 38.2 and 61.8 at the crossover: no signal",found&&sigs(found.cs).length===0,found?`(chop ${found.c[0].chop.toFixed(1)})`:"(no case built)");}
// exactly 38.2 is not "below 38.2"
{const I={n:12,t:[],c:[],o:[],run:Array(12).fill(0).map((_,i)=>i),fast:Array(12).fill(1),slow:Array(12).fill(1),chop:Array(12).fill(38.2)};I.fast[11]=1.1;
 ok("Chop exactly 38.2: no signal (must be below)",alEval(I,11).crossUp&&!alEval(I,11).side);I.chop[11]=38.19;ok("Chop 38.19 with the same crossover: HIGHER",alEval(I,11).side==="CALL");
 I.fast=Array(12).fill(1.0001);I.slow=Array(12).fill(1.0000);I.chop.fill(10);ok("Lines close together but no crossover (fast stays above): no signal",[10,11].every(i=>!alEval(I,i).side));}

// 7) incomplete candle: the live app analyses only CLOSED candles (closedOf), the forming candle is dropped
{const html=fs.readFileSync(HTML,"utf8"),src=html.match(/function closedOf\(arr,tf\)\{[^\n]*\}/)[0];const closedOf=eval("("+src+")");
 const now=Date.now(),m=Math.floor(now/60000)*60000,arr=[{t:m-120000},{t:m-60000},{t:m}];
 ok("Forming 1-minute candle is excluded before analysis",closedOf(arr,60000).length===2&&closedOf(arr,60000).every(x=>x.t+60000<=now));}

// 8) duplicates and 9) a fresh crossover is needed
{const cs=series(fallRise.concat(Array(40).fill(0).map((_,k)=>+(fallRise[49]+0.0003*(k+1)).toFixed(5)))),s3=sigs(cs);
 ok("Trend keeps going for 40 more candles after the crossover: still exactly one signal",s3.length===1);
 const zig=[];let q=1.1;for(let r=0;r<6;r++){for(let i=0;i<20;i++){q+=(r%2?0.0003:-0.0003);zig.push(+q.toFixed(5));}}
 const cz=series(zig),c4=crosses(cz),s4=sigs(cz);
 let alt=true;for(let k=1;k<c4.length;k++)if(c4[k].up===c4[k-1].up)alt=false;
 ok("Repeated up/down swings: crossovers alternate, one signal per crossover",alt&&s4.length===c4.filter(x=>x.chop<38.2).length&&s4.length>=4,`(${c4.length} crossovers, ${s4.length} signals)`);}
// missing candle inside the rule window -> no signal
{const i=cu[0].i,cs=up.filter((x,k)=>k!==i-3);const s5=sigs(cs);ok("Missing candle in the 11-candle window: no signal",s5.length===0);}

// no look-ahead / no repainting: value at candle i with full history == value with candles up to i only
{const cs=R.c.map((c,i)=>({t:T0+i*60000,o:R.o[i],h:R.h[i],l:R.l[i],c}));const F=alInd(cs);let bad=0,n=0;
 for(let i=AL.slow;i<cs.length;i+=1){const a=alEval(F,i),b=alEval(alInd(cs.slice(0,i+1)),i);n++;if(a.side!==b.side||a.fast!==b.fast||a.slow!==b.slow||a.chop!==b.chop)bad++;}
 ok("No look-ahead / repainting: identical with and without later candles",bad===0,`(${n} candles checked)`);}

// backtest internals on random data: every trade sits on a crossover with Chop < 38.2
{const cs=R.c.map((c,i)=>({t:T0+i*60000,o:R.o[i],h:R.h[i],l:R.l[i],c}));const B=alBacktest({"TEST":cs},{payout:0.85}),I=alInd(cs);
 ok("Backtest: every trade is a fresh crossover with Chop < 38.2",B.all.trades===B.cross.low&&B.all.higher+B.all.lower===B.all.trades,`(${B.cross.total} crossovers: ${B.cross.low} below 38.2, ${B.cross.mid} neutral, ${B.cross.high} above 61.8)`);}
console.log(`\n${pass} passed, ${fail} failed`);process.exit(fail?1:0);
