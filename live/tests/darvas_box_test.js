// Validation of the Darvas Box breakout strategy (the exact functions the app and the watcher run).
// Run:  node live/tests/darvas_box_test.js
const fs=require("fs"),path=require("path"),HTML=path.join(__dirname,"..","web","index.html");
const core=fs.readFileSync(HTML,"utf8").match(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/)[1];
const {dvInd,dvEval,dvBacktest}=new Function(core+"\nreturn {dvInd,dvEval,dvBacktest};")();
let pass=0,fail=0;const ok=(name,cond,extra)=>{if(cond){pass++;console.log("PASS",name,extra||"");}else{fail++;console.log("FAIL",name,extra||"");}};
const T0=Date.UTC(2026,0,5,0,0),M=60000;
const rnd=(seed=>()=>((seed=(seed*16807)%2147483647)/2147483647))(11);
function walk(n,vol){let p=1.1;const cs=[];for(let i=0;i<n;i++){const o=p;p=o+(rnd()-0.5)*vol;cs.push({t:T0+i*M,o,c:p,h:Math.max(o,p)+rnd()*vol*0.3,l:Math.min(o,p)-rnd()*vol*0.3});}return cs;}
const cs=walk(6000,0.0004),I=dvInd(cs);

// 1) Darvas box (period 5) = straight port of the common TradingView formula (valuewhen / barssince)
{const h=cs.map(x=>x.h),l=cs.map(x=>x.l),n=cs.length,P=5,hi=(i,k)=>Math.max(...h.slice(Math.max(0,i-k+1),i+1)),lo=(i,k)=>Math.min(...l.slice(Math.max(0,i-k+1),i+1));
 const cond=h.map((v,i)=>i>=P&&v>hi(i-1,P));let bad=0,T=NaN,B=NaN,boxes=0;
 for(let i=0;i<n;i++){let bs=-1;for(let k=i;k>=0;k--)if(cond[k]){bs=i-k;break;}
   if(i>=P&&bs===P-2&&hi(i,P-2)<hi(i-1,P-1)){let nh=NaN;for(let k=i;k>=0;k--)if(cond[k]){nh=h[k];break;}T=nh;B=lo(i,P);boxes++;}
   if(!(Object.is(T,I.top[i])||T===I.top[i])||!(Object.is(B,I.bot[i])||B===I.bot[i]))bad++;}
 ok("Darvas box top / bottom = plain re-calculation",bad===0,`${boxes} boxes`);
 let bad2=0;for(let i=0;i<n;i++)if(Number.isFinite(I.top[i])&&I.top[i]<I.bot[i])bad2++;ok("Box top is never below the box bottom",bad2===0);}

// 2) every signal is the first close beyond the box
{let bad=0,n=0;for(let i=10;i<cs.length;i++){const z=dvEval(I,i);if(!z.side)continue;n++;const c=cs[i].c,p=cs[i-1].c,T=I.top[i],B=I.bot[i];
  if(z.side==="CALL"&&!(c>T&&p<=T))bad++;if(z.side==="PUT"&&!(c<B&&p>=B))bad++;}
 let miss=0;for(let i=10;i<cs.length;i++){const T=I.top[i],B=I.bot[i];if(!Number.isFinite(T))continue;const up=cs[i].c>T&&cs[i-1].c<=T,dn=cs[i].c<B&&cs[i-1].c>=B;if((up||dn)&&!dvEval(I,i).side)miss++;}
 ok("Every signal = first close above the top (CALL) / below the bottom (PUT)",bad===0,`${n} signals`);ok("No breakout is missed",miss===0);}

// 3) no look-ahead: data cut at i gives the same box and the same decision
{let bad=0,n=0;for(let i=30;i<cs.length;i+=11){const Ic=dvInd(cs.slice(0,i+1));n++;if(dvEval(Ic,i).side!==dvEval(I,i).side||!(Ic.top[i]===I.top[i]||Number.isNaN(Ic.top[i])&&Number.isNaN(I.top[i])))bad++;}
 ok("No look-ahead: data cut at i gives the same box and decision",bad===0,`${n} cut points`);}

// 4) random prices: about 50%
{const big=walk(150000,0.0004),B=dvBacktest({R:big},{payout:0.85,hold:1}),n=B.all.wins+B.all.losses,se=Math.sqrt(0.25/n);
 ok("Random prices: win rate close to 50%",Math.abs(B.all.winPct-0.5)<4*se+0.005,`${(B.all.winPct*100).toFixed(2)}% of ${n}`);}

// 5) backtest grading: entry = next candle open, exit = its close (1 min), tie = D
{const B=dvBacktest({P:cs},{payout:0.85,hold:1});let bad=0;
 for(const x of B.trades){const i=cs.findIndex(k=>k.t===x.t),e=cs[i+1].o,ex=cs[i+1].c;if(x.entry!==e||x.exit!==ex||x.res!==(ex===e?"D":((ex>e)===(x.side==="CALL")?"W":"L")))bad++;}
 ok("Backtest: entry = next candle open, exit = its close",bad===0,`${B.trades.length} trades`);
 ok("Backtest: profit = wins x payout - losses",Math.abs(B.all.pl-(B.all.wins*0.85-B.all.losses))<1e-9);}
console.log(`\n${pass} passed, ${fail} failed`);process.exit(fail?1:0);
