// Validation of the Alligator + RSI 50 strategy (the exact functions the app and the watcher run).
// Checks: same signals as the tested Python reference code, no look-ahead, one signal per cross, ~50% on random prices,
// and the backtest grading. Run:  node live/tests/alligator_rsi_test.js
const fs=require("fs"),path=require("path"),cp=require("child_process"),os=require("os"),HTML=path.join(__dirname,"..","web","index.html");
const core=fs.readFileSync(HTML,"utf8").match(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/)[1];
const {alInd,alEval,alBacktest,alSmma,alRsi,AL}=new Function(core+"\nreturn {alInd,alEval,alBacktest,alSmma,alRsi,AL};")();
let pass=0,fail=0;const ok=(name,cond,extra)=>{if(cond){pass++;console.log("PASS",name,extra||"");}else{fail++;console.log("FAIL",name,extra||"");}};
const T0=Date.UTC(2026,0,5,0,0),TF=30000;
const rnd=(seed=>()=>((seed=(seed*16807)%2147483647)/2147483647))(11);
function walk(n,start,vol){let p=start;const cs=[];for(let i=0;i<n;i++){const o=p;p=o+(rnd()-0.5)*vol;cs.push({t:T0+i*TF,o,c:p,h:Math.max(o,p)+rnd()*vol*0.2,l:Math.min(o,p)-rnd()*vol*0.2});}return cs;}
const sigOf=cs=>{const I=alInd(cs);return cs.map((_,i)=>{const e=alEval(I,i);return e.side==="CALL"?1:e.side==="PUT"?-1:0;});};

// 1) same signals, RSI and gap as the Python reference (the numpy code from the strategy prompt, and the plain-Python tool)
const cs=walk(6000,1.1,0.0004),sig=sigOf(cs),I=alInd(cs);
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),"al-"));fs.writeFileSync(path.join(tmp,"c.json"),JSON.stringify(cs.map(x=>x.c)));
const py=`
import json,sys
sys.path.insert(0,${JSON.stringify(path.join(__dirname,"..","tools"))})
import alligator_backtest as T
c=json.load(open(${JSON.stringify(path.join(tmp,"c.json"))}))
out={"plain":T.alligator_rsi(c),"after":T.alligator_rsi(c,after=2)[0]}
try:
    import numpy as np
    def smma(x, n):
        x = np.asarray(x, float); out = np.full(len(x), np.nan)
        if len(x) < n: return out
        out[n - 1] = x[:n].mean()
        for i in range(n, len(x)):
            out[i] = (out[i - 1] * (n - 1) + x[i]) / n
        return out
    def rsi_wilder(c, n=10):
        c = np.asarray(c, float); d = np.diff(c, prepend=c[0])
        up, dn = smma(np.clip(d, 0, None)[1:], n), smma(np.clip(-d, 0, None)[1:], n)
        r = np.where(up + dn == 0, 50.0, 100 * up / np.where(up + dn == 0, 1, up + dn))
        return np.r_[np.nan, r]
    def alligator_rsi(close, lips_n=3, jaws_n=10, lips_shift=1, jaws_shift=5, rsi_n=10, rsi_window=5):
        c = np.asarray(close, float); n = len(c)
        lips, jaws, rsi = smma(c, lips_n), smma(c, jaws_n), rsi_wilder(c, rsi_n)
        k = jaws_shift - lips_shift
        gap = np.full(n, np.nan); gap[k:] = lips[k:] - jaws[:-k]
        sig = np.zeros(n, int)
        for i in range(1, n):
            w = rsi[max(0, i - rsi_window):i + 1]
            if np.isnan(gap[i - 1]) or np.isnan(w).any(): continue
            if gap[i - 1] <= 0 < gap[i] and rsi[i] > 50 and w.min() <= 50: sig[i] = 1
            if gap[i - 1] >= 0 > gap[i] and rsi[i] < 50 and w.max() >= 50: sig[i] = -1
        return sig, gap, rsi
    s,g,r=alligator_rsi(c)
    out["numpy"]=[s.tolist(),[None if x!=x else x for x in g.tolist()],[None if x!=x else x for x in r.tolist()]]
except ImportError:
    pass
out["plain"]=[out["plain"][0],[None if x!=x else x for x in out["plain"][1]],[None if x!=x else x for x in out["plain"][2]]]
print(json.dumps(out))`;
let R=null;try{R=JSON.parse(cp.execFileSync("python3",["-I","-c",py],{encoding:"utf8",maxBuffer:64e6}));}catch(e){console.log("python3 not available:",e.message);}
const near=(a,b)=>(a==null&&!Number.isFinite(b))||(a!=null&&Math.abs(a-b)<=1e-9*Math.max(1,Math.abs(a)));
for(const k of ["plain","numpy"]){if(!R||!R[k]){console.log("SKIP",k,"reference (not installed)");continue;}
  const [s,g,r]=R[k];
  ok(`signals = ${k} Python reference`,s.length===sig.length&&s.every((v,i)=>v===sig[i]),`${sig.filter(Boolean).length} signals on ${cs.length} candles`);
  ok(`gap (lips - shifted jaws) = ${k} reference`,g.every((v,i)=>near(v,I.gap[i])));
  ok(`RSI 10 = ${k} reference`,r.every((v,i)=>near(v,I.rsi[i])));}

