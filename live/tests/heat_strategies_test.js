// Validation of Strength Pullback and Strength Exhaustion Reversal (the exact functions the app and the watcher run).
// Run:  node live/tests/heat_strategies_test.js
const fs=require("fs"),path=require("path"),HTML=path.join(__dirname,"..","web","index.html");
const core=fs.readFileSync(HTML,"utf8").match(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/)[1];
const {CS,SP,SX,csStrength,spBuild,spEval,spBacktest,sxBuild,sxEval,sxBacktest,hmSessionOpen,egPattern,csEval,csBuild}=new Function(core+"\nreturn {CS,SP,SX,csStrength,spBuild,spEval,spBacktest,sxBuild,sxEval,sxBacktest,hmSessionOpen,egPattern,csEval,csBuild};")();
let pass=0,fail=0;const ok=(name,cond,extra)=>{if(cond){pass++;console.log("PASS",name,extra||"");}else{fail++;console.log("FAIL",name,extra||"");}};
const T0=Date.UTC(2026,0,5,0,0),M=60000;
const rnd=(seed=>()=>((seed=(seed*16807)%2147483647)/2147483647))(5);
// synthetic market: each currency has its own log-value walk with bursts of trend; pair price = base / quote
function market(n,shock){
  const lv={};for(const c of CS.ccy)lv[c]=[0];
  for(let i=1;i<n;i++)for(const c of CS.ccy){let d=(rnd()-0.5)*0.0006;if(shock)d+=shock(c,i);lv[c].push(lv[c][i-1]+d);}
  const base={"EUR/USD":1.08,"GBP/USD":1.27,"USD/JPY":150,"AUD/USD":0.66,"USD/CAD":1.36,"EUR/JPY":162,"GBP/JPY":190,"EUR/GBP":0.85,"NZD/USD":0.6,"AUD/JPY":99};
  const ser={};for(const p of CS.pairs){const [a,b]=p.split("/");const px=i=>base[p]*Math.exp(lv[a][i]-lv[b][i]);const cs=[];
    for(let i=0;i<n;i++){const o=i?px(i-1):px(0),c=px(i),w=Math.abs(c-o)+base[p]*0.00005;cs.push({t:T0+i*M,o,c,h:Math.max(o,c)+rnd()*w*0.6,l:Math.min(o,c)-rnd()*w*0.6});}
    ser[p]=cs;}
  return ser;}
const trendy=(c,i)=>{const k=Math.floor(i/240)%CS.ccy.length;return CS.ccy[k]===c?0.00012*(Math.floor(i/1680)%2?1:-1):0;};
const spiky=(c,i)=>{const k=Math.floor(i/70)%CS.ccy.length;return CS.ccy[k]===c&&i%70<18?0.0006*(Math.floor(i/490)%2?1:-1):0;};
const gapAt=(X,t,A,B)=>{const s=csStrength(X,t);return s.n>=8&&s.cnt[A]>=2&&s.cnt[B]>=2?s.sc[A]-s.sc[B]:NaN;};

// 0) session filter (first 15 min after 08:00 London / 08:00 New York, daylight saving included)
ok("Session filter: London 08:00-08:14 and New York 08:00-08:14 local time are skipped, the rest is not",
  hmSessionOpen(Date.parse("2026-12-16T08:00:00Z"))==="London"&&hmSessionOpen(Date.parse("2026-12-16T08:15:00Z"))===null&&hmSessionOpen(Date.parse("2026-07-16T07:10:00Z"))==="London"
  &&hmSessionOpen(Date.parse("2026-12-16T13:14:00Z"))==="New York"&&hmSessionOpen(Date.parse("2026-07-16T12:00:00Z"))==="New York"&&hmSessionOpen(Date.parse("2026-12-16T10:00:00Z"))===null);

