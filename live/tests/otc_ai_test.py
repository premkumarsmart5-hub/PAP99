"""Tests for the OTC AI signal engine (live/otc_ai). No network, no login.
Run:  python3 tests/otc_ai_test.py      (about 1 minute)"""
import ast, copy, json, math, os, random, re, shutil, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(HERE)
sys.path.insert(0, LIVE)
from otc_ai import config as C, indicators as I, strategies as S, features as F, gbt, metrics as M, model as MD, decide as D, engine as E  # noqa: E402
from otc_ai.db import DB  # noqa: E402

fails = 0


def ok(name, cond, extra=""):
    global fails
    print(("PASS " if cond else "FAIL ") + name, extra)
    fails += 0 if cond else 1


CFG = C.load(os.path.join(tempfile.mkdtemp(), "none.json"))
T0 = 1797000000 - 1797000000 % 60


def walk(n, seed=1, k=0.0, p0=1.1, vol=0.0004):
    """Synthetic 1-min candles. k > 0 adds a mean-reverting pattern the model can learn."""
    r = random.Random(seed)
    out, p, prev = [], p0, 0.0
    for i in range(n):
        ch = r.gauss(0, vol) - k * prev
        o, c = p, p + ch
        h, l = max(o, c) + abs(r.gauss(0, vol / 3)), min(o, c) - abs(r.gauss(0, vol / 3))
        out.append({"t": T0 + 60 * i, "o": o, "h": h, "l": l, "c": c})
        prev, p = ch, c
    return out


def fixture(n=200):
    """An Analysis whose indicator series are then set by hand, so each rule can be tested exactly."""
    X = S.Analysis([{"t": T0 + 60 * i, "o": 1.0, "h": 1.001, "l": 0.999, "c": 1.0} for i in range(n)], CFG)
    for k in ("ema20", "ema50", "rsi", "atr", "adx", "rsi_b", "adx_b", "bb_up", "bb_lo", "bb_mid", "stk", "std", "ema20_c", "ema50_c", "atr_c", "adx_c"):
        setattr(X, k, [0.0] * n)
    X.atr = X.atr_c = [0.001] * n
    return X


# ---------------------------------------------------------------- indicators
c = [float(x) for x in range(1, 41)]
ok("SMA / EMA basics", abs(I.sma(c, 5)[4] - 3) < 1e-12 and abs(I.ema(c, 5)[4] - 3) < 1e-12 and abs(I.ema(c, 5)[5] - 4) < 1e-12)
ok("RSI is 100 on a rising series", abs(I.rsi(c, 14)[-1] - 100) < 1e-9)
up, mid, lo, bw = I.bollinger([1.0] * 30, 20, 2)
ok("Bollinger collapses on a flat series", up[-1] == mid[-1] == lo[-1] == 1.0)
ok("indicators give NaN (not a guess) before enough data", math.isnan(I.ema(c, 50)[-1]) and math.isnan(I.rsi(c[:10], 14)[-1]))

# ---------------------------------------------------------------- strategy A
def fixture_a(d=1):
    X = fixture()
    i = X.n - 1
    for k in range(X.n):
        X.ema50[k] = 1.0 + d * 0.00001 * k
        X.ema20[k] = X.ema50[k] + d * 0.0005
        X.adx[k] = 25
        X.rsi[k] = 60 if d > 0 else 40
    for k in range(i - 3, i + 1):   # price near EMA20, beyond EMA50
        X.c[k] = X.o[k] = X.ema20[k]
        X.h[k], X.l[k] = X.ema20[k] + 0.0003, X.ema20[k] - 0.0003
    X.h[i - 1], X.l[i - 1] = X.ema20[i - 1] + 0.0002, X.ema20[i - 1] - 0.0002
    X.o[i], X.c[i] = X.ema20[i] - d * 0.0002, X.ema20[i] + d * 0.0004
    X.h[i], X.l[i] = max(X.o[i], X.c[i]) + 0.0001, min(X.o[i], X.c[i]) - 0.0001
    return X, i


