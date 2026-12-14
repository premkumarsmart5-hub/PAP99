// Validation of the End Game · AI RSI Reversal strategy (the exact functions the app and the watcher run).
// Run:  node live/tests/end_game_test.js
const fs=require("fs"),path=require("path"),HTML=path.join(__dirname,"..","web","index.html");
const core=fs.readFileSync(HTML,"utf8").match(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/)[1];
const {egInd,egEval,egBacktest,egPattern,EG}=new Function(core+"\nreturn {egInd,egEval,egBacktest,egPattern,EG};")();
let pass=0,fail=0;const ok=(name,cond,extra)=>{if(cond){pass++;console.log("PASS",name,extra||"");}else{fail++;console.log("FAIL",name,extra||"");}};
const T0=Date.UTC(2026,0,5,0,0),M=60000;
const rnd=(seed=>()=>((seed=(seed*16807)%2147483647)/2147483647))(11);
function walk(n,start,vol){let p=start;const cs=[];for(let i=0;i<n;i++){const o=p;p=o+(rnd()-0.5)*vol*(rnd()<0.03?6:1);cs.push({t:T0+i*M,o,c:p,h:Math.max(o,p)+rnd()*vol*0.4,l:Math.min(o,p)-rnd()*vol*0.4});}return cs;}

// 1) candle patterns
ok("Bullish engulfing",(egPattern(1.0,1.012,0.999,1.011,1.006,1.001,true)||{}).name==="bullish engulfing");
ok("Hammer",(egPattern(1.008,1.0105,0.999,1.010,1.012,1.0115,true)||{}).name==="hammer");
ok("Strong bullish rejection",(egPattern(1.006,1.0102,1.0,1.010,1.0,1.003,true)||{}).name==="strong bullish rejection");
ok("Bearish engulfing",(egPattern(1.011,1.012,0.999,1.0,1.005,1.010,false)||{}).name==="bearish engulfing");
ok("Shooting star",(egPattern(1.002,1.011,1.0,1.0005,1.0,1.001,false)||{}).name==="shooting star");
ok("A plain small bearish candle is no bullish confirmation",egPattern(1.005,1.006,1.0,1.002,1.0,1.005,true)===null);

// 2) RSI identical to the plain Wilder calculation
const cs=walk(9000,1.1,0.0006),I=egInd(cs),c=cs.map(x=>x.c);
{let up=0,dn=0;for(let i=1;i<=14;i++){const d=c[i]-c[i-1];up+=Math.max(d,0);dn+=Math.max(-d,0);}up/=14;dn/=14;let bad=0;
 for(let i=15;i<c.length;i++){const d=c[i]-c[i-1];up=(up*13+Math.max(d,0))/14;dn=(dn*13+Math.max(-d,0))/14;const r=dn===0?100:up===0?0:100-100/(1+up/dn);if(Math.abs(I.rsi[i]-r)>1e-9)bad++;}
 ok("RSI 14 on close matches a plain Wilder re-calculation",bad===0);}

// 3) every candle: the output follows the written rules
{let bad=0,hi=0,lo=0,nt=0,wt=0;
 for(let i=1;i<cs.length;i++){const e=egEval(I,i),r0=I.rsi[i-1],r1=I.rsi[i];
   const up=r0<30&&r1>=30,dn=r0>70&&r1<=70,okData=I.run[i]>=EG.need;
   if(!okData){if(e.status!=="NO TRADE"||e.side)bad++;continue;}
   if(!up&&!dn){if(e.status!=="WAIT"||e.side)bad++;wt++;continue;}
   // a signal needs every mandatory condition
   if(e.side){const rg=cs[i].h-cs[i].l,pos=(cs[i].c-cs[i].l)/rg,pat=egPattern(cs[i].o,cs[i].h,cs[i].l,cs[i].c,cs[i-1].o,cs[i-1].c,up);
     const good=pat&&(up?pos>=0.5:pos<=0.5)&&e.atrRatio>=0.5&&e.atrRatio<=2.5&&rg<=4*I.atr[i-1]&&e.conf>=70&&e.side===(up?"CALL":"PUT")&&e.status===(up?"HIGHER":"LOWER");
     if(!good)bad++;if(up)hi++;else lo++;
     if(Math.abs(e.conf-Math.round(e.parts.reduce((a,q)=>a+q.pts,0)))>0||e.parts.some(q=>q.pts<0||q.pts>q.max))bad++;}
   else{if(e.status!=="NO TRADE"||!e.why)bad++;nt++;}}
 ok("Every candle: HIGHER/LOWER only when RSI crosses back + reversal candle + not contradictory + normal market + confidence ≥ 70",bad===0,`(${hi} HIGHER, ${lo} LOWER, ${nt} NO TRADE, ${wt} WAIT)`);
 ok("The test data produced signals of both directions and rejected setups",hi>0&&lo>0&&nt>0);}