// 2) no look-ahead: the decision at candle i from data cut at i = the decision from the full data
{let bad=0,n=0;for(let i=20;i<cs.length;i+=7){const cut=sigOf(cs.slice(0,i+1));n++;if(cut[i]!==sig[i])bad++;}
 ok("No look-ahead: data cut at i gives the same signal at i",bad===0,`${n} cut points`);}

// 3) one signal per cross: every signal is on a cross candle, and two signals in the same direction always have an opposite cross between them
{let bad=0;for(let i=1;i<cs.length;i++){if(!sig[i])continue;const d=sig[i];if(!(d>0?I.gap[i-1]<=0&&I.gap[i]>0:I.gap[i-1]>=0&&I.gap[i]<0))bad++;}
 let rep=0,last=0;for(let i=1;i<cs.length;i++){if(I.gap[i-1]>0&&I.gap[i]<=0)last=last===1?0:last;if(I.gap[i-1]<0&&I.gap[i]>=0)last=last===-1?0:last;
   if(sig[i]){if(sig[i]===last)rep++;last=sig[i];}}
 ok("One signal per cross (never repeated on the following candles)",bad===0&&rep===0,`${bad} off-cross, ${rep} repeats`);
 let both=0;for(let i=1;i<cs.length;i++)if(sig[i]&&sig[i-1]&&sig[i]===sig[i-1])both++;ok("No signal on two candles in a row in the same direction",both===0);}

// 4) rules: every CALL has RSI > 50 and an RSI value <= 50 within the last 5 candles (mirror for PUT)
{let bad=0;for(let i=1;i<cs.length;i++){if(!sig[i])continue;const w=I.rsi.slice(Math.max(0,i-5),i+1);
   if(sig[i]>0&&!(I.rsi[i]>50&&Math.min(...w)<=50))bad++;if(sig[i]<0&&!(I.rsi[i]<50&&Math.max(...w)>=50))bad++;}ok("RSI 50 rules hold on every signal",bad===0);}

// 5) random prices: about 50% wins (a clearly higher rate would mean a bug such as look-ahead)
{const big=walk(200000,1.1,0.0004),B=alBacktest({R:big},{payout:0.85,hold:2,tf:TF}),n=B.all.wins+B.all.losses,wr=B.all.winPct,se=Math.sqrt(0.25/n);
 ok("Random prices: win rate close to 50%",Math.abs(wr-0.5)<4*se+0.005,`${(wr*100).toFixed(2)}% of ${n} (±${(4*se*100).toFixed(2)}%)`);
 ok("Random prices: first and second half both near 50%",[B.first,B.second].every(h=>Math.abs(h.winPct-0.5)<0.03),`${(B.first.winPct*100).toFixed(1)}% / ${(B.second.winPct*100).toFixed(1)}%`);}

// 6) backtest grading: entry = open of the next candle, exit = close 2 candles after the signal, equal = tie, gaps skipped
{const B=alBacktest({P:cs},{payout:0.85,hold:2,tf:TF});let bad=0;
 for(const x of B.trades){const i=cs.findIndex(c=>c.t===x.t);const e=cs[i+1].o,ex=cs[i+2].c;if(x.entry!==e||x.exit!==ex||x.res!==(ex===e?"D":((ex>e)===(x.side==="CALL")?"W":"L")))bad++;}
 ok("Backtest: entry = next open, exit = close 2 candles later",bad===0&&B.trades.length===sig.filter((v,i)=>v&&i+2<cs.length).length,`${B.trades.length} trades`);
 ok("Backtest: profit = wins x payout - losses",Math.abs(B.all.pl-(B.all.wins*0.85-B.all.losses))<1e-9);
 const g=cs.slice();const si=sig.findIndex((v,i)=>v&&i>100&&i+2<cs.length);g.splice(si+2,1);const B2=alBacktest({P:g},{payout:0.85,hold:2,tf:TF});
 ok("Backtest: a missing candle makes the trade ungraded",B2.gapSkip>=1);
 const tie=cs.map(x=>Object.assign({},x));const ti=sig.findIndex((v,i)=>v&&i>100&&i+2<cs.length);tie[ti+2].c=tie[ti+1].o;
 const B3=alBacktest({P:tie},{payout:0.85,hold:2,tf:TF}),tt=B3.trades.find(x=>x.t===tie[ti].t);ok("Backtest: equal price counts as a tie",tt&&tt.res==="D");}

