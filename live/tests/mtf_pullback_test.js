// Validation of the MTF Trend-Pullback Heat Map strategy (the exact functions the app and the watcher run).
// Run:  node live/tests/mtf_pullback_test.js
const fs=require("fs"),path=require("path"),HTML=path.join(__dirname,"..","web","index.html");
const core=fs.readFileSync(HTML,"utf8").match(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/)[1];
const {MT,mtAgg,mtInd,mtBuild,mtEval,mtTrend,mtBacktest,bbEmaArr,rsRsiArr}=new Function(core+"\nreturn {MT,mtAgg,mtInd,mtBuild,mtEval,mtTrend,mtBacktest,bbEmaArr,rsRsiArr};")();
let pass=0,fail=0;const ok=(name,cond,extra)=>{if(cond){pass++;console.log("PASS",name,extra||"");}else{fail++;console.log("FAIL",name,extra||"");}};
const T0=Date.UTC(2026,0,5,0,0),M=60000,near=(a,b)=>Math.abs(a-b)<=1e-9*Math.max(1,Math.abs(a),Math.abs(b));
const rnd=(seed=>()=>((seed=(seed*16807)%2147483647)/2147483647))(11);
function series(n,p0){   // trending regimes with pullbacks, so the strategy has setups to find
  let p=p0||1.1,drift=0;const cs=[];
  for(let i=0;i<n;i++){if(i%300===0)drift=(rnd()-0.5)*0.00012;const o=p;p+=drift+(rnd()-0.5)*0.00025;
    cs.push({t:T0+i*M,o,c:p,h:Math.max(o,p)+rnd()*0.00008,l:Math.min(o,p)-rnd()*0.00008});}
  return cs;}
const cs=series(9000),B=mtBuild(cs);

// 1) higher timeframes: built only from complete buckets, OHLC exact
{const hole=cs.filter((x,i)=>i!==607);const A=mtAgg(hole,5),b=Math.floor(cs[607].t/(5*M))*5*M,x=A.find(q=>q.t===T0+300*M),src=cs.slice(300,305);
 ok("5/15/30-minute candles: only complete buckets, open/high/low/close exact",!A.some(q=>q.t===b)&&A.length===1799&&x.o===src[0].o&&x.c===src[4].c
   &&x.h===Math.max(...src.map(q=>q.h))&&x.l===Math.min(...src.map(q=>q.l))&&mtAgg(cs,30).length===300);}

// 2) indicators vs an independent straightforward implementation (Wilder ATR / +DI / -DI / ADX, ATR percentile)
{const I=B.s[5],c=mtAgg(cs,5),n=c.length,rma=(a,len)=>{const o=[];let v=null,s=0,k=0;for(let i=0;i<a.length;i++){if(a[i]==null){o.push(NaN);continue;}
   if(k<len){s+=a[i];k++;v=k===len?s/len:null;o.push(v==null?NaN:v);}else{v=(v*(len-1)+a[i])/len;o.push(v);}}return o;};
 const tr=c.map((x,i)=>i?Math.max(x.h-x.l,Math.abs(x.h-c[i-1].c),Math.abs(x.l-c[i-1].c)):x.h-x.l),trD=tr.map((v,i)=>i?v:null);
 const up=c.map((x,i)=>i&&x.h-c[i-1].h>c[i-1].l-x.l&&x.h-c[i-1].h>0?x.h-c[i-1].h:i?0:null),dn=c.map((x,i)=>i&&c[i-1].l-x.l>x.h-c[i-1].h&&c[i-1].l-x.l>0?c[i-1].l-x.l:i?0:null);
 const atr=rma(tr,14),a=rma(trD,14),pu=rma(up,14),md=rma(dn,14),pdi=a.map((v,i)=>100*pu[i]/v),mdi=a.map((v,i)=>100*md[i]/v),adx=rma(pdi.map((v,i)=>Number.isFinite(v)?100*Math.abs(v-mdi[i])/((v+mdi[i])||1):null),14);
 let bad=0;for(let i=60;i<n;i++)if(!near(atr[i],I.atr[i])||!near(pdi[i],I.pdi[i])||!near(mdi[i],I.mdi[i])||!near(adx[i],I.adx[i]))bad++;
 let pb=0;for(let i=300;i<n;i+=7){const w=I.atr.slice(i-200,i);if(I.apct[i]!==100*w.filter(v=>v<I.atr[i]).length/200)pb++;}
 ok("ATR 14, +DI, -DI and ADX 14 (Wilder) match an independent calculation; ATR percentile = share of the previous 200 ATRs below",bad===0&&pb===0,`${n-60} candles`);}

