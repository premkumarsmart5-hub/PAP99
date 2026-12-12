// Validation of the Bollinger Bands + EMA 200 strategy (the exact functions the app, the worker and the watcher run),
// checked against an independent, plain re-calculation. Run:  node live/tests/bollinger_ema200_test.js
const fs=require("fs"),path=require("path"),HTML=path.join(__dirname,"..","web","index.html");
const core=fs.readFileSync(HTML,"utf8").match(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/)[1];
const {bbInd,bbEval,bbBacktest,bbSession,BB}=new Function(core+"\nreturn {bbInd,bbEval,bbBacktest,bbSession,BB};")();
let pass=0,fail=0;const ok=(name,cond,extra)=>{if(cond){pass++;console.log("PASS",name,extra||"");}else{fail++;console.log("FAIL",name,extra||"");}};
const T0=Date.UTC(2026,0,5,0,0),M=60000;
const rnd=(seed=>()=>((seed=(seed*16807)%2147483647)/2147483647))(11);
function walk(n,start,vol,drift){let p=start;const cs=[];for(let i=0;i<n;i++){const o=p;p=o+(rnd()-0.5)*vol+(drift||0)*Math.sin(i/300);cs.push({t:T0+i*M,o,c:p,h:Math.max(o,p)+rnd()*vol*0.3,l:Math.min(o,p)-rnd()*vol*0.3});}return cs;}

// 1) indicators = plain TradingView formulas (SMA 20 +- 2 x population stdev; EMA 200 seeded with SMA 200)
const cs=walk(6000,1.1,0.0006,0.00004),I=bbInd(cs),c=cs.map(x=>x.c);
{let bad=0;for(let i=19;i<c.length;i+=7){const w=c.slice(i-19,i+1),m=w.reduce((a,b)=>a+b)/20,sd=Math.sqrt(w.reduce((a,b)=>a+(b-m)**2,0)/20);
   if(Math.abs(I.mid[i]-m)>1e-12||Math.abs(I.up[i]-(m+2*sd))>1e-12||Math.abs(I.lo[i]-(m-2*sd))>1e-12)bad++;}
 ok("Bollinger Bands 20 / 2.0 on close match a plain re-calculation",bad===0&&Number.isNaN(I.mid[18])&&Number.isFinite(I.mid[19]));}
{const e=[];let v=c.slice(0,200).reduce((a,b)=>a+b)/200;e[199]=v;for(let i=200;i<c.length;i++){v=(2/201)*c[i]+(1-2/201)*v;e[i]=v;}
 let bad=0;for(let i=199;i<c.length;i++)if(Math.abs(I.ema[i]-e[i])>1e-12)bad++;
 ok("EMA 200 on close matches a plain re-calculation (seeded with the 200-candle average)",bad===0&&Number.isNaN(I.ema[198]));}

// 2) every candle: the signal equals the four written conditions, nothing more
{let bad=0,calls=0,puts=0;for(let i=1;i<cs.length;i++){const e=bbEval(I,i);
   const okData=Number.isFinite(I.ema[i])&&I.run[i]>=20&&Number.isFinite(I.lo[i-1]);
   const call=okData&&c[i]>I.ema[i]&&c[i-1]<I.lo[i-1]&&c[i]>I.lo[i]&&c[i]<I.up[i]&&c[i]>cs[i].o;
   const put=okData&&c[i]<I.ema[i]&&c[i-1]>I.up[i-1]&&c[i]<I.up[i]&&c[i]>I.lo[i]&&c[i]<cs[i].o;
   const want=call?"CALL":put?"PUT":null;if(e.side!==want)bad++;if(e.side==="CALL")calls++;if(e.side==="PUT")puts++;}
 ok("Every candle: CALL / PUT exactly when all written conditions hold (6000 candles)",bad===0,`(${calls} CALL, ${puts} PUT)`);
 ok("CALL and PUT never on the same candle, and both occur in the test data",calls>0&&puts>0);}

