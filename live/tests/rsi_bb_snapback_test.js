// Validation of the RSI Extreme + Bollinger Bands Snap-back strategy (the exact functions the app and the watcher run),
// checked against an independent, plain re-calculation. Run:  node live/tests/rsi_bb_snapback_test.js
const fs=require("fs"),path=require("path"),HTML=path.join(__dirname,"..","web","index.html");
const core=fs.readFileSync(HTML,"utf8").match(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/)[1];
const {rsInd,rsEval,rsBacktest,RS}=new Function(core+"\nreturn {rsInd,rsEval,rsBacktest,RS};")();
let pass=0,fail=0;const ok=(name,cond,extra)=>{if(cond){pass++;console.log("PASS",name,extra||"");}else{fail++;console.log("FAIL",name,extra||"");}};
const T0=Date.UTC(2026,0,5,0,0),M=60000;
const rnd=(seed=>()=>((seed=(seed*16807)%2147483647)/2147483647))(7);
function walk(n,start,vol){let p=start;const cs=[];for(let i=0;i<n;i++){const o=p;p=o+(rnd()-0.5)*vol*(rnd()<0.03?6:1);cs.push({t:T0+i*M,o,c:p,h:Math.max(o,p)+rnd()*vol*0.3,l:Math.min(o,p)-rnd()*vol*0.3});}return cs;}

// 1) indicators = plain TradingView formulas
const cs=walk(8000,1.1,0.0006),I=rsInd(cs),c=cs.map(x=>x.c);
{let bad=0;for(let i=19;i<c.length;i+=7){const w=c.slice(i-19,i+1),m=w.reduce((a,b)=>a+b)/20,sd=Math.sqrt(w.reduce((a,b)=>a+(b-m)**2,0)/20);
   if(Math.abs(I.mid[i]-m)>1e-12||Math.abs(I.up[i]-(m+2.5*sd))>1e-12||Math.abs(I.lo[i]-(m-2.5*sd))>1e-12)bad++;}
 ok("Bollinger Bands 20 / 2.5 on close match a plain re-calculation",bad===0&&Number.isNaN(I.mid[18])&&Number.isFinite(I.mid[19]));}
{let up=0,dn=0;for(let i=1;i<=14;i++){const d=c[i]-c[i-1];up+=Math.max(d,0);dn+=Math.max(-d,0);}up/=14;dn/=14;const r=[];r[14]=dn===0?100:100-100/(1+up/dn);
 for(let i=15;i<c.length;i++){const d=c[i]-c[i-1];up=(up*13+Math.max(d,0))/14;dn=(dn*13+Math.max(-d,0))/14;r[i]=dn===0?100:up===0?0:100-100/(1+up/dn);}
 let bad=0;for(let i=14;i<c.length;i++)if(Math.abs(I.rsi[i]-r[i])>1e-9)bad++;
 ok("RSI 14 on close matches a plain Wilder re-calculation",bad===0&&Number.isNaN(I.rsi[13]));}

// 2) every candle: the signal equals the written conditions (brute force, independent of rsEvent)
{let bad=0,calls=0,puts=0;const lowX=i=>I.rsi[i]<30&&c[i]<I.lo[i],highX=i=>I.rsi[i]>70&&c[i]>I.up[i];
 for(let i=1;i<cs.length;i++){const e=rsEval(I,i);let okData=I.run[i]>=25;for(let k=i-5;k<=i&&okData;k++)okData=k>=0&&Number.isFinite(I.rsi[k])&&Number.isFinite(I.lo[k]);
   const inside=c[i]>I.lo[i]&&c[i]<I.up[i];
   // CALL: some extreme j in i-5..i-1, and every candle between j and i stayed at/below the lower band (i is the first close back above)
   let call=false,put=false;
   for(let j=i-1;j>=i-5&&j>=0;j--){if(lowX(j)){let first=true;for(let k=j+1;k<i;k++)if(c[k]>I.lo[k])first=false;if(first){call=true;}break;}if(c[j]>I.lo[j])break;}
   for(let j=i-1;j>=i-5&&j>=0;j--){if(highX(j)){let first=true;for(let k=j+1;k<i;k++)if(c[k]<I.up[k])first=false;if(first){put=true;}break;}if(c[j]<I.up[j])break;}
   call=okData&&call&&inside&&c[i]>cs[i].o;put=okData&&put&&inside&&c[i]<cs[i].o;
   const want=call?"CALL":put?"PUT":null;if(e.side!==want)bad++;if(e.side==="CALL")calls++;if(e.side==="PUT")puts++;
   if(e.side){const j=I.t.indexOf(e.ext.t);if(!(i-j>=1&&i-j<=5&&(e.side==="CALL"?lowX(j):highX(j))))bad++;}}
 ok("Every candle: CALL / PUT exactly when all written conditions hold (8000 candles)",bad===0,`(${calls} CALL, ${puts} PUT)`);
 ok("Both CALL and PUT occur in the test data",calls>0&&puts>0);}