// 3) trend definition
{const I=B.s[15];let bad=0;for(let j=60;j<I.n;j++){const e=I.e20,c=I.c[j],want=e[j]>I.e50[j]&&e[j]>e[j-3]&&c>e[j]?"bull":e[j]<I.e50[j]&&e[j]<e[j-3]&&c<e[j]?"bear":"neutral";if(mtTrend(I,j)!==want)bad++;}
 ok("Trend: bullish = EMA20 > EMA50, EMA20 rising over 3 candles, close > EMA20; bearish = mirror; else neutral",bad===0);}

// 4) every candle follows the written rules (checked independently), score >= 80 needed
const ind=(I,j,up)=>{const a=I.atr[j],rg=I.h[j]-I.l[j];let lv=up?Infinity:-Infinity;
  for(let k=j-3;k>=Math.max(3,j-200);k--){let pk=true;for(let q=1;q<=3;q++){if(up?!(I.h[k]>I.h[k-q]&&I.h[k]>=I.h[k+q]):!(I.l[k]<I.l[k-q]&&I.l[k]<=I.l[k+q]))pk=false;}
    if(pk&&(up?I.h[k]>I.c[j]&&I.h[k]<lv:I.l[k]<I.c[j]&&I.l[k]>lv))lv=up?I.h[k]:I.l[k];}
  return {pull:up?I.l[j]<=I.e20[j]+0.15*a:I.h[j]>=I.e20[j]-0.15*a,ema:up?I.c[j]>I.e20[j]:I.c[j]<I.e20[j],prev:up?I.c[j]>I.h[j-1]:I.c[j]<I.l[j-1],
    body:(up?I.c[j]>I.o[j]:I.c[j]<I.o[j])&&rg>0&&Math.abs(I.c[j]-I.o[j])/rg>=0.45,rsi:up?I.rsi[j]>=52&&I.rsi[j]<=68&&I.rsi[j]>I.rsi[j-1]:I.rsi[j]>=32&&I.rsi[j]<=48&&I.rsi[j]<I.rsi[j-1],
    vol:I.apct[j]>=20&&I.apct[j]<=90,clr:!Number.isFinite(lv)||Math.abs(lv-I.c[j])/a>=0.6};};
const sigs=[];
for(const ex of [5,10]){const [ef,mf,cf]=MT.map[ex],E=B.s[ef],Mn=B.s[mf],C=B.s[cf];let bad=0,n=0,calls=0,puts=0,lowScore=0;
  for(let i=400;i<E.n;i++){const T=E.t[i]+E.tf,e=mtEval(B,ex,T);if(!e.ok)continue;n++;
    const j=Mn.at.get(Math.floor(T/Mn.tf)*Mn.tf-Mn.tf),k=C.at.get(Math.floor(T/C.tf)*C.tf-C.tf);
    const want=[true,false].map(up=>{const x=ind(E,i,up),mt=mtTrend(Mn,j),ct=mtTrend(C,k);
      const all=mt===(up?"bull":"bear")&&ct!==(up?"bear":"bull")&&Mn.adx[j]>=18&&(up?Mn.pdi[j]>Mn.mdi[j]:Mn.mdi[j]>Mn.pdi[j])&&Object.values(x).every(Boolean);return all;});
    const exp=want[0]?"CALL":want[1]?"PUT":null;
    if(exp&&e.score<80)lowScore++;
    if((e.side||null)!==exp)bad++;if(e.side==="CALL")calls++;if(e.side==="PUT"){puts++;}if(e.side)sigs.push({ex,T,e});
    if(e.side&&!(e.score>=80&&e.checks.every(c=>c[1])))bad++;}
  ok(`${ex}-min expiry (${ef}m / ${mf}m / ${cf}m): CALL / PUT exactly when every mandatory rule holds, all checklist items true`,bad===0&&calls+puts>0,`${n} candles, ${calls} CALL, ${puts} PUT`);}

