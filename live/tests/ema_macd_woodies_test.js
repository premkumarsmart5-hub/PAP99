// Validation of the EMA 95 + MACD + Woodies CCI strategy (the exact functions the app and the watcher run).
// Run:  node live/tests/ema_macd_woodies_test.js
const fs=require("fs"),path=require("path"),HTML=path.join(__dirname,"..","web","index.html");
const core=fs.readFileSync(HTML,"utf8").match(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/)[1];
const {wmInd,wmEval,wmBacktest,WM}=new Function(core+"\nreturn {wmInd,wmEval,wmBacktest,WM};")();
let pass=0,fail=0;const ok=(name,cond,extra)=>{if(cond){pass++;console.log("PASS",name,extra||"");}else{fail++;console.log("FAIL",name,extra||"");}};
const T0=Date.UTC(2026,0,5,0,0),M=60000;
const rnd=(seed=>()=>((seed=(seed*16807)%2147483647)/2147483647))(7);
function walk(n,vol){let p=1.1;const cs=[];for(let i=0;i<n;i++){const o=p;p=o+(rnd()-0.5)*vol;cs.push({t:T0+i*M,o,c:p,h:Math.max(o,p)+rnd()*vol*0.3,l:Math.min(o,p)-rnd()*vol*0.3});}return cs;}
const cs=walk(6000,0.0004),I=wmInd(cs),c=cs.map(x=>x.c);

// 1) indicators = plain re-calculation
{const ema=(a,n)=>{const o=new Array(a.length).fill(NaN);let s=0;for(let i=0;i<n;i++)s+=a[i];let e=s/n;o[n-1]=e;for(let i=n;i<a.length;i++){e=a[i]*2/(n+1)+e*(1-2/(n+1));o[i]=e;}return o;};
 const e95=ema(c,95),f=ema(c,12),s=ema(c,26),m=c.map((_,i)=>f[i]-s[i]),sg=new Array(c.length).fill(NaN),v=ema(m.slice(25),9);for(let i=0;i<v.length;i++)sg[25+i]=v[i];
 const close=(a,b)=>a.every((x,i)=>Number.isNaN(x)?Number.isNaN(b[i]):Math.abs(x-b[i])<1e-12);
 ok("EMA 95 = plain re-calculation",close(I.ema,e95));ok("MACD 12/26 and signal 9 = plain re-calculation",close(I.macd,m)&&close(I.sig,sg));
 const cci=n=>c.map((_,i)=>{if(i<n-1)return NaN;const w=c.slice(i-n+1,i+1),a=w.reduce((x,y)=>x+y)/n,d=w.reduce((x,y)=>x+Math.abs(y-a),0)/n;return d?(c[i]-a)/(0.015*d):0;});
 ok("Woodies CCI Turbo 11 and CCI 14 (close) = plain re-calculation",close(I.turbo,cci(11))&&close(I.cci,cci(14)));}

// 2) every signal meets all three rules, and is the first candle of its setup
{let bad=0,n=0;for(let i=40;i<cs.length;i++){const z=wmEval(I,i);if(!z.side)continue;n++;const d=z.dir;
  const ma=(c[i]-I.ema[i])*d>0&&(c[i]-cs[i].o)*d>0&&((c[i-1]-I.ema[i-1])*d<=0||(c[i-2]-I.ema[i-2])*d<=0);
  const mc=(I.macd[i]-I.sig[i])*d>0&&(I.macd[i]-I.macd[i-1])*d>0,cc=I.turbo[i]*d>0&&I.cci[i]*d>0;
  if(!(ma&&mc&&cc))bad++;const p=wmEval(I,i-1);if(p.side===z.side)bad++;}
 ok("Every signal: EMA 95 cross + MACD + both CCI lines agree, first candle of the setup",bad===0,`${n} signals`);}

// 3) no look-ahead: data cut at i gives the same decision
{let bad=0,n=0;for(let i=150;i<cs.length;i+=13){const Ic=wmInd(cs.slice(0,i+1));n++;const a=wmEval(Ic,i),b=wmEval(I,i);if(a.side!==b.side)bad++;}
 ok("No look-ahead: data cut at i gives the same decision",bad===0,`${n} cut points`);}

// 4) random prices: about 50%
{const big=walk(150000,0.0004),B=wmBacktest({R:big},{payout:0.85,hold:2}),n=B.all.wins+B.all.losses,se=Math.sqrt(0.25/n);
 ok("Random prices: win rate close to 50%",Math.abs(B.all.winPct-0.5)<4*se+0.005,`${(B.all.winPct*100).toFixed(2)}% of ${n}`);}

// 5) backtest grading: entry = next candle open, exit = close 2 candles later, tie = D
{const B=wmBacktest({P:cs},{payout:0.85,hold:2});let bad=0;
 for(const x of B.trades){const i=cs.findIndex(k=>k.t===x.t),e=cs[i+1].o,ex=cs[i+2].c;if(x.entry!==e||x.exit!==ex||x.res!==(ex===e?"D":((ex>e)===(x.side==="CALL")?"W":"L")))bad++;}
 ok("Backtest: entry = next candle open, exit = close at 2 minutes",bad===0,`${B.trades.length} trades`);
 ok("Backtest: profit = wins x payout - losses",Math.abs(B.all.pl-(B.all.wins*0.85-B.all.losses))<1e-9);
 const g=cs.slice();g.splice(3000,1);const Bg=wmBacktest({P:g},{payout:0.85,hold:2});ok("Backtest: trades across a missing candle are not graded",Bg.trades.every(x=>{const i=g.findIndex(k=>k.t===x.t);return g[i+2].t-g[i].t===2*M;}),`${Bg.gapSkip} skipped`);}
console.log(`\n${pass} passed, ${fail} failed`);process.exit(fail?1:0);