// 4) no signal just because RSI is in the zone
{let bad=0;for(let i=1;i<cs.length;i++){const e=egEval(I,i);if(e.side&&(I.rsi[i]<30||I.rsi[i]>70))bad++;}
 ok("No signal while RSI is still below 30 / above 70",bad===0);}

// 5) no look-ahead: adding future candles never changes an earlier decision
{let bad=0;for(let n=600;n<3000;n+=37){const a=egEval(egInd(cs.slice(0,n)),n-1),b=egEval(I,n-1);
   if(a.status!==b.status||a.conf!==b.conf||a.side!==b.side)bad++;}
 ok("Decisions use closed candles up to the signal only (identical with or without later candles)",bad===0);}

// 6) settings are respected
{const I2=egInd(cs,{rsi:7,os:25,ob:75,minConf:85});let bad=0,n=0;
 for(let i=1;i<cs.length;i++){const e=egEval(I2,i);if(!e.side)continue;n++;
   const up=e.side==="CALL";if(!(up?I2.rsi[i-1]<25&&I2.rsi[i]>=25:I2.rsi[i-1]>75&&I2.rsi[i]<=75)||e.conf<85)bad++;}
 ok("Custom RSI period / levels / minimum confidence are applied",bad===0,`(${n} signals)`);}

// 7) missing candles: no signal until enough consecutive closed candles again
{const g=cs.slice(0,3000).concat(cs.slice(3010,4000));const Ig=egInd(g);let bad=0;
 for(let i=3000;i<3000+EG.need;i++)if(egEval(Ig,i).side)bad++;
 ok("A gap in the data blocks signals until "+EG.need+" consecutive candles exist again",bad===0&&egEval(Ig,3001).status==="NO TRADE");}

// 8) backtest: same rules, grades every expiry from the next candle's open
{const B=egBacktest({X:cs},{payout:0.85,exp:1});let bad=0,cnt=0;
 for(let i=1;i<cs.length;i++){const e=egEval(I,i);if(e.side&&i+1<cs.length)cnt++;}
 for(const x of B.trades){const i=cs.findIndex(q=>q.t===x.t),e=egEval(I,i);
   if(!e.side||e.side!==x.side||x.entry!==cs[i+1].o||x.exit!==cs[i+1].c||x.res!==(x.exit===x.entry?"D":(x.exit>x.entry)===(x.side==="CALL")?"W":"L"))bad++;}
 ok("Backtest trades = live signals, entry = next open, 1-min expiry = close of that candle",bad===0&&B.trades.length===cnt,`(${B.trades.length})`);
 const B3=egBacktest({X:cs},{payout:0.85,exp:3});let bad3=0;
 for(const x of B3.trades){const i=cs.findIndex(q=>q.t===x.t);if(x.exit!==cs[i+3].c)bad3++;}
 ok("3-minute expiry is graded on the close of the 3rd candle",bad3===0&&B3.byExp["3 min"].trades===B3.trades.length);
 const s=B.all;ok("Summary numbers add up",s.wins+s.losses+s.draws===s.trades&&s.calls+s.puts===s.trades&&B.bySide.HIGHER.trades===s.calls&&Object.values(B.byConf).reduce((a,q)=>a+q.trades,0)===s.trades);}

console.log(`\n${pass} passed, ${fail} failed`);process.exit(fail?1:0);
