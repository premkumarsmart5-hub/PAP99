"""Strategy A (EMA trend pullback), B (Bollinger mean reversion), C (support/resistance breakout retest) and the
market-regime classifier. All are evaluated on the CLOSED candle i using candles 0..i only.
Each returns {"dir": 1 (CALL) / -1 (PUT) / 0 (none), "why": text, "checks": {name: bool}}."""
from . import indicators as ind
from .indicators import ok


class Analysis:
    """All indicator series for one asset's closed candles, computed once."""

    def __init__(self, candles, cfg):
        self.cfg = cfg
        self.t = [x["t"] for x in candles]
        self.o = [x["o"] for x in candles]
        self.h = [x["h"] for x in candles]
        self.l = [x["l"] for x in candles]
        self.c = [x["c"] for x in candles]
        self.n = len(candles)
        A, B, C = cfg["strategy_a"], cfg["strategy_b"], cfg["strategy_c"]
        h, l, c = self.h, self.l, self.c
        self.ema20, self.ema50 = ind.ema(c, A["ema_fast"]), ind.ema(c, A["ema_slow"])
        self.rsi = ind.rsi(c, A["rsi"])
        self.atr = ind.atr(h, l, c, A["atr"])
        self.adx, self.pdi, self.ndi = ind.adx(h, l, c, A["adx"])
        self.rsi_b = self.rsi if B["rsi"] == A["rsi"] else ind.rsi(c, B["rsi"])
        self.adx_b = self.adx if B["adx"] == A["adx"] else ind.adx(h, l, c, B["adx"])[0]
        self.bb_mid, self.bb_up, self.bb_lo, self.bb_bw = ind.bollinger(c, B["bb"], B["bb_dev"])
        self.stk, self.std = ind.stochastic(h, l, c, B["stoch_k"], B["stoch_smooth"], B["stoch_d"])
        self.macd, self.macd_sig, self.macd_hist = ind.macd(c)
        self.ema20_c = self.ema20 if C["ema_fast"] == A["ema_fast"] else ind.ema(c, C["ema_fast"])
        self.ema50_c = self.ema50 if C["ema_slow"] == A["ema_slow"] else ind.ema(c, C["ema_slow"])
        self.atr_c = self.atr if C["atr"] == A["atr"] else ind.atr(h, l, c, C["atr"])
        self.adx_c = self.adx if C["adx"] == A["adx"] else ind.adx(h, l, c, C["adx"])[0]

    def bullish(self, i):
        return self.c[i] > self.o[i]

    def bearish(self, i):
        return self.c[i] < self.o[i]


def _res(d, why, checks):
    return {"dir": d, "why": why, "checks": checks}


def strategy_a(X, i):
    """EMA trend pullback."""
    P = X.cfg["strategy_a"]
    need = max(P["ema_slow"] + P["slope_len"], P["cross_stable"] + P["ema_slow"]) + 2
    if i < need or not ok(X.ema20[i], X.ema50[i], X.ema50[i - P["slope_len"]], X.adx[i], X.rsi[i], X.atr[i]):
        return _res(0, "A: not enough data", {})
    if X.adx[i] < P["adx_no_trade"]:
        return _res(0, "A: ADX below %g (no trend)" % P["adx_no_trade"], {"adx": False})
    rng = X.h[i] - X.l[i]
    if rng > P["abnormal_atr"] * X.atr[i]:
        return _res(0, "A: abnormal volatility on the candle", {"normal": False})
    crossed = any((X.ema20[k] - X.ema50[k]) * (X.ema20[k - 1] - X.ema50[k - 1]) <= 0 for k in range(i - P["cross_stable"] + 1, i + 1))
    if crossed:
        return _res(0, "A: EMA 20/50 crossed recently (unstable)", {"stable": False})
    best = None
    for d in (1, -1):
        e20, e50, a = X.ema20, X.ema50, X.atr[i]
        lb = range(i - P["pullback_len"], i)
        ch = {
            "ema_order": (e20[i] - e50[i]) * d > 0,
            "ema50_slope": (e50[i] - e50[i - P["slope_len"]]) * d > 0,
            "adx": X.adx[i] > P["adx_min"],
            "rsi": P["rsi_lo"] <= X.rsi[i] <= P["rsi_hi"] if d > 0 else 100 - P["rsi_hi"] <= X.rsi[i] <= 100 - P["rsi_lo"],
            "pullback": any((X.l[k] <= e20[k] + P["pullback_atr"] * a) if d > 0 else (X.h[k] >= e20[k] - P["pullback_atr"] * a) for k in lb),
            "confirm_candle": X.bullish(i) if d > 0 else X.bearish(i),
            "beyond_prev": X.c[i] > X.h[i - 1] if d > 0 else X.c[i] < X.l[i - 1],
            "side_of_ema50": all((X.c[k] - e50[k]) * d > 0 for k in range(i - P["pullback_len"], i + 1)),
        }
        if all(ch.values()):
            return _res(d, "A: trend pullback " + ("CALL" if d > 0 else "PUT") + " confirmed", ch)
        if best is None or sum(ch.values()) > sum(best[1].values()):
            best = (d, ch)
    miss = [k for k, v in best[1].items() if not v]
    return _res(0, "A: no " + ("CALL" if best[0] > 0 else "PUT") + " (" + ", ".join(miss) + ")", best[1])


