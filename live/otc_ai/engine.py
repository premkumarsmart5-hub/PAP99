"""The live OTC AI engine. Runs in a background thread inside server.py and uses the server's EXISTING read-only
candle cache (Store) - it never opens its own IQ Option connection and has no way to place a trade.

Every minute, shortly after a 1-minute candle closes on IQ Option's clock:
  1. read the newest closed candles of each OTC asset, validate them, store new ones (duplicates rejected);
  2. check data quality (stale data, missing candles, invalid OHLC, connection errors) -> NO TRADE if it fails;
  3. regime + strategies A/B/C + the calibrated model of every expiry -> CALL / PUT / NO TRADE;
  4. record signals (one per asset, direction, expiry and candle), notify, and move every signal through its
     lifecycle until it is graded from the actual entry and settlement quotes.
It also collects history, retrains on a schedule (a model goes live only after passing validation), keeps the
previous model for rollback, and monitors live performance."""
import json
import os
import threading
import time
import traceback
from datetime import datetime, timezone

from . import config as C
from . import metrics as M
from . import model as MD
from .backtest import standalone
from .db import DB
from .decide import decide, break_even
from .features import row
from .indicators import ok
from .strategies import Analysis, evaluate, NAMES

# strategy modes: one strategy alone, signal whenever its own rules are met (the AI probability is shown, not required)
MODES = {"oa": "A", "ob": "B", "oc": "C"}
MODE_NAMES = {"ai": "OTC AI", "oa": "OTC A · EMA trend pullback", "ob": "OTC B · Bollinger reversion", "oc": "OTC C · breakout retest"}
LIFE = ("GENERATED", "PENDING_ENTRY", "ACTIVE", "EXPIRED", "WIN", "LOSS", "TIE", "EXPIRED_UNFILLED")


def parse_rows(rows, sec):
    """Store rows (newest first, 'YYYY-mm-dd HH:MM:SS' UTC) -> validated candles oldest first.
    Returns (candles, invalid_count). Invalid OHLC rows and duplicate timestamps are dropped."""
    out, bad = {}, 0
    for r in rows:
        try:
            t = int(datetime.strptime(r["datetime"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp())
            o, h, l, c = float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])
        except (KeyError, TypeError, ValueError):
            bad += 1
            continue
        if not ok(o, h, l, c) or min(o, h, l, c) <= 0 or h < max(o, c) or l > min(o, c) or t % sec:
            bad += 1
            continue
        if t not in out:
            out[t] = {"t": t, "o": o, "h": h, "l": l, "c": c}
    return [out[k] for k in sorted(out)], bad


def quality(candles, now, sec, cfg, invalid=0):
    """(ok, reason). Fails on stale data, missing candles or invalid rows in the recent window."""
    D = cfg["decision"]
    if len(candles) < 200:
        return False, "only %d candles" % len(candles)
    last_close = candles[-1]["t"] + sec
    if now - last_close > D["stale_sec"]:
        return False, "stale data (newest candle closed %ds ago)" % int(now - last_close)
    w = candles[-D["check_candles"]:]
    gaps = sum(1 for a, b in zip(w, w[1:]) if b["t"] - a["t"] != sec)
    if gaps:
        return False, "%d missing candle(s) in the last %d" % (gaps, len(w))
    if invalid:
        return False, "%d invalid candle(s) received" % invalid
    return True, ""


