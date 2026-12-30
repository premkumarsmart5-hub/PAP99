// Validation of the Trend Pullback strategy (the exact functions the app and the watcher run).
// Run:  node live/tests/trend_pullback_test.js
const fs=require("fs"),path=require("path"),HTML=path.join(__dirname,"..","web","index.html");
const core=fs.readFileSync(HTML,"utf8").match(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/)[1];
const {tpInd,tpEval,tpBacktest}=new Function(core+"\nreturn {tpInd,tpEval,tpBacktest};")();
let pass=0,fail=0;const ok=(name,cond,extra)=>{if(cond){pass++;console.log("PASS",name,extra||"");}else{fail++;console.log("FAIL",name,extra||"");}};
const M5=300000,T0=Date.UTC(2026,0,5),rnd=(seed=>()=>((seed=(seed*16807)%2147483647)/2147483647))(17),wk=t=>[0,6].includes(new Date(t).getUTCDay());
function walk(n){let p=1.1;const cs=[];for(let i=0;i<n;i++){const o=p;let h=p,l=p;for(let k=0;k<8;k++){p+=(rnd()-0.5)*1e-4;h=Math.max(h,p);l=Math.min(l,p);}if(rnd()<0.003)continue;cs.push({t:T0+i*M5,o,h,l,c:p});}return cs;}
const cs=walk(12000),I=tpInd(cs);

// 1) plain re-calculation of every rule, written separately
{const D=cs.filter(x=>!wk(x.t)),c=D.map(x=>x.c),ema=n=>{const o=[];let e=c.slice(0,n).reduce((a,b)=>a+b)/n;o[n-1]=e;for(let i=n;i<c.length;i++){e=c[i]*2/(n+1)+e*(1-2/(n+1));o[i]=e;}return o;};
 const a=ema(50),b=ema(200),raw=i=>{const w=D.slice(i-13,i+1),h=Math.max(...w.map(x=>x.h)),l=Math.min(...w.map(x=>x.l));return h===l?50:100*(c[i]-l)/(h-l);},k=i=>(raw(i)+raw(i-1)+raw(i-2))/3;
 let bad=0,n=0;for(let i=200;i<D.length;i++){const adj=D[i].t-D[i-1].t===M5,s=adj&&a[i]>b[i]&&c[i]>b[i]&&k(i-1)<=20&&k(i)>20?"CALL":adj&&a[i]<b[i]&&c[i]<b[i]&&k(i-1)>=80&&k(i)<80?"PUT":null;if(s)n++;if(s!==tpEval(I,i).side)bad++;}
 ok("Signals = plain re-calculation of the rules",bad===0&&n>50,`${n} signals`);}
// 2) no look-ahead
{let bad=0,n=0;for(let i=250;i<I.n;i+=7){const J=tpInd(cs.filter(x=>x.t<=I.t[i]));n++;if(J.n!==i+1||tpEval(J,i).side!==tpEval(I,i).side)bad++;}ok("No look-ahead: data cut at i gives the same decision",bad===0,`${n} cut points`);}
// 3) the live card (last 3,000 candles) agrees with the backtest (full history)
{let bad=0,n=0;for(let i=4500;i<I.n;i+=3){const j=cs.findIndex(x=>x.t===I.t[i]),J=tpInd(cs.slice(Math.max(0,j-2999),j+1));n++;if(tpEval(J,J.n-1).side!==tpEval(I,i).side)bad++;}ok("Live window gives the same signals as the full history",bad===0,`${n} candles`);}
// 4) grading
{const B=tpBacktest({P:cs},{payout:0.85}),at=new Map(cs.map(x=>[x.t,x]));let bad=0;
 for(const x of B.trades){const e=at.get(x.t+M5),z=at.get(x.t+3*M5);if(!e||!z||x.entry!==e.o||x.exit!==z.c||x.res!==(z.c===e.o?"D":(z.c>e.o)===(x.side==="CALL")?"W":"L"))bad++;}
 ok("Entry = next open, exit = close of the 3rd candle",bad===0&&B.trades.length>50,`${B.trades.length} trades`);
 ok("Profit = wins x payout - losses",Math.abs(B.all.pl-(B.all.wins*0.85-B.all.losses))<1e-9);
 ok("No weekend signals",B.trades.every(x=>!wk(x.t)));}
// 5) random prices: about 50%
{const B=tpBacktest({R:walk(300000)},{payout:0.85}),n=B.all.wins+B.all.losses;ok("Random prices: win rate close to 50%",Math.abs(B.all.winPct-0.5)<4*Math.sqrt(0.25/n)&&B.all.verdict!=="PASS",`${(B.all.winPct*100).toFixed(2)}% of ${n}`);}
console.log(`\n${pass} passed, ${fail} failed`);process.exit(fail?1:0);
