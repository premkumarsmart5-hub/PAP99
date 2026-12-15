// Validation of the Currency Strength Heat strategy (the exact functions the app and the watcher run).
// Run:  node live/tests/currency_strength_test.js
const fs=require("fs"),path=require("path"),HTML=path.join(__dirname,"..","web","index.html");
const core=fs.readFileSync(HTML,"utf8").match(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/)[1];
const {CS,csBuild,csStrength,csEval,csBacktest,egInd}=new Function(core+"\nreturn {CS,csBuild,csStrength,csEval,csBacktest,egInd};")();
let pass=0,fail=0;const ok=(name,cond,extra)=>{if(cond){pass++;console.log("PASS",name,extra||"");}else{fail++;console.log("FAIL",name,extra||"");}};
const T0=Date.UTC(2026,0,5,0,0),M=60000;
const rnd=(seed=>()=>((seed=(seed*16807)%2147483647)/2147483647))(7);
// synthetic market: each currency has its own log-value walk; a pair's price = base value / quote value (like real forex)
function market(n,shock){
  const lv={};for(const c of CS.ccy)lv[c]=[0];
  for(let i=1;i<n;i++)for(const c of CS.ccy){let d=(rnd()-0.5)*0.0006;if(shock)d+=shock(c,i);lv[c].push(lv[c][i-1]+d);}
  const base={"EUR/USD":1.08,"GBP/USD":1.27,"USD/JPY":150,"AUD/USD":0.66,"USD/CAD":1.36,"EUR/JPY":162,"GBP/JPY":190,"EUR/GBP":0.85,"NZD/USD":0.6,"AUD/JPY":99};
  const ser={};for(const p of CS.pairs){const [a,b]=p.split("/");const px=i=>base[p]*Math.exp(lv[a][i]-lv[b][i]);const cs=[];
    for(let i=0;i<n;i++){const o=i?px(i-1):px(0),c=px(i),w=Math.abs(c-o)+base[p]*0.0001;cs.push({t:T0+i*M,o,c,h:Math.max(o,c)+rnd()*w*0.3,l:Math.min(o,c)-rnd()*w*0.3});}
    ser[p]=cs;}
  return ser;}

// 1) pairs that can trade
ok("CAD and NZD are on one pair each: USD/CAD and NZD/USD never trade, the other 8 can",CS.trade.length===8&&!CS.trade.includes("USD/CAD")&&!CS.trade.includes("NZD/USD"));

// 2) the strength score follows the written formula
const ser=market(3000),X=csBuild(ser,{});
{const t=ser["EUR/USD"][2000].t,S0=csStrength(X,t);let bad=0;
 for(const c of CS.ccy){let s=0,k=0;for(const p of CS.pairs){const [a,b]=p.split("/");if(a!==c&&b!==c)continue;const I=egInd(ser[p],{rsi:14}),i=2000,j=i-15,m=(I.c[i]-I.c[j])/I.atr[i];s+=a===c?m:-m;k++;}
   const want=Math.max(-100,Math.min(100,s/k/(2.5*Math.sqrt(15))*100));if(Math.abs(want-S0.sc[c])>1e-9)bad++;}
 ok("Score = average ATR-move over 15 candles on the currency's pairs, / (2.5 x √15) x 100, capped to ±100",bad===0&&S0.n===10,JSON.stringify(Object.fromEntries(Object.entries(S0.sc).map(([k,v])=>[k,Math.round(v)]))));
 ok("The 7 scores are inside -100..+100 on every candle",Object.values(X.pairs["EUR/USD"].I.t).slice(100).every(tt=>Object.values(csStrength(X,tt).sc).every(v=>v>=-100&&v<=100)));}

// 3) a strong currency is detected: push EUR up for 20 minutes, then check the heat map
{const sh=market(1200,(c,i)=>i>=1150&&i<1170&&c==="EUR"?0.0004:0),Y=csBuild(sh,{}),t=sh["EUR/USD"][1169].t,S0=csStrength(Y,t);
 const rank=CS.ccy.slice().sort((a,b)=>S0.sc[b]-S0.sc[a]);
 ok("A currency that keeps rising is the strongest on the heat map",rank[0]==="EUR"&&S0.sc.EUR>60,`EUR ${S0.sc.EUR.toFixed(0)}, order ${rank.join(" > ")}`);}