// 7) the plain-Python command-line backtest runs on a CSV
if(R){const f=path.join(tmp,"c.csv");fs.writeFileSync(f,"time,open,high,low,close\n"+cs.map(x=>[x.t/1000,x.o,x.h,x.l,x.c].join(",")).join("\n"));
  const out=cp.execFileSync("python3",["-I",path.join(__dirname,"..","tools","alligator_backtest.py"),f,"--strategy","alligator","--hold","2","--payout","0.85"],{encoding:"utf8"});
  const B=alBacktest({P:cs},{payout:0.85,hold:2,tf:TF}),m=out.match(/All\s*: (\d+) signals · (\d+) wins · (\d+) losses · (\d+) ties/);
  ok("CSV backtest tool = app backtest",m&&+m[1]===B.all.trades&&+m[2]===B.all.wins&&+m[3]===B.all.losses&&+m[4]===B.all.draws,out.split("\n")[1]);
  ok("CSV backtest tool prints both halves, break-even and the under-300 warning",/First half/.test(out)&&/Second half/.test(out)&&/break-even 54\.1%/.test(out)&&(B.all.trades>=300||/WARNING/.test(out)));}
// 8) optional RSI AFTER (after = 2): only adds signals, rules checked independently, one per cross, no look-ahead
{const J=cs.map((_,i)=>alEval(I,i,2)),s2=J.map(e=>e.side==="CALL"?1:e.side==="PUT"?-1:0),add=J.filter(e=>e.after);
 ok("RSI AFTER off by default: no after signals",cs.every((_,i)=>alEval(I,i).after===0));
 ok("RSI AFTER only adds: every original signal is unchanged",sig.every((v,i)=>!v||(s2[i]===v&&J[i].after===0))&&s2.every((v,i)=>v===sig[i]||J[i].after>0),`${add.length} extra signals`);
 let bad=0;for(const e of add){const i=e.i,k=e.after,d=e.side==="CALL"?1:-1;let good=(k===1||k===2)&&d*I.gap[i-k-1]<=0&&d*(I.rsi[i]-50)>0;
   for(let j=i-k;j<=i;j++)good=good&&d*I.gap[j]>0;for(let j=i-k;j<i;j++)good=good&&d*(I.rsi[j]-50)<=0;if(!good)bad++;}
 ok("RSI AFTER: lines crossed 1-2 candles earlier and stayed, RSI crosses 50 now",bad===0&&add.some(e=>e.after===1)&&add.some(e=>e.after===2));
 let rep=0,last=0;for(let i=1;i<cs.length;i++){if((I.gap[i-1]>0)!==(I.gap[i]>0))last=0;if(s2[i]){if(last)rep++;last=1;}}ok("RSI AFTER: at most one signal per cross",rep===0);
 if(R)ok("RSI AFTER = plain Python tool",R.after.every((v,i)=>v===s2[i]));
 let la=0;for(let i=20;i<cs.length;i+=7){const X=alInd(cs.slice(0,i+1)),e=alEval(X,i,2);if(e.side!==J[i].side||e.after!==J[i].after)la++;}ok("RSI AFTER: no look-ahead",la===0);
 const big=walk(200000,1.1,0.0004),A=alBacktest({R:big},{payout:0.85,hold:2,tf:TF}),B=alBacktest({R:big},{payout:0.85,hold:2,tf:TF,after:2}),x=B.sum(B.trades.filter(t=>t.after)),n=x.wins+x.losses,se=Math.sqrt(0.25/n);
 ok("RSI AFTER: random prices give about 50%",Math.abs(x.winPct-0.5)<4*se+0.005,`${(x.winPct*100).toFixed(2)}% of ${n}`);
 ok("Backtest comparison: the original rows equal the original backtest",JSON.stringify(B.sum(B.trades.filter(t=>!t.after)))===JSON.stringify(A.all));}
fs.rmSync(tmp,{recursive:true,force:true});
console.log(`\n${pass} passed, ${fail} failed`);process.exit(fail?1:0);
