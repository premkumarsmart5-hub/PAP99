// Validation of the All strategies scanner's best-expiry choice (the exact functions the app and the watcher run).
// Run:  node live/tests/all_strategies_test.js
const fs=require("fs"),path=require("path"),HTML=path.join(__dirname,"..","web","index.html");
const core=fs.readFileSync(HTML,"utf8").match(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/)[1];
const {asStats,asPickBest,wilsonLow}=new Function(core+"\nreturn {asStats,asPickBest,wilsonLow};")();
let pass=0,fail=0;const ok=(name,cond,extra)=>{if(cond){pass++;console.log("PASS",name,extra||"");}else{fail++;console.log("FAIL",name,extra||"");}};
const tr=(w,l,d)=>[...Array(w)].map(()=>({res:"W"})).concat([...Array(l)].map(()=>({res:"L"})),[...Array(d||0)].map(()=>({res:"D"})));
{const s=asStats(tr(30,20,5));ok("Stats: draws are not counted, worst-case = Wilson lower bound",s.n===50&&s.w===30&&s.wr===0.6&&s.low===wilsonLow(30,50,1.28)&&s.low<0.6);}
{const b=asPickBest({1:asStats(tr(9,1)),3:asStats(tr(60,40)),5:asStats(tr(130,70))},20);
 ok("Best expiry = best worst-case win rate among expiries with enough results (a 9/10 lucky streak is ignored)",b.exp===5&&b.n===200,`picked ${b.exp} min`);}
{const b=asPickBest({2:asStats(tr(14,6)),5:asStats(tr(140,60))},20);ok("More results beat a slightly higher but uncertain win rate",b.exp===5);}
ok("No expiry with enough results: nothing picked",asPickBest({1:asStats(tr(10,2)),5:asStats(tr(5,5))},20)===null);
console.log(`\n${pass} passed, ${fail} failed`);process.exit(fail?1:0);