// 5) mirror image: flipping the price chart turns every CALL into a PUT with the same score
{const P0=2.2,mir=cs.map(x=>({t:x.t,o:P0-x.o,c:P0-x.c,h:P0-x.l,l:P0-x.h})),BM=mtBuild(mir);let bad=0,n=0;
 for(const s of sigs){const m=mtEval(BM,s.ex,s.T);n++;if(m.side!==(s.e.side==="CALL"?"PUT":"CALL")||Math.abs(m.score-s.e.score)>0)bad++;}
 ok("PUT is the exact inverse of CALL (mirrored chart gives the opposite signal, same score)",bad===0&&n>0,`${n} signals`);}

// 6) no look-ahead: the same result when every later candle is removed or changed
{let bad=0;const pick=sigs.filter((_,i)=>i%2===0).slice(0,25);
 for(const s of pick){const k=cs.findIndex(x=>x.t===s.T);const cut=cs.slice(0,k).concat(cs.slice(k).map(x=>({t:x.t,o:x.o*1.01,c:x.c*0.99,h:x.h*1.02,l:x.l*0.98})));
   const a=mtEval(mtBuild(cs.slice(0,k)),s.ex,s.T),b=mtEval(mtBuild(cut),s.ex,s.T);if(a.side!==s.e.side||b.side!==s.e.side||a.score!==s.e.score||b.score!==s.e.score)bad++;}
 ok("No look-ahead: signal and score unchanged when later candles are removed or altered (pivots wait for 3 later candles)",bad===0,`${pick.length} signals`);}

// 7) incomplete data never signals
{const s=sigs.find(x=>x.ex===5),k=cs.findIndex(x=>x.t===s.T),h=cs.filter((_,i)=>i!==k-3),e1=mtEval(mtBuild(h),5,s.T),e2=mtEval(B,10,s.T+M),e3=mtEval(B,7,s.T);
 ok("Missing candles, a 10-min check off the 5-minute close and an unknown expiry give NO TRADE",e1.status==="NO TRADE"&&!e1.side&&/missing|incomplete/.test(e1.why)&&e2.status==="NO TRADE"&&!e2.side&&e3.status==="NO TRADE");}

// 8) backtest: same engine, entry = next 1-minute open, exit = close at expiry, walk-forward status
{const R=mtBacktest({"EUR/USD":cs,"EUR/USD-OTC":series(9000,1.3)},{payout:0.85,P:{dev:15}});let bad=0;
 for(const x of R.trades.filter(q=>q.pair==="EUR/USD")){const k=cs.findIndex(c=>c.t===x.signalAt),e=mtEval(B,x.exp,x.signalAt);
   if(e.side!==x.side||x.entry!==cs[k].o||x.exit!==cs[k+x.exp-1].c||x.res!==(x.exit===x.entry?"D":(x.exit>x.entry)===(x.side==="CALL")?"W":"L")||Math.abs(x.entry-e.close)>0.15*e.atr)bad++;}
 const ids=new Set(R.trades.map(x=>x.pair+x.signalAt+x.exp)),st=Object.values(R.byExp).every(w=>w.status===(w.oos.wins+w.oos.losses<40?"INSUFFICIENT DATA":w.oos.low>R.be?"VALIDATED":"NOT VALIDATED"));
 const mk=R.trades.every(x=>x.market===(/-OTC$/.test(x.pair)?"OTC":"Regular"));
 ok("Backtest: same signals as live, entry = next open within 0.15 ATR, result at expiry, no duplicates, walk-forward status rule",bad===0&&ids.size===R.trades.length&&st&&mk&&R.trades.length>0,
   `${R.trades.length} results · `+MT.exps.map(x=>x+"m "+R.byExp[x].status).join(", "));
 const one=mtBacktest({"EUR/USD":cs.slice(0,2000)},{payout:0.85,P:{}});ok("Short history is reported as INSUFFICIENT DATA, never VALIDATED",Object.values(one.byExp).every(w=>w.status==="INSUFFICIENT DATA"));}

console.log(`\n${pass} passed, ${fail} failed`);process.exit(fail?1:0);