// 1) STRENGTH PULLBACK: every candle follows the written rules
{const ser=market(9000,trendy),Z=spBuild(ser,{sess:0});let bad=0,hi=0,lo=0,nt=0,wt=0,trig=0;
 for(const p of CS.trade){const I=Z.L.pairs[p].I,[A,B]=p.split("/");
  for(let i=1;i<I.n;i++){const t=I.t[i],e=spEval(Z,p,t);
   if(!(I.run[i]>=SP.need)){if(e.side||e.status!=="NO TRADE")bad++;continue;}
   const g=gapAt(Z.L,t,A,B);if(!Number.isFinite(g)){if(e.side)bad++;continue;}
   if(Math.abs(g)<60){if(e.side||e.status!=="WAIT")bad++;wt++;continue;}
   const up=g>0,d=up?1:-1,c=ser[p];
   const tg=up?c[i].c>c[i].o&&c[i].c>c[i-1].h:c[i].c<c[i].o&&c[i].c<c[i-1].l;
   if(!tg){if(e.side||e.status!=="WAIT")bad++;wt++;continue;}trig++;
   let held=true;for(let k=1;k<=10;k++){const gg=gapAt(Z.L,t-k*M,A,B);if(!(gg*d>=60))held=false;}
   let opp=0,ext=up?99:1;for(let j=i-4;j<i;j++){if((c[j].c-c[j].o)*d<0)opp++;ext=up?Math.min(ext,I.r7[j]):Math.max(ext,I.r7[j]);}
   const gs=gapAt(Z.S,t,A,B),AA=[];for(let j=Math.max(14,i-200);j<i;j++)AA.push(I.atr[j]);AA.sort((x,y)=>x-y);const ratio=I.atr[i]/AA[AA.length>>1],rg=c[i].h-c[i].l;
   const good=held&&(up?c[i].c>I.e200[i]:c[i].c<I.e200[i])&&opp>=2&&(up?ext<40:ext>60)&&gs*d>=0&&ratio>=0.5&&ratio<=2.5&&rg<=4*I.atr[i-1];
   if(e.side){if(!good||e.side!==(up?"CALL":"PUT"))bad++;if(up)hi++;else lo++;}else{if(good||e.status!=="NO TRADE"||!e.why)bad++;nt++;}}}
 ok("Strength Pullback, every candle: signal only with 1-h gap ≥ 60 held 10 candles + EMA 200 side + pullback (2 of 4, RSI 7 < 40) + resume candle + 15-candle gap not against + normal market",bad===0,`(${hi} HIGHER, ${lo} LOWER, ${nt} rejected resume candles, ${wt} WAIT)`);
 ok("Strength Pullback: the test data gave signals of both directions and rejected setups",hi>0&&lo>0&&nt>0);
 const B=spBacktest(ser,{payout:0.85,exp:5,P:{sess:0}});
 ok("Strength Pullback backtest: same signals as the live rule, 5-min cooldown per pair, next-open entry",(()=>{const by={};for(const x of B.trades){if(by[x.pair]!=null&&x.t-by[x.pair]<5*M)return false;by[x.pair]=x.t;
   const cs=ser[x.pair],i=cs.findIndex(c=>c.t===x.t);if(x.entry!==cs[i+1].o||x.exit!==cs[i+5].c||spEval(Z,x.pair,x.t).side!==x.side)return false;}return true;})(),`(${B.all.trades} signals)`);
 ok("Strength Pullback: the session filter only removes signals",spBacktest(ser,{payout:0.85,exp:5,P:{sess:1}}).all.trades<=B.all.trades);}

