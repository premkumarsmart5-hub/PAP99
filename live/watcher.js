#!/usr/bin/env node
/* Premamulu Live - background watcher (runs inside Termux, 24/7).
 *
 * Runs the SAME code as the app (web/index.html): every strategy, the AI models, the four agents and
 * the learning system, on every candle close, with no screen. It sends phone notifications for
 * approved signals and for their WIN / LOSS result at expiry (checked from the real candle close).
 *
 * Started automatically by server.py. Needs: pkg install nodejs termux-api  (+ the Termux:API app).
 * It only reads candles from the local server; it cannot place trades.
 */
"use strict";
const fs = require("fs"), path = require("path"), vm = require("vm"), { execFile } = require("child_process");

const HERE = __dirname;
const PORT = +(process.argv[process.argv.indexOf("--port") + 1] || process.env.PORT || 8080);
const BASE = `http://127.0.0.1:${PORT}/`;
const STATE = path.join(HERE, "watch_state.json");
const log = (...a) => console.log(new Date().toTimeString().slice(0, 8), "[watcher]", ...a);

/* ---------- phone notifications (termux-notification), printed when not available ---------- */
let notifyId = 100;
function notify(title, content, opts = {}) {
  // the app's notification switch: when OFF, analysis and learning continue but nothing pops up
  let on = true; try { on = vm.runInThisContext("S.notify!==false"); } catch (e) {}
  if (!on && !opts.force) { log("(notifications OFF) " + title); return; }
  log("NOTIFY:", title, "|", content.replace(/\n/g, " | "));
  const args = ["--id", String(opts.id || ++notifyId), "--title", title, "--content", content,
    "--priority", "high", "--group", "premamulu", "--action", `termux-open-url http://localhost:${PORT}`,
    "--button1", "Open app", "--button1-action", `termux-open-url http://localhost:${PORT}`];
  if (opts.alert) args.push("--vibrate", "400,200,400", "--sound", "--led-color", opts.color || "00ff00");
  execFile("termux-notification", args, err => { if (err && err.code === "ENOENT" && !notify.warned) { notify.warned = true; log("termux-notification missing: install termux-api"); } });
}

/* ---------- minimal browser stand-ins so the app code runs headless ---------- */
const store = (() => { try { return JSON.parse(fs.readFileSync(STATE, "utf8")); } catch (e) { return {}; } })();
let saveTimer = null;
const persist = () => { clearTimeout(saveTimer); saveTimer = setTimeout(() => { try { fs.writeFileSync(STATE, JSON.stringify(store)); } catch (e) {} }, 500); };
const localStorage = {
  getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); persist(); },
  removeItem: k => { delete store[k]; persist(); }, clear: () => { for (const k in store) delete store[k]; persist(); },
  get length() { return Object.keys(store).length; }
};
const sess = {}; const sessionStorage = { getItem: k => (k in sess ? sess[k] : null), setItem: (k, v) => { sess[k] = String(v); }, removeItem: k => { delete sess[k]; }, clear() {} };