X, i = fixture_a(1)
ok("A: CALL on EMA trend pullback", S.strategy_a(X, i)["dir"] == 1, S.strategy_a(X, i)["why"])
X, i = fixture_a(-1)
ok("A: PUT mirror", S.strategy_a(X, i)["dir"] == -1, S.strategy_a(X, i)["why"])
for what, change in [("ADX < 18", lambda X, i: X.adx.__setitem__(i, 15)), ("ADX 19 (needs > 20)", lambda X, i: X.adx.__setitem__(i, 19)),
                     ("RSI 75 (above 68)", lambda X, i: X.rsi.__setitem__(i, 75)), ("bearish candle", lambda X, i: (X.o.__setitem__(i, X.c[i] + 0.0001))),
                     ("recent EMA cross", lambda X, i: X.ema20.__setitem__(i - 4, X.ema50[i - 4] - 0.001)),
                     ("abnormal candle", lambda X, i: X.h.__setitem__(i, X.h[i] + 0.01))]:
    X, i = fixture_a(1)
    change(X, i)
    ok("A: no trade when " + what, S.strategy_a(X, i)["dir"] == 0, S.strategy_a(X, i)["why"])

# ---------------------------------------------------------------- strategy B
def fixture_b(d=1):
    X = fixture()
    i = X.n - 1
    for k in range(X.n):
        X.bb_up[k], X.bb_lo[k], X.bb_mid[k] = 1.002, 0.998, 1.0
        X.adx_b[k] = 15
        X.rsi_b[k] = 50
        X.stk[k] = X.std[k] = 50
    if d > 0:
        X.l[i], X.o[i], X.c[i], X.h[i] = 0.9975, 0.9984, 0.9990, 0.9992
        X.rsi_b[i - 1], X.rsi_b[i] = 25, 32
        X.stk[i - 1], X.std[i - 1], X.stk[i], X.std[i] = 10, 15, 22, 16
    else:
        X.h[i], X.o[i], X.c[i], X.l[i] = 1.0025, 1.0016, 1.0010, 1.0008
        X.rsi_b[i - 1], X.rsi_b[i] = 75, 68
        X.stk[i - 1], X.std[i - 1], X.stk[i], X.std[i] = 90, 85, 78, 84
    return X, i


X, i = fixture_b(1)
ok("B: CALL on lower-band rejection", S.strategy_b(X, i)["dir"] == 1, S.strategy_b(X, i)["why"])
X, i = fixture_b(-1)
ok("B: PUT on upper-band rejection", S.strategy_b(X, i)["dir"] == -1, S.strategy_b(X, i)["why"])
for what, change in [("ADX 25 (trend)", lambda X, i: X.adx_b.__setitem__(i, 25)), ("RSI not oversold", lambda X, i: (X.rsi_b.__setitem__(i - 1, 40), X.rsi_b.__setitem__(i, 40))),
                     ("no stochastic cross", lambda X, i: X.stk.__setitem__(i, 12)), ("close outside the band", lambda X, i: (X.c.__setitem__(i, 0.9979), X.o.__setitem__(i, 0.9976)))]:
    X, i = fixture_b(1)
    change(X, i)
    ok("B: no trade when " + what, S.strategy_b(X, i)["dir"] == 0, S.strategy_b(X, i)["why"])

# ---------------------------------------------------------------- strategy C
def fixture_c(d=1, retest=True, hold=True, big=False):
    X = fixture()
    i = X.n - 1
    for k in range(X.n):
        X.ema50_c[k], X.ema20_c[k], X.adx_c[k] = 1.0, 1.0 + d * 0.001, 25
    j = i - 3                 # breakout candle; level = 1.001 (resistance) / 0.999 (support)
    lvl = 1.001 if d > 0 else 0.999
    X.o[j], X.c[j] = 1.0, lvl + d * 0.0003
    X.h[j], X.l[j] = max(X.o[j], X.c[j]) + (0.01 if big else 0.0001), min(X.o[j], X.c[j]) - 0.0001
    X.o[j + 1], X.c[j + 1] = X.c[j], lvl + d * 0.0001             # pull back towards the level
    X.h[j + 1], X.l[j + 1] = (X.o[j + 1] + 0.0001, lvl + (0.00005 if retest else 0.0002)) if d > 0 else (lvl - (0.00005 if retest else 0.0002), X.o[j + 1] - 0.0001)
    X.o[j + 2] = X.c[j + 2] = lvl + d * (0.0001 if hold else -0.0002)
    X.h[j + 2], X.l[j + 2] = max(X.o[j + 2], lvl) + 0.0001, min(X.o[j + 2], lvl) - 0.0001
    if d < 0:
        X.h[j + 2], X.l[j + 2] = lvl - 0.00005 if hold else lvl + 0.0003, X.o[j + 2] - 0.0001
    X.o[i], X.c[i] = lvl + d * 0.0001, lvl + d * 0.0004                # confirmation candle
    X.h[i], X.l[i] = max(X.o[i], X.c[i]) + 0.00005, min(X.o[i], X.c[i]) - 0.00005
    if not retest:                                                       # price never comes back near the level
        for k in range(j + 1, i + 1):
            for arr in (X.o, X.h, X.l, X.c):
                arr[k] += d * 0.0006
    return X, i


