// Checks of the "Best strategy right now" ranking (bnRegime / bnRank), the same functions the app runs.
// Run:  node live/tests/best_now_test.js
const fs=require("fs"),path=require("path"),HTML=path.join(__dirname,"..","web","index.html");
const core=fs.readFileSync(HTML,"utf8").match(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/)[1];
const {bnRegime,bnRank,bnLabelAt,bnSameTime,bnRate,BN}=new Function(core+"\nreturn {bnRegime,bnRank,bnLabelAt,bnSameTime,bnRate,BN};")();
let pass=0,fail=0;const ok=(name,cond,extra)=>{if(cond){pass++;console.log("PASS",name,extra||"");}else{fail++;console.log("FAIL",name,extra||"");}};
const M=60000,H=3600e3,T0=Date.UTC(2026,0,5,0,0);
const rnd=(seed=>()=>((seed=(seed*16807)%2147483647)/2147483647))(5);

// 1) candle setup measurements
{const cs=[];let p=1;for(let i=0;i<3000;i++){const o=p;const trend=Math.floor(i/500)%2===0;p=o+(trend?0.0002:0)+(rnd()-0.5)*(i%1000<500?0.0004:0.0016);cs.push({t:T0+i*M,o,c:p,h:Math.max(o,p)+0.00005,l:Math.min(o,p)-0.00005});}
 const R=bnRegime(cs);
 let bad=0;for(let i=40;i<cs.length;i+=37){let s=0;for(let k=i-29;k<=i;k++)s+=Math.abs(cs[k].c-cs[k-1].c);if(Math.abs(R.er[i]-Math.abs(cs[i].c-cs[i-30].c)/s)>1e-12)bad++;
   let a=0;for(let k=i-13;k<=i;k++)a+=Math.max(cs[k].h,cs[k-1].c)-Math.min(cs[k].l,cs[k-1].c);if(Math.abs(R.vol[i]-a/14/cs[i].c)>1e-15)bad++;}
 ok("Trend efficiency (30 closes) and volatility (ATR 14 / price) match a plain re-calculation",bad===0);
 ok("Not enough candles -> no setup label",R.lab(5)===null&&R.lab(40)!==null);
 const lbl=R.lab(R.n-1);ok("Labels are 'trending|ranging · high|low volatility'",/^(trending|ranging) · (high|low) volatility$/.test(lbl),lbl);
 ok("Setup at time T uses only candles CLOSED by T",bnLabelAt(R,cs[100].t+M)===R.lab(100)&&bnLabelAt(R,cs[100].t+M-1)===R.lab(99));}

// 2) time of day window (UAE, +-60 min, across midnight)
ok("Same time of day: 30 min apart on another day",bnSameTime(T0+10*H,T0+3*24*H+10.5*H));
ok("Not the same time of day: 2 hours apart",!bnSameTime(T0+10*H,T0+24*H+12*H));
ok("Window works across midnight UAE",bnSameTime(Date.UTC(2026,0,5,19,40),Date.UTC(2026,0,6,20,20)));   // 23:40 vs 00:20 UAE

// 3) ranking
{const cs=[];let p=1;for(let i=0;i<20000;i++){const o=p;p=o+(rnd()-0.5)*0.0005;cs.push({t:T0+i*M,o,c:p,h:Math.max(o,p)+0.00003,l:Math.min(o,p)-0.00003});}
 const R=bnRegime(cs),now=cs[cs.length-1].t+M+1000,cur=R.lab(R.n-1);
 // strategy A wins 75% at this time of day, 40% otherwise; strategy B 55% everywhere; C 3/3 lucky only
 const mk=(f)=>{const tr=[];for(let i=100;i<cs.length;i+=37){const at=cs[i].t+M;tr.push({at,res:rnd()<f(at,i)?"W":"L"});}return tr;};
 const A=mk(at=>bnSameTime(at,now)?0.75:0.52),B=mk(()=>0.55),C=[{at:now-24*H,res:"W"},{at:now-48*H,res:"W"},{at:now-72*H,res:"W"}];
 const D=mk((at)=>bnLabelAt(R,at)===cur?0.72:0.52);
 const rank=bnRank([{name:"A",pair:"X",trades:A},{name:"B",pair:"X",trades:B},{name:"C",pair:"X",trades:C},{name:"D",pair:"X",trades:D}],{X:R},now,0.85);
 console.log("   ",rank.map(x=>`${x.name}: win probability now ${(x.score*100).toFixed(1)} · time ${x.time.w}/${x.time.n} · setup ${x.cond.w}/${x.cond.n} · 24 h ${x.recent.w}/${x.recent.n} · all ${x.all.w}/${x.all.n}`).join("\n    "));
 ok("Strategies that win at this time / in this setup rank above a flat 55% one",rank.findIndex(x=>x.name==="A")<rank.findIndex(x=>x.name==="B")&&rank.findIndex(x=>x.name==="D")<rank.findIndex(x=>x.name==="B"));
 ok("A lucky 3 of 3 does not come first",rank[0].name!=="C"&&rank.find(x=>x.name==="C").score<0.65);
 const a=rank.find(x=>x.name==="A");let tw=0,tn=0;for(const x of A)if(bnSameTime(x.at,now)&&x.res!=="D"){tn++;if(x.res==="W")tw++;}
 ok("'This time of day' counts exactly the signals within 1 hour of now's time of day",a.time.n===tn&&a.time.w===tw,`(${tw}/${tn})`);
 let rw=0,rn=0;for(const x of A)if(x.at<now&&x.at>=now-24*H&&x.res!=="D"){rn++;if(x.res==="W")rw++;}
 ok("'Last 24 h' counts exactly the signals of the last 24 hours",a.recent.n===rn&&a.recent.w===rw,`(${rw}/${rn})`);
 ok("Win probability now = average of the three win rates pulled toward 50% by 10 + 10",Math.abs(a.score-((a.time.w+10)/(a.time.n+20)+(a.cond.w+10)/(a.cond.n+20)+(a.recent.w+10)/(a.recent.n+20))/3)<1e-12);
 ok("The list is sorted by win probability now, best first",rank.every((x,i)=>i===0||rank[i-1].score>=x.score));
 // recent form: same overall record, but one has been winning in the last 24 hours
 const E=mk(at=>at>=now-24*H?0.8:0.5),F=mk(at=>at>=now-24*H?0.35:0.53);
 const r2=bnRank([{name:"F",pair:"X",trades:F},{name:"E",pair:"X",trades:E}],{X:R},now,0.85);
 ok("A strategy in good recent form ranks above one that has been losing in the last 24 hours",r2[0].name==="E"&&r2[0].recent.pct>r2[1].recent.pct);
 ok("Break-even and the 'above' flag use the payout",Math.abs(a.be-1/1.85)<1e-12&&a.above===(a.score>a.be));
 const none=bnRank([{name:"B",pair:"X",trades:mk(()=>0.45)}],{X:R},now,0.85);ok("A losing strategy is not marked above break-even",!none[0].above&&!none[0].proven);}

console.log(`\n${pass} passed, ${fail} failed`);process.exit(fail?1:0);