def strategy_b(X, i):
    """Bollinger Band mean reversion."""
    P = X.cfg["strategy_b"]
    if i < P["bb"] + 30 or not ok(X.bb_up[i], X.bb_lo[i], X.bb_up[i - 1], X.rsi_b[i], X.rsi_b[i - 1], X.stk[i], X.std[i],
                                   X.stk[i - 1], X.std[i - 1], X.adx_b[i]):
        return _res(0, "B: not enough data", {})
    best = None
    for d in (1, -1):
        rng = X.h[i] - X.l[i]
        wick = (min(X.o[i], X.c[i]) - X.l[i]) if d > 0 else (X.h[i] - max(X.o[i], X.c[i]))
        ch = {
            "band_touch": (X.l[i] <= X.bb_lo[i] or X.l[i - 1] <= X.bb_lo[i - 1]) if d > 0 else (X.h[i] >= X.bb_up[i] or X.h[i - 1] >= X.bb_up[i - 1]),
            "rsi": min(X.rsi_b[i], X.rsi_b[i - 1]) < P["rsi_low"] if d > 0 else max(X.rsi_b[i], X.rsi_b[i - 1]) > P["rsi_high"],
            "stoch_cross": (X.stk[i - 1] <= X.std[i - 1] and X.stk[i] > X.std[i] and min(X.stk[i - 1], X.std[i - 1]) < P["stoch_low"]) if d > 0
            else (X.stk[i - 1] >= X.std[i - 1] and X.stk[i] < X.std[i] and max(X.stk[i - 1], X.std[i - 1]) > P["stoch_high"]),
            "rejection_candle": (X.bullish(i) if d > 0 else X.bearish(i)) and rng > 0 and wick >= P["wick_min"] * rng,
            "close_inside": X.c[i] > X.bb_lo[i] if d > 0 else X.c[i] < X.bb_up[i],
            "adx_low": X.adx_b[i] < P["adx_max"],
        }
        if all(ch.values()):
            return _res(d, "B: band reversion " + ("CALL" if d > 0 else "PUT") + " confirmed", ch)
        if best is None or sum(ch.values()) > sum(best[1].values()):
            best = (d, ch)
    miss = [k for k, v in best[1].items() if not v]
    return _res(0, "B: no " + ("CALL" if best[0] > 0 else "PUT") + " (" + ", ".join(miss) + ")", best[1])