function makeEl(id) {
  const el = {
    id, innerHTML: "", textContent: "", value: "", checked: false, disabled: false, open: false, style: {}, dataset: {}, isConnected: false, type: "",
    classList: { _s: new Set(), add(c) { this._s.add(c); }, remove(c) { this._s.delete(c); }, toggle(c, f) { (f === undefined ? !this._s.has(c) : f) ? this._s.add(c) : this._s.delete(c); }, contains(c) { return this._s.has(c); } },
    querySelector: () => null, querySelectorAll: () => [], closest: () => null, appendChild: () => {}, remove: () => {},
    setAttribute: () => {}, getAttribute: () => null, addEventListener: () => {}, getBoundingClientRect: () => ({ top: 0, left: 0, width: 0, height: 0 }),
    animate: () => ({}), getContext: () => null, screenshot: () => {}, focus: () => {}, click: () => {}
  };
  return el;
}
const els = {};
const document = {
  getElementById: id => (id === "scCv" ? null : (els[id] || (els[id] = makeEl(id)))),
  querySelector: () => null, querySelectorAll: () => [], createElement: () => makeEl(""), addEventListener: () => {},
  visibilityState: "visible", hidden: false, body: makeEl("body")
};
const g = globalThis;
const stand = {
  window: g, self: g, document, localStorage, sessionStorage,
  location: { protocol: "http:", origin: BASE.slice(0, -1), href: BASE },
  navigator: { wakeLock: { request: async () => ({ release() {} }) } },
  matchMedia: () => ({ matches: true }), requestAnimationFrame: () => 0, cancelAnimationFrame: () => {},
  alert: m => log("alert:", m), confirm: () => false
};
// newer Node has some of these built in (read-only getters), so define them explicitly
for (const [k, v] of Object.entries(stand)) {
  try { Object.defineProperty(g, k, { value: v, writable: true, configurable: true }); } catch (e) { try { g[k] = v; } catch (e2) {} }
}
const realFetch = g.fetch;
g.fetch = (u, o) => realFetch(/^https?:/.test(u) ? u : BASE + String(u).replace(/^\.?\//, ""), o);

/* UAE time formatting even if this Node build has no time-zone data (UAE is UTC+4, no daylight saving) */
try { new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Dubai" }).format(0); } catch (e) {
  const Real = Intl.DateTimeFormat;
  Intl.DateTimeFormat = function (loc, o = {}) { const z = Object.assign({}, o); delete z.timeZone; const f = new Real(loc, Object.assign(z, { timeZone: "UTC" })); return { format: t => f.format(+t + 4 * 3600e3) }; };
}

/* ---------- load the app ---------- */
g.__watcher = true;   // the app code knows it runs here: this watcher chooses (Auto mode) and the app only shows it
const html = fs.readFileSync(path.join(HERE, "web", "index.html"), "utf8");
const scripts = [...html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)].map(m => m[1]);
if (scripts.length < 2) { log("could not read web/index.html"); process.exit(1); }
els.core = makeEl("core"); els.core.textContent = scripts[0];
for (const [i, s] of scripts.entries()) vm.runInThisContext(s, { filename: `index.html#script${i}` });

/* ---------- hooks: notifications for signals and results, settings from the app ---------- */
g.__notify = notify; g.__log = log; g.__lastCycle = 0;
// report signals and results to the server, so the app shows exactly what the notifications said
g.__post2 = (path, o) => realFetch(BASE + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(o) }).catch(() => {});
g.__post = o => realFetch(BASE + "api/signals", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(o) }).catch(() => {}); g.__hour = { candles: 0, signals: 0, wins: 0, losses: 0 };
vm.runInThisContext(`
  (function(){
    const fmtP=(p,v)=>(+v).toFixed(dp(v));
    // 1) every approved signal -> alert notification
    const open0=AnalystAgent.open.bind(AnalystAgent);
    AnalystAgent.open=function(pair,side,closeT,entry,stats,mode){
      const had=this.paper.length;open0(pair,side,closeT,entry,stats,mode);if(this.paper.length===had)return;
      const rec=this.paper[this.paper.length-1];
      if(rec.mode==="wm"){const z=rec.wm||{},exp=closeT+120000,until=closeT+WIN[S.exp]*1000,call=side==="CALL",f0=v=>Number.isFinite(v)?v.toFixed(0):"-";__hour.signals++;
        __notify((call?"🟢 BUY ▲ ":"🔴 SELL ▼ ")+pair+" · 2 min · EMA 95 + MACD + Woodies CCI",
          "Enter at the START of this 1-minute candle ("+uS(closeT)+" UAE): tap "+(call?"HIGHER (CALL)":"LOWER (PUT)")+", expiry 2 min → "+uM(exp)+" UAE (enter before "+uS(until)+")\\n"+
          "Price crossed "+(call?"above":"below")+" EMA 95 · MACD "+(call?"up":"down")+" · Woodies CCI Turbo "+f0(z.turbo)+", CCI "+f0(z.cci),
          {alert:true,color:call?"00ff00":"ff0000",id:7500+(closeT/60000)%500});
        __post({id:pair+"|"+closeT+"|"+S.exp,pair,side,label:call?"BUY":"SELL",mode:"wm",exp:S.exp,closeT,expiryAt:exp,until,entry,conf:null,info:"Turbo "+f0(z.turbo)+" · CCI "+f0(z.cci)});return;}
      if(rec.mode==="fr"){const z=rec.fr||{},exp=closeT+60000,until=closeT+WIN[S.exp]*1000,call=side==="CALL";__hour.signals++;
        __notify((call?"🟢 BUY ▲ ":"🔴 SELL ▼ ")+pair+" · 1 min · Fractal + RSI 50 · "+(z.k===1?"NEW CYCLE":"cycle trade "+z.k),
          "Enter at the START of this 1-minute candle ("+uS(closeT)+" UAE): tap "+(call?"HIGHER (CALL)":"LOWER (PUT)")+", expiry 1 min → "+uM(exp)+" UAE (enter before "+uS(until)+")\\n"+
          (z.k===1?(call?"Green":"Red")+" fractal + RSI 5 crossed "+(call?"above":"below")+" 50 ("+(Number.isFinite(z.rsi)?z.rsi.toFixed(1):"-")+")":"The cycle continues: the "+(call?"green":"red")+" fractal is still the newest · RSI "+(Number.isFinite(z.rsi)?z.rsi.toFixed(1):"-")),
          {alert:true,color:call?"00ff00":"ff0000",id:7000+(closeT/60000)%1000});
        __post({id:pair+"|"+closeT+"|"+S.exp,pair,side,label:call?"BUY":"SELL",mode:"fr",exp:S.exp,closeT,expiryAt:exp,until,entry,conf:null,info:(z.k===1?"new cycle":"cycle trade "+z.k)+" · RSI "+(Number.isFinite(z.rsi)?z.rsi.toFixed(1):"-")});return;}
      if(rec.mode==="ag"||rec.mode==="age"){const z=rec.ag||{},early=rec.mode==="age",exp=closeT+S.exp*60000,until=closeT+WIN[S.exp]*1000,call=side==="CALL";
        if(z.paused){__log("Alligator + RSI 50 "+(early?"EARLY ":"")+pair+" "+side+" recorded without an alert: PAUSED - below break-even");return;}
        __hour.signals++;
        __notify((early?"⚠ EARLY ":"")+(call?"🟢 CALL ▲ ":"🔴 PUT ▼ ")+pair+" · "+expLbl(S.exp)+" · Alligator + RSI 50"+(early?" · may disappear":""),
          "Enter at the START of the next "+S.ag.tfSec+"-second candle ("+uS(closeT)+" UAE): tap "+(call?"HIGHER (CALL)":"LOWER (PUT)")+", expiry "+expLbl(S.exp)+" → "+uS(exp)+" UAE (enter before "+uS(until)+")\\n"+
          "Lips "+fmtP(pair,z.lips)+(call?" crossed above":" crossed below")+" jaws "+fmtP(pair,z.jaws)+" · RSI "+(Number.isFinite(z.rsi)?z.rsi.toFixed(1):"-")+(call?" above":" below")+" 50, crossed 50 within the last 5 candles"+
          (early?"\\nEARLY: checked on the candle still forming. It may disappear when the candle closes.":""),
          {alert:true,color:early?"ffa500":call?"00ff00":"ff0000",id:7000+Math.floor(closeT/30000)%1000});
        __post({id:pair+"|"+closeT+"|"+S.exp+(early?"|e":""),pair,side,label:side,mode:rec.mode,exp:S.exp,closeT,expiryAt:exp,until,entry,conf:null,
          info:(early?"EARLY · ":"")+"lips "+fmtP(pair,z.lips)+" · jaws "+fmtP(pair,z.jaws)+" · RSI "+(Number.isFinite(z.rsi)?z.rsi.toFixed(1):"-")});return;}
      __hour.signals++;
      const v=verdict(pair),exp=closeT+S.exp*60000,until=closeT+WIN[S.exp]*1000,call=side==="CALL";
      const tfm_=S.mkt==="tf",tv=tfm_&&state[pair]&&state[pair].tfv,egm=S.mkt==="eg",ev=S.mkt==="eg"&&state[pair]&&state[pair].eg,av=S.mkt==="as"&&state[pair]&&state[pair].as&&state[pair].as.snap,zzm=tfm_||egm,rsm=S.mkt==="rs",rv=rsm&&state[pair]&&state[pair].rs,bbm=S.mkt==="bb"||rsm,bv=S.mkt==="bb"&&state[pair]&&state[pair].bb;
      if(av){__notify((call?"🟢 CALL ▲ ":"🔴 PUT ▼ ")+pair+" · "+expLbl(S.exp)+" · "+av.name+" (All strategies)",
          "Enter at the START of the next 1-minute candle ("+uS(closeT)+" UAE): tap "+(call?"HIGHER (CALL)":"LOWER (PUT)")+", expiry "+expLbl(S.exp)+" → "+uM(exp)+" UAE (enter before "+uS(until)+")\\n"+
          "Backtest on this pair at "+expLbl(S.exp)+": "+pct(av.wr)+" of "+av.n+" (break-even "+pct(1/(1+S.payout/100))+")"+(av.agree.length?"\\nAlso agrees: "+av.agree.map(s=>ASD[s].name).join(", "):"")+(av.info?"\\n"+av.info:""),
          {alert:true,color:call?"00ff00":"ff0000",id:7000+(closeT/60000)%1000});
        __post({id:pair+"|"+closeT+"|"+S.exp,pair,side,label:side,mode:S.mkt,exp:S.exp,closeT,expiryAt:exp,until,entry,conf:Math.round(av.wr*100),info:av.name+" · backtest "+pct(av.wr)+" of "+av.n+(av.info?" · "+av.info:"")});return;}
      __notify((zzm?(call?"🟢 HIGHER ▲ ":"🔴 LOWER ▼ "):(call?"🟢 CALL ▲ ":"🔴 PUT ▼ "))+pair+" · "+expLbl(S.exp)+(tfm_?" · Trendline + Fib · score "+(tv?tv.score:"-"):egm?" · End Game · AI "+(ev?ev.conf:"-")+"%":rsm?" · RSI + BB snap-back":bbm?" · Bollinger + EMA 200":""),
        (egm?"Enter at the START of the next 1-minute candle ("+uS(closeT)+" UAE): tap "+(call?"HIGHER":"LOWER")+", expiry "+expLbl(S.exp)+" → "+uM(exp)+" UAE (enter before "+uS(until)+")\\n":
        bbm?"Enter at the START of the next 1-minute candle ("+uS(closeT)+" UAE): tap "+(call?"HIGHER (CALL)":"LOWER (PUT)")+", expiry 5 min → "+uM(exp)+" UAE (enter before "+uS(until)+")\\n":
        "Enter now on IQ Option: tap "+(call?"HIGHER":"LOWER")+", expiry "+(tfm_?uS(exp):uM(exp))+" UAE (enter before "+uS(until)+")\\n")+
        (bv?"EMA 200 "+fmtP(pair,bv.ema)+" · BB upper "+fmtP(pair,bv.up)+" · middle "+fmtP(pair,bv.mid)+" · lower "+fmtP(pair,bv.lo)+"\\nConfirmation candle "+uM(bv.t)+" UAE: O "+fmtP(pair,bv.open)+" C "+fmtP(pair,bv.close)+" ("+(call?"bullish, previous close below the lower band":"bearish, previous close above the upper band")+")\\n":"")+
        (rv&&rv.ext?"RSI "+rv.rsi.toFixed(1)+" · BB upper "+fmtP(pair,rv.up)+" · middle "+fmtP(pair,rv.mid)+" · lower "+fmtP(pair,rv.lo)+"\\nExtreme candle "+uM(rv.ext.t)+" UAE: RSI "+rv.ext.rsi.toFixed(1)+", close "+fmtP(pair,rv.ext.close)+" "+(call?"below the lower":"above the upper")+" band · confirmation candle "+uM(rv.t)+" UAE: O "+fmtP(pair,rv.open)+" C "+fmtP(pair,rv.close)+" ("+(call?"bullish":"bearish")+", back inside)\\n":"")+
        (tv?tv.reasons.join(" · ")+"\\n":"")+
        (ev&&ev.pat?"RSI "+ev.prsi.toFixed(1)+" → "+ev.rsi.toFixed(1)+" (back "+(call?"above "+S.eg.os:"below "+S.eg.ob)+") · "+ev.pat.name+"\\nAI confidence "+ev.conf+"% (checklist score, not a win chance): "+ev.parts.map(q=>q.k+" "+Math.round(q.pts)+"/"+q.max).join(" · ")+"\\n":"")+
        (tv||bv||rv||ev?"":"Confidence "+v.conf+"% · win analytics "+(v.win?pct(v.win):"-")+" · quality "+(v.d&&v.d.tier||"-")+"\\n")+
        (bbm||egm?"Entry reference: open of the next candle (≈ "+fmtP(pair,entry)+")":"Entry price "+fmtP(pair,entry)+(zzm?"":" · "+(v.d&&v.d.srcs||[]).slice(0,3).join(" + "))),
        {alert:true,color:call?"00ff00":"ff0000",id:7000+(closeT/60000)%1000});
      __post({id:pair+"|"+closeT+"|"+S.exp,pair,side,label:zzm?(call?"HIGHER":"LOWER"):side,mode:S.mkt,exp:S.exp,closeT,expiryAt:exp,until,entry,conf:v.conf,
        info:ev&&ev.pat?"AI "+ev.conf+"% · RSI "+ev.prsi.toFixed(1)+" → "+ev.rsi.toFixed(1)+" · "+ev.pat.name:rv?"RSI "+rv.rsi.toFixed(1)+" · BB "+fmtP(pair,rv.lo)+" / "+fmtP(pair,rv.mid)+" / "+fmtP(pair,rv.up):bv?"EMA 200 "+fmtP(pair,bv.ema)+" · BB "+fmtP(pair,bv.lo)+" / "+fmtP(pair,bv.mid)+" / "+fmtP(pair,bv.up):tv?"Score "+tv.score+"/100 · "+tv.reasons.join(" · "):(v.d&&v.d.srcs||[]).slice(0,2).join(" + ")});
    };
    // 2) WIN / LOSS at expiry from the real candle close
    const res0=AnalystAgent.resolve.bind(AnalystAgent);
    AnalystAgent.resolve=function(pair,cs,tf){
      const open=this.paper.filter(x=>!x.res);res0(pair,cs,tf);
      for(const x of open){if(!x.res||x.res==="X")continue;if(x.res==="W")__hour.wins++;else if(x.res==="L")__hour.losses++;
        const r=this.record(x.exp),win=x.res==="W";
        const sideTxt=x.mode==="tf"||x.mode==="eg"||x.mode==="cs"||x.mode==="sp"||x.mode==="sx"?(x.side==="CALL"?"HIGHER":"LOWER"):x.side;
        __notify((win?"✅ WIN ":x.res==="L"?"❌ LOSS ":"➖ DRAW ")+x.pair+" "+sideTxt+" · "+expLbl(x.exp)+(x.mode==="tf"?" · Trendline + Fib":x.mode==="eg"?" · End Game":x.mode==="cs"?" · Currency Strength":x.mode==="sp"?" · Strength Pullback":x.mode==="sx"?" · Exhaustion Reversal":x.mode==="mt"?" · MTF Trend-Pullback":x.mode==="as"?" · "+(x.as&&x.as.name||"All strategies"):x.mode==="ag"?" · Alligator + RSI 50":x.mode==="wm"?" · EMA 95 + MACD + Woodies CCI":x.mode==="fr"?" · Fractal + RSI 50"+(x.fr&&x.fr.k?" (trade "+x.fr.k+")":""):x.mode==="age"?" · Alligator + RSI 50 EARLY":x.mode==="bb"?" · Bollinger + EMA 200":x.mode==="rs"?" · RSI + BB snap-back":""),
          "Entry "+fmtP(x.pair,x.entry)+" at "+(x.exp<1||x.mode==="ag"||x.mode==="age"?uS:uM)(x.closeT)+" → expiry "+fmtP(x.pair,x.exit)+" at "+(x.exp<1||x.mode==="ag"||x.mode==="age"?uS:uM)(x.expiryAt)+" UAE\\n"+
          "Live record "+expLbl(x.exp)+": "+(r.n?r.w+"/"+r.n+" wins ("+Math.round(100*r.w/r.n)+"%)":"-"),
          {alert:false,id:8000+(x.mode==="ag"||x.mode==="age"?Math.floor(x.closeT/30000):x.closeT/60000)%1000});
        __post({id:x.pair+"|"+x.closeT+"|"+x.exp+(x.mode==="age"?"|e":""),res:x.res,exit:x.exit});
        __post2("api/results",{trades:[__rec(x)]});}
    };
    // 3b) count every newly analysed candle for the hourly status
    const pp0=processPair,lastT={};globalThis.processPair=async function(p){const r=await pp0(p);__lastCycle=Date.now();const s=state[p];if(s&&s.t&&s.t!==lastT[p]){lastT[p]=s.t;__hour.candles++;}return r;};
    globalThis.__heart=function(){const today=S.mkt==="tf"?tfTrades(zzToday()).length:S.mkt==="eg"?egTrades(zzToday()).length:S.mkt==="as"?asTrades(zzToday()).length:S.mkt==="ag"?alTrades("ag",zzToday()).length+alTrades("age",zzToday()).length:S.mkt==="fr"?frTrades(zzToday()).length:S.mkt==="wm"?wmTrades(zzToday()).length:S.mkt==="bb"?bbTrades(zzToday()).length:S.mkt==="rs"?rsTrades(zzToday()).length:AnalystAgent.paper.filter(q=>q.mode===S.mkt&&new Date(q.closeT+4*3600e3).toISOString().slice(0,10)===new Date(Date.now()+4*3600e3).toISOString().slice(0,10)).length;
      return {at:Date.now(),last:__lastCycle||null,notify:S.notify!==false,mkt:S.mkt,exp:S.exp,pairs:S.pairs.length,today};};
    globalThis.__status=function(){
      let strat=0,pats=0,ai=0;const tops=[];
      for(const p of S.pairs){const s=state[p];if(!s||!s.val)continue;const v=s.val;
        const sp=(v.rules||[]).filter(r=>r.pass&&!AnalystAgent.suspended(p,S.exp,r.name,r.wr)).length,pp=(v.pats||[]).filter(q=>q.pass&&!AnalystAgent.suspended(p,S.exp,q.name,q.wr)).length;
        strat+=sp;pats+=pp;if(v.edge)ai++;if(sp||pp||v.edge)tops.push(p+": "+(sp+pp+(v.edge?1:0)));}
      const fp=PatternAgent.res&&PatternAgent.res.k===KC[S.exp]?PatternAgent.res.rules.length:null,r=AnalystAgent.record(S.exp);
      return {mkt:MKTS[S.mkt].name,zz:S.mkt==="tf"||S.mkt==="bb"||S.mkt==="rs"||S.mkt==="eg"||S.mkt==="ag"||S.mkt==="fr"||S.mkt==="wm"||S.mkt==="as",exp:S.exp,pairs:S.pairs.length,strat,pats,ai,fp,tops,rec:r,closed:marketClosed()};
    };
    // graded signals -> server (kept across restarts for the live results analysis)
    globalThis.__rec=x=>({id:x.pair+"|"+x.closeT+"|"+x.exp+(x.mode==="age"?"|e":""),mode:x.mode||"fx",pair:x.pair,side:x.side,exp:x.exp,closeT:x.closeT,res:x.res,dev:x.cfg?x.cfg.dev:null,cool:x.cfg?x.cfg.cool:null,frozen:x.cfg?!!x.cfg.frozen:false});
    // 3) agent log to the Termux screen
    const alog0=alog;globalThis.alog=function(a,m){alog0(a,m);__log(a+": "+m);};
    // 4) follow the app's settings (market, pairs, expiry, payout, filters)
    globalThis.__applySettings=function(v){
      if(!v||typeof v!=="object")return false;let ch=false;
      if((v.mkt==="fx"||v.mkt==="otc"||v.mkt==="tf"||v.mkt==="bb"||v.mkt==="rs"||v.mkt==="eg"||v.mkt==="ag"||v.mkt==="fr"||v.mkt==="wm"||v.mkt==="as")&&v.mkt!==S.mkt){S.mkt=v.mkt;S.pairs=[];ch=true;}
      if(v.tf&&typeof v.tf==="object"){for(const k in v.tf)if(k in S.tf&&JSON.stringify(v.tf[k])!==JSON.stringify(S.tf[k])){S.tf[k]=v.tf[k];if(k!=="show"&&k!=="stop"&&k!=="resumeAt"&&k!=="stake"&&k!=="maxStake"&&k!=="maxDayLoss"&&k!=="maxConsec"&&k!=="maxDay")ch=true;}}
      if(v.bb&&typeof v.bb==="object"&&typeof v.bb.cool==="number"&&v.bb.cool!==S.bb.cool){S.bb.cool=v.bb.cool;__log("Bollinger + EMA 200 cooldown: "+v.bb.cool+" candle(s)");}
      if(v.eg&&typeof v.eg==="object"){for(const k of ["rsi","os","ob","minConf"])if(typeof v.eg[k]==="number"&&v.eg[k]!==S.eg[k]){S.eg[k]=v.eg[k];ch=true;__log("End Game setting: "+k+" = "+v.eg[k]);}}
      if(v.as&&typeof v.as==="object"){for(const k of AS_LIM.map(x=>x[0]).concat(["bb","rs","eg"].map(s=>"on_"+s)))if(typeof v.as[k]==="number"&&v.as[k]!==S.as[k]){S.as[k]=v.as[k];ch=true;__log("All strategies setting: "+k+" = "+v.as[k]);}}
      if(v.fr&&typeof v.fr==="object"&&(v.fr.stop==="loss"||v.fr.stop==="fractal")&&v.fr.stop!==S.fr.stop){S.fr.stop=v.fr.stop;ch=true;__log("Fractal + RSI 50: a cycle stops "+(v.fr.stop==="loss"?"at the first loss":"at the opposite fractal"));}
      if(v.ag&&typeof v.ag==="object"){if((v.ag.tfSec===30||v.ag.tfSec===60)&&v.ag.tfSec!==S.ag.tfSec){S.ag.tfSec=v.ag.tfSec;ch=true;__log("Alligator + RSI 50: "+v.ag.tfSec+"-second candles");}
        if((v.ag.early===0||v.ag.early===1)&&v.ag.early!==S.ag.early){S.ag.early=v.ag.early;ch=true;__log("Alligator + RSI 50 EARLY signals "+(v.ag.early?"ON":"OFF"));}}
      if(v.rs&&typeof v.rs==="object"&&typeof v.rs.cool==="number"&&v.rs.cool!==S.rs.cool){S.rs.cool=v.rs.cool;__log("RSI + BB snap-back cooldown: "+v.rs.cool+" candle(s)");}
      applyMarket();
      if(Array.isArray(v.pairs)){const p=v.pairs.filter(x=>ALL.includes(x));if(p.length&&p.join()!==S.pairs.join()){S.pairs=p;ch=true;}}
      if(v.exp&&TFMIN[v.exp]&&v.exp!==S.exp){S.exp=v.exp;ch=true;}
      if(v.payout&&v.payout!==S.payout){S.payout=v.payout;ch=true;}
      for(const k of ["strict","mtf"])if(typeof v[k]==="boolean"&&v[k]!==S[k]){S[k]=v[k];ch=true;}
      if(typeof v.notify==="boolean"&&v.notify!==S.notify){S.notify=v.notify;__log("notifications turned "+(v.notify?"ON":"OFF")+" from the app");}
      if(ch){applyMarket();resetAll();PatternAgent.res=null;}
      S.auto=true;return ch;
    };
  })();
`, { filename: "watcher-hooks" });