// 3) hand-built cases on top of a steady uptrend (price above EMA 200)
function base(){const a=[];let p=1.0;for(let i=0;i<260;i++){const o=p;p+=(i%2?0.00014:-0.00008);a.push({t:T0+i*M,o,c:p,h:Math.max(o,p)+0.00002,l:Math.min(o,p)-0.00002});}return a;}
const add=(a,o,cl)=>{a.push({t:a[a.length-1].t+M,o,c:cl,h:Math.max(o,cl)+0.00002,l:Math.min(o,cl)-0.00002});return a;};
{const a=base(),I0=bbInd(a),L=a.length-1,p=a[L].c,lo=I0.lo[L];
 const drop=add(a.slice(),p,lo-0.0015);const I1=bbInd(drop),j=drop.length-1;
 ok("Setup: a close below the lower band in an uptrend (above EMA 200)",drop[j].c<I1.lo[j]&&drop[j].c>I1.ema[j],`(close ${drop[j].c.toFixed(5)}, lower ${I1.lo[j].toFixed(5)}, EMA ${I1.ema[j].toFixed(5)})`);
 const okC=add(drop.slice(),drop[j].c,drop[j].c+0.0010),e1=bbEval(bbInd(okC),okC.length-1);
 ok("Next candle bullish and back inside the bands -> CALL",e1.side==="CALL"&&e1.inside&&e1.bull&&e1.aboveEma,e1.why);
 const bear=add(drop.slice(),drop[j].c+0.0012,drop[j].c+0.0010),e2=bbEval(bbInd(bear),bear.length-1);
 ok("Back inside but bearish confirmation candle -> no signal",!e2.side&&/not bullish/.test(e2.why),e2.why);
 const still=add(drop.slice(),drop[j].c-0.0003,drop[j].c-0.0001),e3=bbEval(bbInd(still),still.length-1);
 ok("Bullish but still below the lower band -> no signal",!e3.side&&/inside/.test(e3.why),e3.why);
 const late=add(add(drop.slice(),drop[j].c+0.0012,drop[j].c+0.0010),drop[j].c+0.0010,drop[j].c+0.0016),e4=bbEval(bbInd(late),late.length-1);
 ok("Back inside and bullish only on the 2nd candle after the outside close -> no signal ('subsequent' = the next candle)",!e4.side&&late[late.length-2].c>bbInd(late).lo[late.length-2],e4.why);
 // the same shape below EMA 200 (downtrend) must not give CALL
 const dn=base().map((x,i,arr)=>({t:x.t,o:2-x.o,c:2-x.c,h:2-x.l,l:2-x.h}));const Id=bbInd(dn),Ld=dn.length-1;
 const d2=add(dn.slice(),dn[Ld].c,Id.lo[Ld]-0.0015);const k=d2.length-1;const d3=add(d2.slice(),d2[k].c,d2[k].c+0.0010),e5=bbEval(bbInd(d3),d3.length-1);
 ok("Same CALL shape but price below EMA 200 -> no signal",!e5.side&&!e5.aboveEma,e5.why);
 // mirror image -> PUT
 const mir=okC.map(x=>({t:x.t,o:2-x.o,c:2-x.c,h:2-x.l,l:2-x.h})),e6=bbEval(bbInd(mir),mir.length-1);
 ok("Mirror image (downtrend, close above the upper band, bearish back inside) -> PUT",e6.side==="PUT"&&e6.belowEma&&e6.bear&&e6.inside,e6.why);
 // EMA 200 unavailable
 const short=okC.slice(-199),e7=bbEval(bbInd(short),short.length-1);
 ok("Only 199 candles (EMA 200 unavailable) -> no signal",!e7.side&&/EMA 200 not available/.test(e7.why),e7.why);
 // missing candle inside the window
 const gap=okC.map((x,i)=>i>=okC.length-5?Object.assign({},x,{t:x.t+M}):x),e8=bbEval(bbInd(gap),gap.length-1);
 ok("A missing candle in the last 21 minutes -> no signal",!e8.side&&/missing candles/.test(e8.why),e8.why);}

// 4) backtest: entry = next candle open, result = close 5 minutes later; cooldown; no duplicates; nothing hidden
const B=bbBacktest({X:cs},{payout:0.85,cool:5}),idx=new Map(cs.map((x,i)=>[x.t,i]));
ok("Entry reference = open of the next candle, result = close of the candle ending entry + 5 min",B.trades.length>0&&B.trades.every(x=>{const i=idx.get(x.t);return x.entry===cs[i+1].o&&x.exit===cs[i+5].c&&cs[i+5].t+M-cs[i+1].t===5*M;}),`(${B.trades.length} signals)`);
ok("Result is WIN / LOSS / DRAW from entry vs exit price, CALL up / PUT down",B.trades.every(x=>x.res===(x.exit===x.entry?"D":((x.exit>x.entry)===(x.side==="CALL")?"W":"L"))));
ok("Cooldown: at least 6 candles between signals on an asset (5 cooldown candles)",B.trades.every((x,k)=>k===0||(x.t-B.trades[k-1].t)/M>=6));
{const B0=bbBacktest({X:cs},{payout:0.85,cool:0}),B9=bbBacktest({X:cs},{payout:0.85,cool:9});
 ok("Cooldown is configurable (0 gives more signals, 9 fewer)",B0.all.trades>B.all.trades&&B9.all.trades<B.all.trades,`(0: ${B0.all.trades}, 5: ${B.all.trades}, 9: ${B9.all.trades})`);}
ok("No duplicate signals from the same setup",new Set(B.trades.map(x=>x.side+(x.t-M))).size===B.trades.length);
ok("Every signal is counted, losses included (total = wins + losses + draws)",B.all.trades===B.all.wins+B.all.losses+B.all.draws&&B.all.trades===B.trades.length&&B.all.losses>0);
ok("CALL + PUT = total; by asset and by session add up to the total",B.all.calls+B.all.puts===B.all.trades&&Object.values(B.byPair).reduce((a,x)=>a+x.trades,0)===B.all.trades&&Object.values(B.bySession).reduce((a,x)=>a+x.trades,0)===B.all.trades,
  `(sessions: ${Object.keys(B.bySession).length})`);
ok("Win % = wins / (wins + losses)",Math.abs(B.all.winPct-B.all.wins/(B.all.wins+B.all.losses))<1e-12);
{let bad=0,n=0;for(const x of B.trades.slice(0,80)){const i=idx.get(x.t),e=bbEval(bbInd(cs.slice(0,i+1)),i);n++;if(e.side!==x.side)bad++;}
 ok("No look-ahead: each signal is the same when every later candle is removed",bad===0,`(${n} checked)`);}
ok("Sessions by UTC hour (UAE = UTC+4)",bbSession(Date.UTC(2026,0,5,3))==="Asia (04:00-11:00 UAE)"&&bbSession(Date.UTC(2026,0,5,13))==="London + New York (16:00-20:00 UAE)"&&bbSession(Date.UTC(2026,0,5,22)).startsWith("Late"));
console.log(`\n${pass} passed, ${fail} failed`);process.exit(fail?1:0);