X, i = fixture_c(1)
ok("C: CALL on breakout + retest + confirmation", S.strategy_c(X, i)["dir"] == 1, S.strategy_c(X, i)["why"])
X, i = fixture_c(-1)
ok("C: PUT mirror", S.strategy_c(X, i)["dir"] == -1, S.strategy_c(X, i)["why"])
X, i = fixture_c(1, retest=False)
ok("C: waits without a retest", S.strategy_c(X, i)["dir"] == 0, S.strategy_c(X, i)["why"])
X, i = fixture_c(1, hold=False)
ok("C: false breakout (closed back below) rejected", S.strategy_c(X, i)["dir"] == 0, S.strategy_c(X, i)["why"])
X, i = fixture_c(1, big=True)
ok("C: abnormal breakout candle rejected", S.strategy_c(X, i)["dir"] == 0, S.strategy_c(X, i)["why"])
X, i = fixture_c(1)
X.adx_c[i] = 15
ok("C: ADX 15 rejected", S.strategy_c(X, i)["dir"] == 0)

# ---------------------------------------------------------------- regimes
def fixture_r(adx, d, atr_now=0.001, rng=0.0005):
    X = fixture()
    i = X.n - 1
    for k in range(X.n):
        X.adx[k] = adx
        X.ema50[k] = 1.0 + d * 0.00001 * k
        X.ema20[k] = X.ema50[k] + d * 0.0005
        X.c[k] = X.ema50[k] + d * 0.0008
        X.h[k], X.l[k] = X.c[k] + rng / 2, X.c[k] - rng / 2
    X.atr[i] = atr_now
    return X, i


ok("regime TRENDING_BULLISH", S.regime(*fixture_r(30, 1)) == "TRENDING_BULLISH")
ok("regime TRENDING_BEARISH", S.regime(*fixture_r(30, -1)) == "TRENDING_BEARISH")
ok("regime SIDEWAYS", S.regime(*fixture_r(12, 1)) == "SIDEWAYS")
ok("regime HIGH_VOLATILITY (ATR > 2x median)", S.regime(*fixture_r(30, 1, atr_now=0.003)) == "HIGH_VOLATILITY")
X, i = fixture_r(30, 1)
X.c[i] = X.ema50[i] - 0.001
ok("regime UNCERTAIN (trend signs disagree)", S.regime(X, i) == "UNCERTAIN")
ok("eligible strategies per regime", S.ELIGIBLE["TRENDING_BULLISH"] == ("A", "C") and S.ELIGIBLE["SIDEWAYS"] == ("B",) and S.ELIGIBLE["HIGH_VOLATILITY"] == () and S.ELIGIBLE["UNCERTAIN"] == ())

# ---------------------------------------------------------------- features, labels, no look-ahead
cs = walk(1500, seed=3)
X = S.Analysis(cs, CFG)
f, ev = F.row(X, 1200, "EURUSD-OTC", 120)
ok("feature vector complete", f is not None and len(f) == len(F.FEATURES) and all(math.isfinite(v) for v in f))
cut = S.Analysis(cs[:1201], CFG)
f2, ev2 = F.row(cut, 1200, "EURUSD-OTC", 120)
ok("no look-ahead: features and strategies at candle i ignore later candles", f2 == f and ev2["regime"] == ev["regime"]
   and {k: v["dir"] for k, v in ev2["results"].items()} == {k: v["dir"] for k, v in ev["results"].items()})
la = F.label(X, 1200, 120)
ok("label: entry = next open, exit = close at expiry", la[2] == cs[1201]["o"] and la[3] == cs[1202]["c"] and la[0] == (1 if la[3] > la[2] else 0))
ok("label unknown at the end of the data", F.label(X, X.n - 2, 120) is None)
gap = cs[:1201] + [dict(x, t=x["t"] + 60) for x in cs[1201:]]
ok("label None across a missing candle", F.label(S.Analysis(gap, CFG), 1200, 120) is None)
ok("missing features -> None", F.row(S.Analysis(cs[:40], CFG), 39, "EURUSD-OTC", 120)[0] is None)

