// Validation of the Fractal + RSI 50 strategy (the exact functions the app and the watcher run).
// Run:  node live/tests/fractal_rsi_test.js
const fs=require("fs"),path=require("path"),HTML=path.join(__dirname,"..","web","index.html");
const core=fs.readFileSync(HTML,"utf8").match(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/)[1];
const {frInd,frRun,frBacktest,FR}=new Function(core+"\nreturn {frInd,frRun,frBacktest,FR};")();
let pass=0,fail=0;const ok=(name,cond,extra)=>{if(cond){pass++;console.log("PASS",name,extra||"");}else{fail++;console.log("FAIL",name,extra||"");}};
const T0=Date.UTC(2026,0,5,0,0),M=60000;
const rnd=(seed=>()=>((seed=(seed*16807)%2147483647)/2147483647))(5);
function walk(n,vol){let p=1.1;const cs=[];for(let i=0;i<n;i++){const o=p;p=o+(rnd()-0.5)*vol;cs.push({t:T0+i*M,o,c:p,h:Math.max(o,p)+rnd()*vol*0.3,l:Math.min(o,p)-rnd()*vol*0.3});}return cs;}
const cs=walk(6000,0.0004),I=frInd(cs);

// 1) fractal period 2 and RSI 5 = plain re-calculation
{let bad=0;for(let j=2;j<cs.length-2;j++){const u=[j-2,j-1,j+1,j+2].every(k=>cs[j].h>cs[k].h),d=[j-2,j-1,j+1,j+2].every(k=>cs[j].l<cs[k].l);if(u!==I.up[j]||d!==I.dn[j])bad++;}
 ok("Fractal (period 2) = plain re-calculation",bad===0,`${I.up.filter(Boolean).length} red, ${I.dn.filter(Boolean).length} green`);
 const c=cs.map(x=>x.c);let g=0,l=0;for(let i=1;i<=5;i++){const d=c[i]-c[i-1];if(d>0)g+=d;else l-=d;}g/=5;l/=5;let bad2=0;
 for(let i=6;i<c.length;i++){const d=c[i]-c[i-1];g=(g*4+(d>0?d:0))/5;l=(l*4+(d<0?-d:0))/5;const r=l===0?100:100-100/(1+g/l);if(Math.abs(r-I.rsi[i])>1e-9)bad2++;}ok("RSI 5 (Wilder) = plain re-calculation",bad2===0);}

// 2) a fractal is used only once the 2 candles after it have closed
{let bad=0;for(let i=0;i<cs.length;i++){const j=I.fj[i];if(j>=0&&j+2>i)bad++;}ok("Fractal used only after confirmation (2 closed candles later)",bad===0);}

// 3) no look-ahead: data cut at candle i gives the same decision at i (both stop methods)
for(const stop of ["fractal","loss"]){const F=frRun(I,stop);let bad=0,n=0;
  for(let i=60;i<cs.length;i+=11){const Ic=frInd(cs.slice(0,i+1)),Fc=frRun(Ic,stop);n++;if(Fc.next[i]!==F.next[i]||Fc.k[i]!==F.k[i])bad++;}
  ok(`No look-ahead (${stop}): data cut at i gives the same decision`,bad===0,`${n} cut points`);}

// 4) rules: a cycle starts only on an RSI cross of 50 with a matching newest fractal; it continues every candle until the stop
for(const stop of ["fractal","loss"]){const F=frRun(I,stop);let badStart=0,badCont=0,badStop=0,starts=0,conts=0;
  for(let i=1;i<cs.length;i++){const d=F.next[i];if(!d)continue;
    if(F.k[i]===1){starts++;const cr=d>0?I.rsi[i-1]<=50&&I.rsi[i]>50:I.rsi[i-1]>=50&&I.rsi[i]<50;if(!cr||I.bias[i]!==d)badStart++;}
    else{conts++;if(F.next[i-1]!==d||F.k[i-1]!==F.k[i]-1||I.bias[i]===-d)badCont++;if(stop==="loss"&&(cs[i].c-cs[i].o)*d<0)badStop++;}}
  ok(`Starts = RSI cross of 50 + matching newest fractal (${stop})`,badStart===0,`${starts} cycles`);
  ok(`Continues each candle, never past the opposite fractal (${stop})`,badCont===0,`${conts} follow-up trades`);
  if(stop==="loss")ok("Stop at first loss: no trade after a losing candle in the cycle",badStop===0);
  let endOk=0,endBad=0;for(let i=1;i<cs.length;i++){if(F.next[i-1]&&!F.next[i]&&F.k[i]!==1){const d=F.next[i-1],r=(cs[i].c-cs[i].o)*d;if(I.bias[i]===-d||(stop==="loss"&&r<0))endOk++;else endBad++;}}
  ok(`Every cycle ends for the stated reason (${stop})`,endBad===0,`${endOk} endings`);}

// 5) random prices: about 50% (a clearly higher rate would mean a bug such as look-ahead)
{const big=walk(150000,0.0004);for(const stop of ["fractal","loss"]){const B=frBacktest({R:big},{payout:0.85,stop}),n=B.all.wins+B.all.losses,se=Math.sqrt(0.25/n);
  ok(`Random prices (${stop}): win rate close to 50%`,Math.abs(B.all.winPct-0.5)<4*se+0.005,`${(B.all.winPct*100).toFixed(2)}% of ${n}, ${B.cycles} cycles`);}}

// 6) backtest grading: trade = open -> close of the next candle, equal = tie, profit = wins x payout - losses
{const B=frBacktest({P:cs},{payout:0.85,stop:"fractal"});let bad=0;
 for(const x of B.trades){const i=cs.findIndex(c=>c.t===x.t),e=cs[i+1].o,ex=cs[i+1].c;if(x.entry!==e||x.exit!==ex||x.res!==(ex===e?"D":((ex>e)===(x.side==="CALL")?"W":"L")))bad++;}
 ok("Backtest: entry = next candle open, exit = its close",bad===0,`${B.trades.length} trades`);
 ok("Backtest: profit = wins x payout - losses",Math.abs(B.all.pl-(B.all.wins*0.85-B.all.losses))<1e-9);
 ok("Backtest: first + later trades = all",B.first.trades+B.cont.trades===B.all.trades);}
console.log(`\n${pass} passed, ${fail} failed`);process.exit(fail?1:0);