def strategy_c(X, i):
    """Support / resistance breakout and retest. The level is the highest high (lowest low) of the `lookback`
    completed candles before the breakout candle."""
    P = X.cfg["strategy_c"]
    L, W = P["lookback"], P["retest_within"]
    if i < L + W + 2 or not ok(X.atr_c[i], X.ema20_c[i], X.ema50_c[i], X.adx_c[i]):
        return _res(0, "C: not enough data", {})
    for d in (1, -1):
        for j in range(i - 1, i - W - 1, -1):           # breakout candle j, then retest/confirmation up to W candles later
            if not ok(X.atr_c[j]):
                continue
            lvl = max(X.h[j - L:j]) if d > 0 else min(X.l[j - L:j])
            broke = (X.c[j] - lvl) * d >= P["break_atr"] * X.atr_c[j]
            if not broke:
                continue
            # only the first close beyond the level counts as the breakout
            if (X.c[j - 1] - (max(X.h[j - 1 - L:j - 1]) if d > 0 else min(X.l[j - 1 - L:j - 1]))) * d >= P["break_atr"] * X.atr_c[j - 1]:
                continue
            ch = {"breakout": True,
                  "normal_breakout": (X.h[j] - X.l[j]) <= P["abnormal_atr"] * X.atr_c[j],
                  "held_level": all((X.c[k] - lvl) * d >= 0 for k in range(j + 1, i + 1)),
                  "retest": any(((X.l[k] <= lvl + P["retest_atr"] * X.atr_c[k]) if d > 0 else (X.h[k] >= lvl - P["retest_atr"] * X.atr_c[k])) for k in range(j + 1, i + 1)),
                  "confirm_candle": X.bullish(i) if d > 0 else X.bearish(i),
                  "ema_order": (X.ema20_c[i] - X.ema50_c[i]) * d > 0,
                  "adx": X.adx_c[i] > P["adx_min"]}
            # one signal per breakout: the first candle that completes all checks
            first = all(ch.values()) and not any(_c_done(X, j, k, lvl, d, P) for k in range(j + 1, i))
            if first:
                return _res(d, "C: breakout retest " + ("CALL" if d > 0 else "PUT") + " confirmed (level %.6g)" % lvl, ch)
            if not ch["normal_breakout"] or not ch["held_level"]:
                return _res(0, "C: " + ("abnormal breakout candle" if not ch["normal_breakout"] else "false breakout / failed retest"), ch)
            if all(ch.values()):
                return _res(0, "C: this breakout was already signalled", ch)
            miss = [k for k, v in ch.items() if not v]
            return _res(0, "C: waiting (" + ", ".join(miss) + ")", ch)
    return _res(0, "C: no recent breakout", {"breakout": False})


def _c_done(X, j, k, lvl, d, P):
    """Did candle k (between the breakout and now) already complete the setup?"""
    return (all((X.c[m] - lvl) * d >= 0 for m in range(j + 1, k + 1))
            and any(((X.l[m] <= lvl + P["retest_atr"] * X.atr_c[m]) if d > 0 else (X.h[m] >= lvl - P["retest_atr"] * X.atr_c[m])) for m in range(j + 1, k + 1))
            and (X.bullish(k) if d > 0 else X.bearish(k)) and (X.ema20_c[k] - X.ema50_c[k]) * d > 0 and ok(X.adx_c[k]) and X.adx_c[k] > P["adx_min"])


def regime(X, i):
    """TRENDING_BULLISH / TRENDING_BEARISH / SIDEWAYS / HIGH_VOLATILITY / UNCERTAIN at the close of candle i."""
    R = X.cfg["regime"]
    if i < max(R["vol_window"], 60) or not ok(X.adx[i], X.atr[i], X.ema20[i], X.ema50[i], X.ema50[i - R["slope_len"]]):
        return "UNCERTAIN"
    w = [a for a in X.atr[i - R["vol_window"] + 1:i + 1] if ok(a)]
    med = sorted(w)[len(w) // 2] if w else 0
    if med > 0 and (X.atr[i] > R["vol_ratio"] * med or (X.h[i] - X.l[i]) > R["range_atr"] * X.atr[i]):
        return "HIGH_VOLATILITY"
    slope = X.ema50[i] - X.ema50[i - R["slope_len"]]
    if X.adx[i] >= R["adx_trend"]:
        if X.ema20[i] > X.ema50[i] and slope > 0 and X.c[i] > X.ema50[i]:
            return "TRENDING_BULLISH"
        if X.ema20[i] < X.ema50[i] and slope < 0 and X.c[i] < X.ema50[i]:
            return "TRENDING_BEARISH"
        return "UNCERTAIN"
    if X.adx[i] < R["adx_sideways"]:
        return "SIDEWAYS"
    return "UNCERTAIN"


ELIGIBLE = {"TRENDING_BULLISH": ("A", "C"), "TRENDING_BEARISH": ("A", "C"), "SIDEWAYS": ("B",), "HIGH_VOLATILITY": (), "UNCERTAIN": ()}
STRATS = {"A": strategy_a, "B": strategy_b, "C": strategy_c}
NAMES = {"A": "EMA trend pullback", "B": "Bollinger mean reversion", "C": "S/R breakout retest"}


def evaluate(X, i):
    """Regime, every strategy's result and the eligible confirmations at candle i."""
    rg = regime(X, i)
    res = {k: f(X, i) for k, f in STRATS.items()}
    elig = ELIGIBLE[rg]
    conf = [(k, res[k]["dir"]) for k in elig if res[k]["dir"]]
    return {"regime": rg, "results": res, "eligible": list(elig), "confirm": conf}