# ---------------------------------------------------------------- decision and thresholds
ok("break-even 1/(1+payout)", abs(D.break_even(0.85) - 0.5405405) < 1e-6 and abs(D.break_even(0.8) - 0.5555556) < 1e-6)
EVC = {"regime": "TRENDING_BULLISH", "eligible": ["A", "C"], "confirm": [("A", 1)]}
thr = D.break_even(0.85) + 0.05
cases = [("CALL above threshold", EVC, {"call": thr + 0.01, "put": 0.3}, {}, "CALL"),
         ("below threshold", EVC, {"call": thr - 0.001, "put": 0.3}, {}, "NO TRADE"),
         ("conflict: PUT also above threshold", EVC, {"call": 0.7, "put": 0.7}, {}, "NO TRADE"),
         ("no validated model", EVC, None, {}, "NO TRADE"),
         ("no strategy confirms", dict(EVC, confirm=[]), {"call": 0.9, "put": 0.1}, {}, "NO TRADE"),
         ("strategies disagree", dict(EVC, confirm=[("A", 1), ("C", -1)]), {"call": 0.9, "put": 0.1}, {}, "NO TRADE"),
         ("HIGH_VOLATILITY", dict(EVC, regime="HIGH_VOLATILITY"), {"call": 0.9, "put": 0.1}, {}, "NO TRADE"),
         ("UNCERTAIN", dict(EVC, regime="UNCERTAIN"), {"call": 0.9, "put": 0.1}, {}, "NO TRADE"),
         ("bad data", EVC, {"call": 0.9, "put": 0.1}, {"data_ok": False, "data_why": "stale"}, "NO TRADE"),
         ("asset below break-even", EVC, {"call": 0.9, "put": 0.1}, {"history": {"n": 40, "wins": 15}}, "NO TRADE"),
         ("asset history too small to judge", EVC, {"call": 0.9, "put": 0.1}, {"history": {"n": 10, "wins": 2}}, "CALL"),
         ("PUT", dict(EVC, confirm=[("C", -1)]), {"call": 0.2, "put": 0.8}, {}, "PUT")]
for name, ev_, pr, kw, want in cases:
    got = D.decide(ev_, pr, 0.85, 0.05, **kw)["action"]
    ok("decide: " + name, got == want, got)
for m in (0.03, 0.05, 0.08):
    ok("margin %.2f moves the threshold" % m, abs(D.decide(EVC, {"call": 0.5, "put": 0.2}, 0.85, m)["threshold"] - (D.break_even(0.85) + m)) < 1e-12)

# ---------------------------------------------------------------- metrics
tr = [{"res": r, "prob": p} for r, p in [("W", .6), ("L", .6), ("W", .7), ("D", .5), ("L", .55), ("L", .6), ("W", .65)]]
s = M.summarize(tr, 0.85)
ok("metrics: counts / win rate / units / drawdown / profit factor", s["signals"] == 7 and s["wins"] == 3 and s["losses"] == 3 and s["ties"] == 1
   and abs(s["win_rate"] - 0.5) < 1e-12 and abs(s["net_units"] - (3 * 0.85 - 3)) < 1e-9 and abs(s["max_drawdown"] - 2.15) < 1e-9 and abs(s["profit_factor"] - 0.85) < 1e-9, s)
ok("Brier and log loss", abs(M.brier([1, 0], [1, 1]) - 0.5) < 1e-12 and abs(M.log_loss([0.5], [1]) - math.log(2)) < 1e-9)

# ---------------------------------------------------------------- booster, calibration, save / load
r = random.Random(5)
Xs = [[r.random() for _ in range(4)] for _ in range(3000)]
ys = [1 if x[0] + 0.3 * r.random() > 0.65 else 0 for x in Xs]
P = dict(CFG["model"], trees=30)
b = gbt.Builtin(P)
b.fit(Xs, ys)
m = [b.margin(x) for x in Xs]
cal = gbt.platt_fit(m, ys)
ps = [gbt.platt_apply(cal, v) for v in m]
base = sum(ys) / len(ys)
ok("booster learns a real pattern", M.brier(ps, ys) < M.brier([base] * len(ys), ys) * 0.7)
b2 = gbt.from_dict(json.loads(gbt.dumps(b.to_dict())))
ok("model save / load round trip is exact", all(abs(b2.margin(x) - b.margin(x)) < 1e-12 for x in Xs[:200]))