// 2) STRENGTH EXHAUSTION REVERSAL: every candle follows the written rules
{const ser=market(9000,spiky),Z=sxBuild(ser,{sess:0});let bad=0,hi=0,lo=0,nt=0,wt=0;
 for(const p of CS.trade){const I=Z.X.pairs[p].I,[A,B]=p.split("/");
  for(let i=1;i<I.n;i++){const t=I.t[i],e=sxEval(Z,p,t);
   if(!(I.run[i]>=SX.need)){if(e.side||e.status!=="NO TRADE")bad++;continue;}
   const g=gapAt(Z.X,t,A,B);if(!Number.isFinite(g)){if(e.side)bad++;continue;}
   let mx=-1e9,mxk=0,mn=1e9,mnk=0;for(let k=0;k<=5;k++){const gg=gapAt(Z.X,t-k*M,A,B);if(!Number.isFinite(gg))continue;if(gg>mx){mx=gg;mxk=k;}if(gg<mn){mn=gg;mnk=k;}}
   const dn=mx>=100,upC=mn<=-100;if(!dn&&!upC){if(e.side||e.status!=="WAIT")bad++;wt++;continue;}
   const up=upC&&(!dn||-mn>mx),c=ser[p],pat=egPattern(c[i].o,c[i].h,c[i].l,c[i].c,c[i-1].o,c[i-1].c,up);
   if(!pat){if(e.side||e.status!=="WAIT")bad++;wt++;continue;}
   const pk=up?mn:mx,pr=I.rsi[i-(up?mnk:mxk)],drop=up?g-pk:pk-g;
   const AA=[];for(let j=Math.max(14,i-200);j<i;j++)AA.push(I.atr[j]);AA.sort((x,y)=>x-y);const ratio=I.atr[i]/AA[AA.length>>1],rg=c[i].h-c[i].l;
   const good=(up?pr<30:pr>70)&&drop>=20&&ratio>=0.5&&ratio<=2.5&&rg<=4*I.atr[i-1];
   if(e.side){if(!good||e.side!==(up?"CALL":"PUT"))bad++;if(up)hi++;else lo++;}else{if(good||e.status!=="NO TRADE"||!e.why)bad++;nt++;}}}
 ok("Exhaustion Reversal, every candle: signal only after a gap ≥ 100 (RSI > 70 / < 30 at the peak) that came back ≥ 20 + a reversal candle against it + normal market",bad===0,`(${hi} HIGHER, ${lo} LOWER, ${nt} rejected, ${wt} WAIT)`);
 ok("Exhaustion Reversal: the test data gave signals of both directions and rejected setups",hi>0&&lo>0&&nt>0);
 const B=sxBacktest(ser,{payout:0.85,exp:3,P:{sess:0}});
 ok("Exhaustion Reversal: it fades the strong side (LOWER when the base was the strong one)",B.trades.every(x=>{const e=sxEval(Z,x.pair,x.t);return e.side===x.side&&(x.side==="PUT"?e.peak>=100:e.peak<=-100);}),`(${B.all.trades} signals)`);
 ok("Exhaustion Reversal backtest: 5-min cooldown per pair, entry = next open, exit = close 3 min later",(()=>{const by={};for(const x of B.trades){if(by[x.pair]!=null&&x.t-by[x.pair]<5*M)return false;by[x.pair]=x.t;
   const cs=ser[x.pair],i=cs.findIndex(c=>c.t===x.t);if(x.entry!==cs[i+1].o||x.exit!==cs[i+3].c)return false;}return true;})());
 ok("Both new backtests grade every expiry (1, 2, 3, 5 min)",Object.keys(B.byExp).join()==="1 min,2 min,3 min,5 min");}

// 3) shared data checks, and Currency Strength Heat is unchanged
{const part=market(600);delete part["EUR/JPY"];delete part["GBP/JPY"];delete part["EUR/GBP"];const Z=spBuild(part,{}),t=part["EUR/USD"][400].t;
 ok("Fewer than 8 of 10 pairs = NO TRADE",spEval(Z,"EUR/USD",t).status==="NO TRADE"&&sxEval(sxBuild(part,{}),"EUR/USD",t).status==="NO TRADE");
 const Y=spBuild(market(600),{});ok("OTC pairs and USD/CAD are never traded",spEval(Y,"EUR/USD-OTC",Y.L.pairs["EUR/USD"].I.t[400]).status==="NO TRADE"&&spEval(Y,"USD/CAD",Y.L.pairs["EUR/USD"].I.t[400]).status==="NO TRADE");
 const ser=market(2000,spiky),X=csBuild(ser,{});ok("Currency Strength Heat still uses its own 15-candle settings",X.P.win===15&&X.P.gap===60&&typeof csEval(X,"EUR/USD",ser["EUR/USD"][1500].t).status==="string");}

console.log(`\n${pass} passed, ${fail} failed`);process.exit(fail?1:0);