class Engine:
    def __init__(self, store, data_dir, settings=lambda: {}, notify=None, post=None, log=print, demo=False):
        self.store, self.settings, self.notify, self.post, self._log = store, settings, notify, post, log
        self.demo = demo
        sfx = "_demo" if demo else ""     # demo candles never mix with real OTC data
        self.cfg_path = os.path.join(data_dir, "otc_ai_config%s.json" % sfx)
        self.cfg = C.load(self.cfg_path)
        if not os.path.exists(self.cfg_path):
            try:
                C.save(self.cfg, self.cfg_path)
            except OSError:
                pass
        self.db = DB(os.path.join(data_dir, "otc_ai%s.db" % sfx), log=self.log)
        self.reg = MD.Registry(self.db, os.path.join(data_dir, "otc_ai_models%s" % sfx), log=self.log)
        self.logfile = os.path.join(data_dir, "otc_ai%s.log" % sfx)
        self.sec = self.cfg["candle_sec"]
        self.assets = {}        # asset -> latest live state
        self.train = {"running": False, "progress": "", "last": None, "result": None, "error": None}
        self.backfill = {"done": False, "progress": ""}
        self.health = {"last_tick": None, "tick_ms": None, "errors": [], "alerts": []}
        self.last_monitor = None
        self.sbt = {"running": False, "at": None, "result": None, "payout": None, "error": None}   # strategy-alone backtest
        self.stop = threading.Event()
        self.lock = threading.Lock()

    # ------------------------------------------------------------------ logging
    def log(self, msg, **kv):
        rec = {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "msg": msg}
        rec.update(kv)
        try:
            if os.path.exists(self.logfile) and os.path.getsize(self.logfile) > 5_000_000:
                os.replace(self.logfile, self.logfile + ".1")
            with open(self.logfile, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")
        except OSError:
            pass
        if kv.get("console", True):
            self._log("[OTC AI] " + msg)

    def now(self):
        return self.store.client.server_now()

    # ------------------------------------------------------------------ data
    def read(self, asset, size):
        rows = self.store.candles(asset, size, self.sec)
        return parse_rows(rows, self.sec)

    def collect_history(self):
        n = self.cfg["history_candles"]
        for a in self.cfg["assets"]:
            if self.stop.is_set():
                return
            self.backfill["progress"] = "collecting %s history" % a
            try:
                cs, bad = self.read(a, n)
                added = self.db.add_candles(a, self.sec, cs)
                self.log("history %s: %d candles received, %d new, %d invalid dropped" % (a, len(cs), added, bad))
            except Exception as e:  # noqa: BLE001  (connection problem: retried at the next start / tick)
                self.log("history %s failed: %s" % (a, str(e)[:120]))
        self.backfill.update(done=True, progress="")

    # ------------------------------------------------------------------ training
    def train_now(self, why="manual"):
        with self.lock:
            if self.train["running"]:
                return False
            self.train.update(running=True, progress="starting (" + why + ")", error=None)
        threading.Thread(target=self._train, daemon=True).start()
        return True

    def _train(self):
        try:
            data = {a: self.db.candles(a, self.sec) for a in self.cfg["assets"]}
            self.train["progress"] = "building features"
            recs = MD.prepare(data, self.cfg, progress=lambda s: self.train.update(progress=s))
            payout = self.payout()
            res = MD.train_all(recs, self.cfg, self.reg, payout, progress=lambda s: self.train.update(progress=s))
            self.train.update(result={str(k): v for k, v in res.items()}, last=int(time.time()))
            for e, v in res.items():
                self.log("training %s: %s %s" % (C.MODEL_NAMES[e], v["status"], "; ".join(v.get("why", []))))
        except Exception as e:  # noqa: BLE001
            self.train["error"] = str(e)[:200]
            self.log("training failed: " + str(e)[:200], trace=traceback.format_exc()[-800:], console=True)
        finally:
            self.train.update(running=False, progress="")

    def backtest_now(self):
        """Backtest of strategies A, B and C on their own, on the stored history (background thread)."""
        with self.lock:
            if self.sbt["running"]:
                return False
            self.sbt["running"] = True
        threading.Thread(target=self._backtest, daemon=True).start()
        return True

    def _backtest(self):
        try:
            data = {a: self.db.candles(a, self.sec) for a in self.cfg["assets"]}
            po = self.payout()
            res = standalone(data, self.cfg, po)
            self.sbt.update(result=res, at=int(time.time()), payout=po, error=None)
            self.log("strategy backtest done: " + ", ".join("%s %d signals at 2 min" % (k, v["120"]["all"]["signals"]) for k, v in res.items() if "120" in v))
        except Exception as e:  # noqa: BLE001
            self.sbt["error"] = str(e)[:200]
            self.log("strategy backtest failed: " + str(e)[:200], trace=traceback.format_exc()[-800:])
        finally:
            self.sbt["running"] = False

    def rollback(self, e):
        v = self.reg.rollback(e)
        self.log("rollback %s -> %s" % (C.MODEL_NAMES.get(e, e), v))
        return v

    def payout(self):
        p = self.settings().get("payout", 85)
        return (p if isinstance(p, (int, float)) and 50 <= p <= 100 else 85) / 100.0

    # ------------------------------------------------------------------ main loop
    def run(self):
        self.log("engine started (%s data, signals only)" % ("DEMO" if self.demo else "IQ Option OTC"))
        self.collect_history()
        self.backtest_now()
        if not any(self.reg.production(e) for e in self.cfg["expiries"]):
            self.train_now("first start")
        while not self.stop.is_set():
            now = self.now()
            nxt = (int(now) // self.sec + 1) * self.sec + 2.0   # 2 s after the candle closes on IQ Option's clock
            if self.stop.wait(max(0.5, nxt - now)):
                break
            try:
                self.tick()
            except Exception as e:  # noqa: BLE001  (never let one bad minute stop the engine)
                self.health["errors"] = (self.health["errors"] + [str(e)[:160]])[-10:]
                self.log("tick failed: " + str(e)[:160], trace=traceback.format_exc()[-800:])
            self.schedule()

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()

    def schedule(self):
        R = self.cfg["retrain"]
        h = datetime.now(timezone.utc)
        last = self.train.get("last")
        today = h.strftime("%Y-%m-%d")
        if h.hour == R["hour_utc"] and (not last or datetime.fromtimestamp(last, timezone.utc).strftime("%Y-%m-%d") != today):
            self.train_now("daily schedule")
        elif not any(self.reg.production(e) for e in self.cfg["expiries"]) and (not last or time.time() - last > 6 * 3600):
            self.train_now("no validated model yet")
        if not self.sbt["running"] and (not self.sbt["at"] or time.time() - self.sbt["at"] > 6 * 3600 or self.sbt["payout"] != self.payout()):
            self.backtest_now()
        if self.last_monitor != today:
            self.last_monitor = today
            self.monitor()

    def tick(self):
        t0 = time.time()
        now = self.now()
        payout, margin = self.payout(), self.cfg["decision"]["margin"]
        for a in self.cfg["assets"]:
            self.assets[a] = self.analyse(a, now, payout, margin)
        self.update_lifecycle(now)
        self.health.update(last_tick=int(time.time()), tick_ms=int(1000 * (time.time() - t0)))

    def analyse(self, a, now, payout, margin):
        st = {"asset": a, "at": int(now), "decisions": {}, "data_ok": False, "why": ""}
        try:
            cs, bad = self.read(a, 1000)
        except Exception as e:  # noqa: BLE001  (connection interruption)
            st["why"] = "no data: " + str(e)[:100]
            return st
        if cs:
            self.db.add_candles(a, self.sec, cs)
        good, why = quality(cs, now, self.sec, self.cfg, invalid=bad)
        st.update(data_ok=good, why=why)
        if len(cs) < 200:
            return st
        X = Analysis(cs, self.cfg)
        i = X.n - 1
        ev = evaluate(X, i)
        st.update(candle_ts=X.t[i], price=X.c[i], regime=ev["regime"], eligible=ev["eligible"],
                  strategies={k: {"dir": v["dir"], "why": v["why"], "name": NAMES[k]} for k, v in ev["results"].items()})
        close_t = X.t[i] + self.sec
        probs_all, models = {}, {}
        for e in self.cfg["expiries"]:
            f, _ = row(X, i, a, e, ev)
            bnd = self.reg.load(e)
            probs = None
            dq, dwhy = good, why
            if f is None:
                dq, dwhy = False, "missing features"
            elif bnd is not None:
                try:
                    t1 = time.time()
                    probs = bnd.predict(f)
                    if time.time() - t1 > 5:
                        dq, dwhy = False, "prediction too slow"
                except Exception as ex:  # noqa: BLE001
                    dq, dwhy, probs = False, "model error: " + str(ex)[:80], None
            hist = self.history(a, e, margin, bnd)
            d = decide(ev, probs, payout, margin, hist, dq, dwhy, self.cfg["decision"]["min_asset_n"])
            d.update(expiry=e, model=bnd.version if bnd else None, call_prob=probs["call"] if probs else None,
                     put_prob=probs["put"] if probs else None, break_even=break_even(payout))
            st["decisions"][str(e)] = d
            probs_all[str(e)] = probs
            models[str(e)] = bnd.version if bnd else None
            if d["action"] != "NO TRADE":
                self.emit("ai", a, d["action"], probs, d["threshold"], d["strategy"], X.c[i], X.t[i], close_t, e, ev["regime"], payout, bnd.version)
        # strategy modes: every confirmed setup is recorded at every expiry (paper), notified for the selected mode + expiry
        st["modes"] = {}
        for m, k in MODES.items():
            r = ev["results"][k]
            why = (r["why"] if not r["dir"] else "") if good else "data check: " + why
            if good and r["dir"] and ev["regime"] == "HIGH_VOLATILITY":
                why = "high volatility: no trade"
            st["modes"][m] = {"dir": r["dir"] if good and ev["regime"] != "HIGH_VOLATILITY" else 0, "why": why}
            if st["modes"][m]["dir"]:
                for e in self.cfg["expiries"]:
                    self.emit(m, a, "CALL" if r["dir"] > 0 else "PUT", probs_all.get(str(e)), None, k, X.c[i], X.t[i], close_t, e,
                              ev["regime"], payout, models.get(str(e)))
        feats, _ = row(X, i, a, 0, ev)
        self.db.add_snapshot(a, X.t[i], ev["regime"], feats, probs_all, models, ev["results"], ev["eligible"])
        return st

    def history(self, a, e, margin, bnd):
        """Graded live signals for this asset/expiry; below 30 of them, the model's out-of-sample result for the asset."""
        rows = self.db.signals("s.mode='ai' AND s.asset=? AND s.expiry=? AND o.result IN ('WIN','LOSS')", (a, e), 1000)
        if len(rows) >= self.cfg["decision"]["min_asset_n"]:
            return {"n": len(rows), "wins": sum(1 for r in rows if r["result"] == "WIN")}
        rep = (bnd.d.get("report") or {}) if bnd else {}
        by = (rep.get("by_asset") or {}).get(a)
        return {"n": by["wins"] + by["losses"], "wins": by["wins"]} if by else None

    def wants(self, mode, e):
        """Notify (phone + app list) only for the mode selected in the app; strategy modes only at the selected expiry."""
        st = self.settings() or {}
        if st.get("mkt") != mode:
            return False
        return mode == "ai" or abs(float(st.get("exp") or 0) * 60 - e) < 1

    def emit(self, mode, a, direction, probs, threshold, strategy, ref, candle_ts, close_t, e, regime, payout, version):
        late = self.now() - close_t > self.cfg["decision"]["entry_window_sec"]
        sid = "%s-%s-%d-%s-%d" % (mode.upper(), a, e, direction, candle_ts)
        s = {"id": sid, "mode": mode, "asset": a, "direction": direction, "expiry": e, "candle_ts": candle_ts, "entry_ts": close_t,
             "expiry_ts": close_t + e, "entry_ref": ref, "entry_price": None, "call_prob": probs["call"] if probs else None,
             "put_prob": probs["put"] if probs else None, "threshold": threshold, "regime": regime, "strategy": strategy, "payout": payout,
             "model_version": version, "status": "EXPIRED_UNFILLED" if late else "GENERATED", "created_at": int(time.time()), "updated_at": int(time.time())}
        if not self.db.add_signal(s):
            return   # duplicate: this mode, asset, direction, expiry and candle already has a signal
        if late:
            self.log("signal %s too late for its entry window: not sent" % sid)
            return
        self.db.set_status(sid, "PENDING_ENTRY")
        self.log("signal " + sid, signal=s, console=mode == "ai" or self.wants(mode, e))
        if not self.wants(mode, e):
            return
        p = (probs["call"] if direction == "CALL" else probs["put"]) if probs else None
        name = a.replace("-OTC", " OTC")
        name = name[:3] + "/" + name[3:]
        t_in = datetime.fromtimestamp(close_t, timezone.utc).strftime("%H:%M:%S")
        title = ("🟢 BUY ▲ " if direction == "CALL" else "🔴 SELL ▼ ") + name + " · %d min · %s" % (e // 60, MODE_NAMES[mode])
        ai = ("AI %.1f%%" % (100 * p) + (" (needs %.1f%%)" % (100 * threshold) if threshold else "")) if p is not None else "AI: no validated model"
        body = ("Enter at the START of this candle (%s UTC, within %ds): %s, expiry %d min\n%s · %s · strategy %s"
                % (t_in, self.cfg["decision"]["entry_window_sec"], "HIGHER (CALL)" if direction == "CALL" else "LOWER (PUT)", e // 60, ai, regime, strategy))
        if self.notify:
            self.notify(title, body, 7900 + (candle_ts // 60 + e) % 90)
        if self.post:
            self.post({"id": sid, "pair": name, "side": direction, "label": "BUY" if direction == "CALL" else "SELL", "mode": mode,
                       "exp": e / 60, "closeT": close_t * 1000, "expiryAt": (close_t + e) * 1000,
                       "until": (close_t + self.cfg["decision"]["entry_window_sec"]) * 1000, "entry": ref, "conf": round(100 * p) if p is not None else 0,
                       "info": "%s · strategy %s · %s" % (ai, strategy, regime)})

    # ------------------------------------------------------------------ lifecycle
    def update_lifecycle(self, now):
        W = self.cfg["decision"]["entry_window_sec"]
        for s in self.db.open_signals():
            st, sid = s["status"], s["id"]
            if st in ("GENERATED", "PENDING_ENTRY") and now > s["entry_ts"] + W:
                self.db.set_status(sid, "ACTIVE")
                st = "ACTIVE"
            if st == "ACTIVE" and now >= s["expiry_ts"]:
                self.db.set_status(sid, "EXPIRED")
                st = "EXPIRED"
            if st == "EXPIRED":
                self.settle(s, now)

    def settle(self, s, now):
        """Entry quote = open of the entry candle; settlement quote = close of the candle that ends at expiry.
        If those candles are missing, the signal becomes EXPIRED_UNFILLED (never counted as a win or a loss)."""
        cs = self.db.candles(s["asset"], self.sec, until=s["expiry_ts"] - self.sec, limit=s["expiry"] // self.sec + 2)
        need = s["expiry"] // self.sec
        win = [c for c in cs if s["entry_ts"] <= c["t"] < s["expiry_ts"]]
        if len(win) == need and win[0]["t"] == s["entry_ts"] and win[-1]["t"] == s["expiry_ts"] - self.sec:
            en, ex = win[0]["o"], win[-1]["c"]
            call = s["direction"] == "CALL"
            res = "TIE" if ex == en else "WIN" if (ex > en) == call else "LOSS"
            profit = s["payout"] if res == "WIN" else -1.0 if res == "LOSS" else 0.0
            self.db.settle(s["id"], en, ex, res, profit)
            self.log("result %s: %s (entry %s, exit %s)" % (s["id"], res, en, ex))
            name = s["asset"].replace("-OTC", " OTC")
            name = name[:3] + "/" + name[3:]
            show = self.wants(s.get("mode") or "ai", s["expiry"])
            if self.notify and show:
                self.notify(("✅ WIN " if res == "WIN" else "❌ LOSS " if res == "LOSS" else "➖ TIE ") + name + " " + s["direction"] + " · %d min · %s"
                            % (s["expiry"] // 60, MODE_NAMES.get(s.get("mode"), "OTC AI")), "Entry %s → settlement %s" % (en, ex), 7990 + (s["candle_ts"] // 60) % 9)
            if self.post and show:
                self.post({"id": s["id"], "res": res[0] if res != "TIE" else "D", "exit": ex})
        elif now > s["expiry_ts"] + 600:
            self.db.set_status(s["id"], "EXPIRED_UNFILLED")
            self.log("signal %s could not be graded (missing candles): EXPIRED_UNFILLED" % s["id"])

    # ------------------------------------------------------------------ monitoring
    def stats(self, rows=None, mode="ai"):
        po = self.payout()
        rows = rows if rows is not None else self.db.signals("s.mode=? AND o.result IS NOT NULL", (mode,), 20000)
        tr = []
        for r in rows:
            if r["result"] not in ("WIN", "LOSS", "TIE"):
                continue
            day = datetime.fromtimestamp(r["candle_ts"], timezone.utc)
            tr.append({"res": {"WIN": "W", "LOSS": "L", "TIE": "D"}[r["result"]], "asset": r["asset"], "expiry": r["expiry"],
                       "strategy": r["strategy"], "regime": r["regime"], "model": r["model_version"],
                       "prob": r["call_prob"] if r["direction"] == "CALL" else r["put_prob"], "direction": r["direction"], "day": day.strftime("%Y-%m-%d"),
                       "week": day.strftime("%G-W%V"), "t": r["candle_ts"]})
        tr.sort(key=lambda x: x["t"])
        out = {"payout": po, "all": M.summarize(tr, po), "by_asset": M.group(tr, "asset", po), "by_expiry": M.group(tr, "expiry", po),
               "by_strategy": M.group(tr, "strategy", po), "by_direction": M.group(tr, "direction", po), "by_regime": M.group(tr, "regime", po), "by_model": M.group(tr, "model", po),
               "daily": M.group(tr, "day", po), "weekly": M.group(tr, "week", po),
               "calibration": M.calibration([x["prob"] for x in tr if x["res"] != "D" and x["prob"] is not None],
                                            [1 if x["res"] == "W" else 0 for x in tr if x["res"] != "D" and x["prob"] is not None])}
        out["daily"] = dict(list(out["daily"].items())[-14:])
        out["weekly"] = dict(list(out["weekly"].items())[-8:])
        return out

    def monitor(self):
        """Daily: live performance per expiry; alert when the latest signals fall clearly below break-even."""
        po = self.payout()
        n = self.cfg["monitor"]["window"]
        alerts = []
        for e in self.cfg["expiries"]:
            rows = [r for r in self.db.signals("s.mode='ai' AND s.expiry=? AND o.result IN ('WIN','LOSS')", (e,), n)]
            if len(rows) >= n:
                w = sum(1 for r in rows if r["result"] == "WIN")
                if w / len(rows) < break_even(po) - 0.05:
                    alerts.append("%s: last %d signals won %.0f%% (break-even %.0f%%). Consider rollback or pausing." % (C.MODEL_NAMES[e], len(rows), 100 * w / len(rows), 100 * break_even(po)))
            prod = self.reg.production(e)
            if prod:
                self.db.add_performance(prod["version"], e, "daily", datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                                        M.summarize([{"res": "W" if r["result"] == "WIN" else "L", "prob": None} for r in rows], po))
        self.health["alerts"] = alerts
        for a in alerts:
            self.log("ALERT " + a)
            if self.notify:
                self.notify("⚠️ OTC AI performance alert", a, 7999)

    # ------------------------------------------------------------------ API
    def snapshot(self):
        models = {}
        for e in self.cfg["expiries"]:
            vs = self.db.models(e)[:6]
            prod = next((m for m in vs if m["status"] == "production"), None)
            models[str(e)] = {"name": C.MODEL_NAMES[e], "production": prod, "versions": [{k: m[k] for k in ("version", "status", "kind", "created_at", "rows", "note")} for m in vs],
                              "load_error": self.reg.errors.get(e)}
        data = {}
        for a in self.cfg["assets"]:
            lo, hi, n = self.db.candle_range(a, self.sec)
            data[a] = {"from": lo, "to": hi, "candles": n}
        sig = self.db.signals("s.mode='ai'", (), 60)
        modes = {m: {"name": MODE_NAMES[m], "strategy": k, "signals": self.db.signals("s.mode=?", (m,), 80), "stats": self.stats(mode=m)}
                 for m, k in MODES.items()}
        return {"status": "ok", "demo": self.demo, "assets": self.assets, "models": models, "train": self.train, "backfill": self.backfill,
                "health": dict(self.health, db_ok=self.db.ok, db_error=self.db.error), "data": data, "signals": sig, "modes": modes, "standalone": self.sbt,
                "stats": self.stats(), "payout": self.payout(), "margin": self.cfg["decision"]["margin"],
                "margins_tested": self.cfg["decision"]["margins_tested"], "expiries": self.cfg["expiries"],
                "xgboost": __import__("otc_ai.gbt", fromlist=["x"]).xgboost_available(), "now": int(self.now())}

    def report(self):
        """The newest walk-forward (out-of-sample) report of every expiry."""
        out = {}
        for p in self.db.performance("oos", 40):
            k = str(p["expiry"])
            if k not in out:
                out[k] = dict(p["metrics"], version=p["version"], at=p["at"])
        return {"status": "ok", "reports": out}

    def set_margin(self, m):
        if m in self.cfg["decision"]["margins_tested"] or (isinstance(m, (int, float)) and 0 <= m <= 0.2):
            self.cfg["decision"]["margin"] = float(m)
            try:
                C.save(self.cfg, self.cfg_path)
            except OSError:
                pass
            return True
        return False