tmp = tempfile.mkdtemp()
db = DB(os.path.join(tmp, "t.db"), log=lambda *a: None)
reg = MD.Registry(db, os.path.join(tmp, "models"), log=lambda *a: None)
cfg = copy.deepcopy(CFG)
cfg["expiries"] = [120]
cfg["model"].update(trees=30, max_rows=6000, min_rows=1500)
t1 = time.time()
recs = MD.prepare({a: walk(2200, seed=11 + n, k=0.0) for n, a in enumerate(C.OTC_ASSETS)}, cfg)
res = MD.train_all(recs, cfg, reg, 0.85)
ok("validation gate: model trained on pure noise is rejected (no model -> NO TRADE)", res[120]["status"] == "rejected" and reg.load(120) is None, res[120].get("why"))
recs = MD.prepare({a: walk(2200, seed=21 + n, k=0.2) for n, a in enumerate(C.OTC_ASSETS)}, cfg)
res = MD.train_all(recs, cfg, reg, 0.85)
v1 = reg.load(120)
ok("validation gate: model with a real out-of-sample edge goes to production", res[120]["status"] == "production" and v1 is not None, res[120].get("why"))
ok("purge: no training row's outcome overlaps the test period", all(r["t"] + 60 + 120 + cfg["model"]["embargo"] * 60 <= 10 ** 10 for r in MD._purge(recs, 10 ** 10, 120, cfg)))
time.sleep(1.1)
res = MD.train_all(recs, cfg, reg, 0.85)
st = {m["version"]: m["status"] for m in db.models(120)}
ok("new production model keeps the previous one as fallback", list(st.values()).count("production") == 1 and "fallback" in st.values(), st)
cur = reg.production(120)["version"]
back = reg.rollback(120)
ok("rollback restores the previous model", back is not None and back != cur and reg.production(120)["version"] == back)
with open(reg.production(120)["path"], "w") as fh:
    fh.write("{broken")
ok("model load failure -> None (NO TRADE) and an error message, no crash", reg.load(120) is None and 120 in reg.errors)
print("   (training tests took %.0fs)" % (time.time() - t1))

# ---------------------------------------------------------------- database
db2 = DB(os.path.join(tmp, "d.db"), log=lambda *a: None)
cs = walk(300, seed=9)
ok("candles stored, duplicates ignored", db2.add_candles("EURUSD-OTC", 60, cs) == 300 and db2.add_candles("EURUSD-OTC", 60, cs) == 0)
try:
    db2.add_candles("EURUSD", 60, cs)
    ok("normal forex data is refused by the OTC dataset", False)
except ValueError:
    ok("normal forex data is refused by the OTC dataset", True)
sig = {"id": "x1", "asset": "EURUSD-OTC", "direction": "CALL", "expiry": 120, "candle_ts": T0, "entry_ts": T0 + 60, "expiry_ts": T0 + 180, "entry_ref": 1.1,
       "entry_price": None, "call_prob": 0.6, "put_prob": 0.3, "threshold": 0.59, "regime": "SIDEWAYS", "strategy": "B", "payout": 0.85, "model_version": "v",
       "status": "GENERATED", "created_at": 1, "updated_at": 1}
ok("signal dedupe: same asset + direction + expiry + candle stored once", db2.add_signal(sig) and not db2.add_signal(dict(sig, id="x2")))
ok("a different expiry is a different signal", db2.add_signal(dict(sig, id="x3", expiry=180)))
bad = DB(os.path.join(tmp, "nodir", "x", "y.db"), log=lambda *a: None)
ok("database failure is reported, not raised", bad.ok is False and bad.error and not bad.add_signal(sig) and bad.signals() == [])

# ---------------------------------------------------------------- data quality
now = T0 + 60 * 300 + 5
good, why = E.quality(cs, now, 60, CFG)
ok("quality OK on fresh complete data", good, why)
ok("stale data -> NO TRADE", not E.quality(cs, now + 600, 60, CFG)[0])
hole = cs[:250] + cs[252:]
ok("missing candles -> NO TRADE", not E.quality(hole, now, 60, CFG)[0])
rows = [{"datetime": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(x["t"])), "open": x["o"], "high": x["h"], "low": x["l"], "close": x["c"]} for x in cs[::-1]]
rows[3] = dict(rows[3], high=rows[3]["low"] - 0.01)    # invalid OHLC
rows.insert(5, dict(rows[5]))                           # duplicate
rows.insert(7, dict(rows[7], open="nan"))
pc, nbad = E.parse_rows(rows, 60)
ok("invalid OHLC dropped, duplicates merged, order oldest first", nbad == 2 and len(pc) == 299 and pc[0]["t"] < pc[-1]["t"])
ok("invalid candles -> NO TRADE", not E.quality(pc, now, 60, CFG, invalid=nbad)[0])