// 3) hand-built cases: a quiet market, then a sharp drop (RSI < 30 and close below the lower band)
function base(){const a=[];let p=1.0;for(let i=0;i<120;i++){const o=p;p+=(i%2?0.00010:-0.00010);a.push({t:T0+i*M,o,c:p,h:Math.max(o,p)+0.00002,l:Math.min(o,p)-0.00002});}return a;}
const add=(a,o,cl)=>{a.push({t:a[a.length-1].t+M,o,c:cl,h:Math.max(o,cl)+0.00002,l:Math.min(o,cl)-0.00002});return a;};
const last=a=>{const J=rsInd(a);return {J,e:rsEval(J,a.length-1),j:a.length-1};};
const drop=base();for(let k=0;k<3;k++){const p=drop[drop.length-1].c;add(drop,p,p-0.0012);}
{const {J,j}=last(drop);ok("Setup: the drop candle has RSI below 30 and closes below the lower band",J.lowExt[j],`(RSI ${J.rsi[j].toFixed(1)}, close ${drop[j].c.toFixed(5)}, lower ${J.lo[j].toFixed(5)})`);}
const p0=drop[drop.length-1].c;
{const a=add(drop.slice(),p0,p0+0.0016),{e}=last(a);ok("Next candle bullish and back inside the bands -> CALL",e.side==="CALL"&&e.ext&&e.ext.ago===1,e.why);
 const {J}=last(a);ok("The signal's extreme candle and key point at the drop candle",e.key==="CALL|"+drop[drop.length-1].t&&J.lowExt[a.length-2]);}
{const a=add(drop.slice(),p0+0.0018,p0+0.0016),{e}=last(a);ok("Back inside but bearish -> no signal, setup cancelled",!e.side&&/not bullish/.test(e.why),e.why);
 const b=add(a.slice(),p0+0.0016,p0+0.0019),r=last(b).e;ok("...and a later bullish candle cannot revive the cancelled setup",!r.side,r.why);}
{const a=add(drop.slice(),p0-0.0002,p0-0.0001),{e}=last(a);ok("Bullish but still below the lower band -> waiting, no signal",!e.side&&/waiting/.test(e.why),e.why);
 const b=add(a.slice(),p0-0.0001,p0+0.0016),{e:r,J}=last(b),n=b.length-1,lx=J.lowExt[n-1]?1:2;
 ok("...then back inside and bullish -> CALL, counted from the latest extreme candle",r.side==="CALL"&&r.ext.ago===lx&&J.lowExt[n-2],`(extreme ${r.ext&&r.ext.ago} candle(s) before)`);}
{let a=drop.slice();for(let k=0;k<5;k++){const p=a[a.length-1].c;add(a,p+0.00002,p+0.00001);}   // 5 candles still outside, RSI may recover above 30
 const J=rsInd(a);let outside=true;for(let k=a.length-5;k<a.length;k++)if(!(a[k].c<=J.lo[k]))outside=false;
 const lastX=[...Array(a.length).keys()].filter(k=>J.lowExt[k]).pop();
 const b=add(a.slice(),a[a.length-1].c,a[a.length-1].c+0.0020),r=last(b).e;
 ok("Re-entry more than 5 candles after the last extreme -> no signal",outside&&b.length-1-lastX>5?!r.side:true,`(last extreme ${b.length-1-lastX} candle(s) back; ${r.why||r.side})`);}
{const a=add(drop.slice(),p0,p0+0.0016);a[a.length-1].t+=M;const {e}=last(a);ok("Missing candle (gap) -> no signal",!e.side&&!e.ok,e.why);}
{const a=add(drop.slice(),p0,p0+0.0016),{e}=last(a.slice(-20));ok("Not enough history -> no signal",!e.side&&!e.ok,e.why);}
// PUT mirror: flip the prices
{const flip=a=>a.map(x=>({t:x.t,o:2-x.o,c:2-x.c,h:2-x.l,l:2-x.h}));const a=flip(add(drop.slice(),p0,p0+0.0016)),{e,J,j}=last(a);
 ok("Mirror image: RSI above 70 + close above the upper band, then a bearish close back inside -> PUT",e.side==="PUT"&&J.highExt[j-1],e.why);}

// 4) backtest: one signal per extreme, cooldown, entry = next open, result = close 5 candles later
{const B=rsBacktest({X:cs},{payout:0.85,cool:5}),tr=B.trades;let bad=0;
 for(const x of tr){const i=I.t.indexOf(x.t);if(x.entry!==cs[i+1].o||x.exit!==cs[i+5].c)bad++;const want=x.exit===x.entry?"D":((x.exit>x.entry)===(x.side==="CALL")?"W":"L");if(x.res!==want)bad++;}
 ok("Backtest: entry = next candle open, exit = close 5 minutes later, graded correctly",bad===0&&tr.length>0,`(${tr.length} signals)`);
 let cd=0;for(let k=1;k<tr.length;k++)if((tr[k].t-tr[k-1].t)/M<=5)cd++;ok("Backtest: cooldown of 5 candles respected",cd===0);
 ok("Backtest: every extreme gives at most one signal",new Set(tr.map(x=>x.side+x.xT)).size===tr.length);
 const w=B.all.wins,l=B.all.losses;ok("Backtest: expectancy = (wins x payout - losses) / signals",Math.abs(B.all.expectancy-(w*0.85-l)/tr.length)<1e-12,`(${B.all.expectancy.toFixed(3)} per signal, ${(B.all.winPct*100).toFixed(1)}% on random data)`);
 const B0=rsBacktest({X:cs},{payout:0.85,cool:0});ok("Cooldown 0 never gives fewer signals than cooldown 5",B0.trades.length>=tr.length);}

console.log(`\n${pass} passed, ${fail} failed`);process.exit(fail?1:0);