// 4) every candle of every pair: the output follows the written rules
{let bad=0,hi=0,lo=0,nt=0,wt=0;const big=market(8000,(c,i)=>{const k=Math.floor(i/90)%CS.ccy.length;return CS.ccy[k]===c&&i%90<25?0.00035*(Math.floor(i/630)%2?1:-1):0;});
 const Z=csBuild(big,{});
 for(const p of CS.pairs){const I=Z.pairs[p].I;
  for(let i=1;i<I.n;i++){const t=I.t[i],e=csEval(Z,p,t);
   if(!CS.trade.includes(p)){if(e.side||e.status!=="NO TRADE")bad++;continue;}
   if(!(I.run[i]>=CS.need)){if(e.side||e.status!=="NO TRADE")bad++;continue;}
   const S0=csStrength(Z,t),[A,B]=p.split("/"),gap=S0.sc[A]-S0.sc[B];
   if(Math.abs(gap)<60){if(e.side||e.status!=="WAIT")bad++;wt++;continue;}
   const up=gap>0,S1=csStrength(Z,t-5*M),gp=S1.sc[A]-S1.sc[B],c=big[p][i],rg=c.h-c.l,body=c.c-c.o;
   const AA=[];for(let j=Math.max(14,i-200);j<i;j++)AA.push(I.atr[j]);AA.sort((x,y)=>x-y);const ratio=I.atr[i]/AA[AA.length>>1];
   const good=(up?gap>gp:gap<gp)&&(up?body>0:body<0)&&Math.abs(body)>=0.5*rg&&(up?I.rsi[i]<70:I.rsi[i]>30)&&ratio>=0.5&&ratio<=2.5&&rg<=4*I.atr[i-1];
   if(e.side){if(!good||e.side!==(up?"CALL":"PUT")||e.status!==(up?"HIGHER":"LOWER"))bad++;if(up)hi++;else lo++;}
   else{if(good||e.status!=="NO TRADE"||!e.why)bad++;nt++;}}}
 ok("Every candle: HIGHER/LOWER only when gap ≥ 60 + growing + strong candle + RSI not stretched + normal market",bad===0,`(${hi} HIGHER, ${lo} LOWER, ${nt} NO TRADE, ${wt} WAIT)`);
 ok("The test data produced signals of both directions and rejected setups",hi>0&&lo>0&&nt>0);

 // 5) backtest
 const B=csBacktest(big,{payout:0.85,exp:5,P:{}});
 ok("Backtest: never two signals on the same pair within 5 minutes",(()=>{const by={};for(const x of B.trades){if(by[x.pair]!=null&&x.t-by[x.pair]<5*M)return false;by[x.pair]=x.t;}return true;})(),`(${B.all.trades} signals, ${B.cooled} skipped by the cooldown)`);
 ok("Backtest: entry = open of the next candle, exit = close 5 min later, result graded from them",B.trades.every(x=>{const cs=big[x.pair],i=cs.findIndex(c=>c.t===x.t);return x.entry===cs[i+1].o&&x.exit===cs[i+5].c&&x.res===(x.exit===x.entry?"D":(x.exit>x.entry)===(x.side==="CALL")?"W":"L");}));
 ok("Backtest: only the 8 tradable pairs give signals",B.trades.every(x=>CS.trade.includes(x.pair)));
 ok("Backtest grades every expiry (1, 2, 3, 5 min)",Object.keys(B.byExp).join()==="1 min,2 min,3 min,5 min"&&B.tradesByExp[5].length===B.trades.length);
 // 6) a stricter gap gives fewer signals
 const B2=csBacktest(big,{payout:0.85,exp:5,P:{gap:90}});ok("A higher gap setting gives fewer signals",B2.all.trades<B.all.trades,`(${B.all.trades} → ${B2.all.trades})`);}

// 7) data checks
{const part=market(400);delete part["EUR/JPY"];delete part["GBP/JPY"];delete part["EUR/GBP"];const Y=csBuild(part,{}),t=part["EUR/USD"][300].t,e=csEval(Y,"EUR/USD",t);
 ok("Fewer than 8 of 10 pairs with the candle = NO TRADE",e.status==="NO TRADE"&&/7 of 10/.test(e.why),e.why);
 const Z=csBuild(market(400),{}),t2=Z.pairs["EUR/USD"].I.t[300];
 ok("OTC pairs are refused",csEval(Z,"EUR/USD-OTC",t2).status==="NO TRADE");
 ok("USD/CAD is never traded (CAD on one pair)",csEval(Z,"USD/CAD",t2).status==="NO TRADE");}

console.log(`\n${pass} passed, ${fail} failed`);process.exit(fail?1:0);