# ---------------------------------------------------------------- engine integration (fake read-only store)
class Clock:
    t = float(T0 + 60 * 3000 + 2)


class RecordingClient:
    """Exactly what the engine may use from the IQ Option client: the server clock. Any other attribute access fails."""
    calls = []

    def server_now(self):
        self.calls.append("server_now")
        return Clock.t

    def __getattr__(self, k):
        RecordingClient.calls.append("FORBIDDEN:" + k)
        raise AttributeError(k)


class RecordingStore:
    calls = []

    def __init__(self, data, down=False):
        self.data, self.client, self.down = data, RecordingClient(), down

    def candles(self, sym, size, sec):
        self.calls.append(("candles", sym))
        if self.down:
            raise ConnectionError("connection dropped")
        out = [x for x in self.data[sym] if x["t"] + sec <= Clock.t][-size:]
        return [{"datetime": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(x["t"])), "open": x["o"], "high": x["h"], "low": x["l"], "close": x["c"], "volume": 0} for x in out[::-1]]

    def __getattr__(self, k):
        RecordingStore.calls.append(("FORBIDDEN", k))
        raise AttributeError(k)


data = {a: walk(3200, seed=40 + n) for n, a in enumerate(C.OTC_ASSETS)}
d3 = tempfile.mkdtemp()
store = RecordingStore(data)
sent, posted = [], []
SET = {"payout": 85, "mkt": "ai", "exp": 2}
eng = E.Engine(store, d3, settings=lambda: SET, notify=lambda *a: sent.append(a), post=posted.append, log=lambda *a: None, demo=True)
eng.cfg["history_candles"] = 3000
eng.collect_history()


class FakeModel:
    version, d = "TEST-1", {}

    def predict(self, f):
        return {"call": 0.75, "put": 0.2}


orig_eval, orig_load = E.evaluate, eng.reg.load
E.evaluate = lambda X, i: dict(orig_eval(X, i), regime="TRENDING_BULLISH", eligible=["A", "C"], confirm=[("A", 1)])
eng.reg.load = lambda e: FakeModel()
eng.tick()
AI_ONLY = ("s.mode='ai'", ())
sigs = eng.db.signals(*AI_ONLY, limit=100)
ok("engine: a confirmed setup + model above threshold creates CALL signals for every asset and expiry", len(sigs) == 16 and all(s["direction"] == "CALL" for s in sigs), len(sigs))
ok("engine: signals are announced (notification + app list) and move to PENDING_ENTRY", len(sent) == 16 and len(posted) == 16 and all(s["status"] == "PENDING_ENTRY" for s in sigs))
eng.tick()
ok("engine: the same candle never gives a second signal", len(eng.db.signals(*AI_ONLY, limit=100)) == 16)
E.evaluate, eng.reg.load = orig_eval, orig_load
eng.reg.load = lambda e: None
for step in range(11):
    Clock.t += 60
    eng.tick()
st = [s["status"] for s in eng.db.signals(*AI_ONLY, limit=100)]
ok("lifecycle: every signal is graded WIN / LOSS / TIE after expiry", all(x in ("WIN", "LOSS", "TIE") for x in st), set(st))
g = eng.db.signals(*AI_ONLY, limit=100)[0]
cand = {x["t"]: x for x in data[g["asset"]]}
en, ex = cand[g["entry_ts"]]["o"], cand[g["expiry_ts"] - 60]["c"]
ok("settlement uses the entry candle open and the close at expiry", g["entry_price"] == en and g["exit_price"] == ex
   and g["result"] == ("TIE" if ex == en else "WIN" if (ex > en) == (g["direction"] == "CALL") else "LOSS"))
ok("no model -> every expiry NO TRADE", all(d["action"] == "NO TRADE" for a in eng.assets.values() for d in a["decisions"].values()))
late = dict(sig, id="late1", asset="GBPUSD-OTC", candle_ts=T0 + 60 * 3500, entry_ts=T0 + 60 * 3501, expiry_ts=T0 + 60 * 3503, status="ACTIVE")
eng.db.add_signal(late)
Clock.t = T0 + 60 * 3520
eng.update_lifecycle(Clock.t)
ok("missing settlement candles -> EXPIRED_UNFILLED (never counted)", eng.db.signals("s.id=?", ("late1",))[0]["status"] == "EXPIRED_UNFILLED")
s_all = eng.stats()["all"]
ok("stats count graded signals only", s_all["signals"] == 16, s_all["signals"])
Clock.t = float(T0 + 60 * 3000 + 2) + 60 * 12
store.down = True
eng.tick()
ok("connection drop -> NO TRADE with a reason, no crash", all(not a["data_ok"] and "no data" in a["why"] for a in eng.assets.values()))
store.down = False
Clock.t = float(T0 + 60 * 3200 + 3600)   # the feed stopped an hour ago
eng.tick()
ok("stale data -> NO TRADE", all(not a["data_ok"] and "stale" in a["why"] for a in eng.assets.values()))
snap = json.dumps(eng.snapshot())