async function syncSettings(first) {
  try {
    const v = await (await realFetch(BASE + "api/settings")).json();
    const ch = vm.runInThisContext("__applySettings")(v);
    if (ch || first) log(`watching ${vm.runInThisContext("MKTS[S.mkt].name")}: ${vm.runInThisContext("S.pairs.join(', ')")} · ${vm.runInThisContext("S.mkt==='as'?'each strategy at its best expiry':S.exp+' min expiry'")}`);
    return ch;
  } catch (e) { if (first) log("using saved settings (" + e.message + ")"); return false; }
}

(async () => {
  log("starting background analysis...");
  await syncSettings(true);
  vm.runInThisContext("S.auto=true;getWorker();refreshNow();");
  notify("Premamulu Live is watching · " + vm.runInThisContext("MKTS[S.mkt].name") + " only", "Background analysis is running. You will get a notification for every approved signal and its WIN/LOSS result.", { id: 99 });
  setInterval(async () => {
    if (await syncSettings(false)) vm.runInThisContext("refreshNow();");
  }, 30000);
  // heartbeat: lets the app show that background alerts are alive, what they watch and today's count
  const beat = () => { try { g.__post2("api/heartbeat", vm.runInThisContext("__heart()")); } catch (e) {} };
  setTimeout(beat, 5000); setInterval(beat, 30000);
  // send the results already graded before this start, so the analysis has the full history
  setTimeout(() => { try { const all = vm.runInThisContext("AnalystAgent.paper.filter(x=>x.res==='W'||x.res==='L'||x.res==='D').map(__rec)");
    for (let i = 0; i < all.length; i += 100) g.__post2("api/results", { trades: all.slice(i, i + 100) }); } catch (e) {} }, 8000);
  // hourly status notification so you know it is working even when there are no signals
  setInterval(async () => {
    try {
      const st = vm.runInThisContext("__status()"); let conn = "?";
      try { conn = (await (await realFetch(BASE + "api/status")).json()).status; } catch (e) { conn = "server not answering"; }
      const h = g.__hour, res = h.wins + h.losses ? `${h.wins} win / ${h.losses} loss` : "no results";
      const why = st.closed ? "market closed (weekend)" : h.signals ? "" : st.zz ? (st.mkt === "End Game (AI RSI Reversal)" ? "no RSI cross back out of the oversold/overbought zone with a reversal candle and enough AI confidence" : st.mkt === "Trendline + Fib" ? "no setup reached the minimum score with candle confirmation (or a risk limit applied)" : st.mkt === "Bollinger + EMA 200" ? "no close back inside the Bollinger Bands on the EMA 200 side (or a cooldown applied)" : "no RSI extreme with a bullish/bearish close back inside the bands (or a cooldown applied)") : (st.strat + st.pats + st.ai + (st.fp || 0)) ? "proven sources exist, but no setup passed every check" : "nothing beats break-even right now, so it is staying out";
      notify(`📊 Premamulu hourly status · ${h.signals} signal${h.signals === 1 ? "" : "s"}`,
        `${st.mkt} · ${st.pairs} pairs · ${st.exp} min · last hour: ${h.candles} candles checked, ${h.signals} signals, ${res}\n` +
        `Proven now: ${st.strat} strategies, ${st.pats} candle patterns, AI on ${st.ai} pair(s), fingerprint ${st.fp == null ? "scanning" : st.fp + " pattern(s)"}${st.tops.length ? " (" + st.tops.join(", ") + ")" : ""}\n` +
        `Live record ${st.exp} min: ${st.rec.n ? st.rec.w + "/" + st.rec.n + " wins" : "-"} · connection: ${conn}${why ? "\n" + why : ""}`, { id: 98 });
      g.__hour = { candles: 0, signals: 0, wins: 0, losses: 0 };
    } catch (e) { log("status error:", e.message); }
  }, (+process.env.STATUS_MINUTES || 60) * 60000);
  // a short status line every 15 minutes so you can see it is alive
  setInterval(() => {
    try { const r = vm.runInThisContext("AnalystAgent.record(S.exp)"); log(`alive · ${vm.runInThisContext("S.pairs.length")} pairs · live record ${r.n ? r.w + "/" + r.n : "-"}`); } catch (e) {}
  }, 15 * 60000);
})();
// stop together with the server (never leave a second watcher running, which would double the alerts)
const PARENT = process.ppid;
setInterval(() => { let alive = true; try { process.kill(PARENT, 0); } catch (e) { alive = false; } if (!alive || process.ppid !== PARENT) { log("server stopped, watcher exiting"); process.exit(0); } }, 5000);
process.on("unhandledRejection", e => log("error:", e && e.message || e));
process.on("uncaughtException", e => log("error:", e && e.message || e));