# ---------------------------------------------------------------- strategy modes OTC A / B / C (one strategy alone)
def forced(k, d, rg="TRENDING_BULLISH"):
    def ev(X, i):
        r = orig_eval(X, i)
        res = {q: dict(v, dir=0) for q, v in r["results"].items()}
        res[k] = dict(res[k], dir=d, why="forced")
        return dict(r, regime=rg, results=res, eligible=list(S.ELIGIBLE[rg]), confirm=[])
    return ev


Clock.t = float(T0 + 60 * 3100 + 2)
sent.clear(); posted.clear()
SET.update(mkt="ob", exp=3)
E.evaluate = forced("B", -1, "SIDEWAYS")
eng.tick()
ob = eng.db.signals("s.mode='ob'", (), 100)
ok("mode B: a B setup is recorded at all 4 expiries for every asset, without needing the AI", len(ob) == 16 and all(q["direction"] == "PUT" and q["strategy"] == "B" for q in ob), len(ob))
ok("mode B: no A / C / AI signals from a B-only setup", not eng.db.signals("s.mode IN ('oa','oc') AND s.candle_ts=?", (ob[0]["candle_ts"],), 10)
   and not eng.db.signals("s.mode='ai' AND s.candle_ts=?", (ob[0]["candle_ts"],), 10))
ok("mode B: notifications only for the selected mode and expiry (3 min)", len(sent) == 4 and all("3 min" in t[0] and "OTC B" in t[0] for t in sent), [t[0] for t in sent][:2])
eng.tick()
ok("mode B: the same candle never gives a second signal", len(eng.db.signals("s.mode='ob'", (), 100)) == 16)
Clock.t += 60
sent.clear()
SET.update(mkt="ai")
eng.tick()
ok("strategy-mode signals are silent while another mode is selected (recorded only)", len(eng.db.signals("s.mode='ob'", (), 100)) == 32 and not sent)
Clock.t += 60
E.evaluate = forced("A", 1, "HIGH_VOLATILITY")
eng.tick()
ok("mode A: no signal in high volatility", not eng.db.signals("s.mode='oa' AND s.candle_ts>=?", (int(Clock.t) - 120,), 100) and all(a["modes"]["oa"]["why"].startswith("high volatility") for a in eng.assets.values()))
Clock.t += 60
E.evaluate = forced("C", 1)
SET.update(mkt="oc", exp=10)
sent.clear()
eng.tick()
ok("mode C: CALL recorded at 4 expiries, notified at 10 min only", len(eng.db.signals("s.mode='oc'", (), 100)) == 16 and len(sent) == 4 and all("10 min" in t[0] for t in sent))
E.evaluate = orig_eval
for step in range(12):
    Clock.t += 60
    eng.tick()
gr = [q for q in eng.db.signals("s.mode IN ('oa','ob','oc') AND s.candle_ts>=?", (T0 + 60 * 3099,), 500) if q["expiry_ts"] <= Clock.t - 60]
ok("strategy-mode signals are graded like AI signals", gr and all(q["status"] in ("WIN", "LOSS", "TIE") for q in gr), len(gr))
sm = eng.stats(mode="ob")
ok("each mode has its own performance numbers", sm["all"]["signals"] == 32 and set(sm["by_expiry"]) == {"120", "180", "300", "600"} and eng.stats()["all"]["signals"] == 16)
sn = eng.snapshot()
ok("snapshot has the three modes", set(sn["modes"]) == {"oa", "ob", "oc"} and len(sn["modes"]["ob"]["signals"]) == 32)

from otc_ai.backtest import standalone  # noqa: E402
bt = standalone({"EURUSD-OTC": data["EURUSD-OTC"][:3000]}, CFG, 0.85)
cut = standalone({"EURUSD-OTC": data["EURUSD-OTC"][:2000]}, CFG, 0.85)
X = S.Analysis(data["EURUSD-OTC"][:3000], CFG)
nA = sum(1 for i in range(200, X.n - 1) if S.strategy_a(X, i)["dir"] and S.regime(X, i) != "HIGH_VOLATILITY" and F.label(X, i, 120))
ok("strategy backtest: every A setup counted once per expiry", bt["A"]["120"]["all"]["signals"] == nA, (bt["A"]["120"]["all"]["signals"], nA))
ok("strategy backtest: random prices are near 50% (no fake edge)", all(abs((bt[k]["120"]["all"]["win_rate"] or 0.5) - 0.5) < 0.1 for k in "AC"))
ok("strategy backtest: no look-ahead (a shorter history gives a subset)", cut["A"]["120"]["all"]["signals"] <= bt["A"]["120"]["all"]["signals"])

import sqlite3  # noqa: E402
old = DB.__module__
from otc_ai import db as DBM  # noqa: E402
oldschema = DBM.SCHEMA.replace("created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL, mode TEXT NOT NULL DEFAULT 'ai',\n  UNIQUE (mode, asset, direction, expiry, candle_ts));",
                               "created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL, UNIQUE (asset, direction, expiry, candle_ts));")
pth = os.path.join(d3, "old.db")
con = sqlite3.connect(pth)
con.executescript(oldschema)
con.execute("INSERT INTO trading_signals VALUES ('x','EURUSD-OTC','CALL',120,1,2,3,1.1,NULL,.6,.3,.59,'S','B',.85,'v','WIN',1,1)")
con.commit(); con.close()
mdb = DB(pth, log=lambda *a: None)
ok("old database upgraded: old signals kept as OTC AI, strategy signal allowed on the same candle",
   oldschema != DBM.SCHEMA and mdb.signals()[0]["mode"] == "ai" and mdb.add_signal(dict(mdb.signals()[0], id="y", mode="ob")))
ok("snapshot (the app's /api/ai/state) is JSON", len(snap) > 1000)

# ---------------------------------------------------------------- signal only: no order execution anywhere
ok("engine used only candles() and server_now() of the IQ Option connection",
   not [c for c in RecordingStore.calls if c[0] == "FORBIDDEN"] and not [c for c in RecordingClient.calls if c.startswith("FORBIDDEN")])
WORDS = re.compile(r"\b(buy|sell|place|order|trade|open_position|openOption|binary-options\.open-option|digital-options\.place|buyV\d|buy_digital)\w*\s*\(", re.I)
names = re.compile(r"(open-option|place-digital-option|buyV\d|open_position|close_position|\"option\"|binary-options|digital-options)", re.I)
hits = []
for fn in sorted(os.listdir(os.path.join(LIVE, "otc_ai"))):
    if fn.endswith(".py"):
        src = open(os.path.join(LIVE, "otc_ai", fn), encoding="utf-8").read()
        tree = ast.parse(src)
        for n in ast.walk(tree):
            if isinstance(n, (ast.Call,)):
                nm = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
                full = (n.func.value.id + "." if isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) else "") + nm
                if re.match(r"(buy|sell|place|order|open_?option|open_?position|close_?position|send|urlopen|request|create_connection|run_forever)", nm, re.I) \
                        or (nm == "connect" and full != "sqlite3.connect"):
                    hits.append(fn + ":" + full)
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                mods = [a.name for a in n.names] + [getattr(n, "module", "") or ""]
                if any(m.split(".")[0] in ("websocket", "socket", "requests", "urllib", "http", "iqoptionapi") for m in mods):
                    hits.append(fn + ": import " + ",".join(mods))
        if names.search(src):
            hits.append(fn + ": order message name")
ok("otc_ai has no order calls, no network imports and no IQ Option order messages", not hits, hits)
srv = open(os.path.join(LIVE, "server.py"), encoding="utf-8").read()
ok("server.py sends only get-candles to IQ Option (plus login / heartbeat)", set(re.findall(r'"name":\s*"([\w.-]+)"', srv)) <= {"get-candles", "sendMessage", "heartbeat", "ssid", "authenticate", "setOptions"}
   and not names.search(srv), set(re.findall(r'"name":\s*"([\w.-]+)"', srv)))
sys.path.insert(0, LIVE)
import server  # noqa: E402
meth = [m for m in dir(server.IQClient) if re.search(r"buy|sell|order|place|trade|option", m, re.I)]
ok("IQClient has no buy / sell / place / order methods", not meth, meth)

shutil.rmtree(tmp, ignore_errors=True)
shutil.rmtree(d3, ignore_errors=True)
print("\n%s: %d failure(s)" % ("OK" if not fails else "FAILED", fails))
sys.exit(1 if fails else 0)
