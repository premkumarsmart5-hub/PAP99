"""Feature vector for the closed candle i (candles 0..i only). Price-based values are divided by ATR so that assets
with different prices are comparable. A row with any missing value is never used (training skips it, live = NO TRADE)."""
import math
from datetime import datetime, timezone

from . import config as C
from .indicators import ok
from .strategies import evaluate

FEATURES = (["ema20_dist", "ema50_dist", "ema20_slope", "ema50_slope", "ema_sep",
             "rsi", "macd", "macd_hist", "stoch_k", "stoch_d",
             "atr_pct", "atr_ratio", "bb_bandwidth",
             "body_ratio", "upper_wick", "lower_wick", "prev_high_dist", "prev_low_dist", "res_dist", "sup_dist",
             "higher_highs", "lower_lows", "breakout", "pullback",
             "strat_a", "strat_b", "strat_c"]
            + ["regime_" + r.lower() for r in C.REGIMES]
            + ["asset_" + a.lower().replace("-", "_") for a in C.OTC_ASSETS]
            + ["timeframe", "expiry", "hour_sin", "hour_cos", "time_bucket"])


def row(X, i, asset, expiry, ev=None):
    """(feature list or None, evaluation). None when the data is not enough for every feature."""
    ev = ev or evaluate(X, i)
    if i < 60:
        return None, ev
    a, c = X.atr[i], X.c[i]
    vals = [X.ema20[i], X.ema50[i], X.ema20[i - 5], X.ema50[i - 5], X.rsi[i], X.macd[i], X.macd_hist[i], X.stk[i], X.std[i], a, X.bb_bw[i]]
    if not ok(*vals) or a <= 0:
        return None, ev
    aw = [x for x in X.atr[i - 49:i + 1] if ok(x)]
    rng = X.h[i] - X.l[i]
    hi30, lo30 = max(X.h[i - 30:i]), min(X.l[i - 30:i])
    res = ev["results"]
    hour = datetime.fromtimestamp(X.t[i], timezone.utc).hour + datetime.fromtimestamp(X.t[i], timezone.utc).minute / 60
    f = [(c - X.ema20[i]) / a, (c - X.ema50[i]) / a, (X.ema20[i] - X.ema20[i - 5]) / a, (X.ema50[i] - X.ema50[i - 5]) / a, (X.ema20[i] - X.ema50[i]) / a,
         X.rsi[i], X.macd[i] / a, X.macd_hist[i] / a, X.stk[i], X.std[i],
         a / c * 1e4, a / (sum(aw) / len(aw)), X.bb_bw[i] * 1e4,
         (c - X.o[i]) / rng if rng > 0 else 0.0,
         (X.h[i] - max(X.o[i], c)) / rng if rng > 0 else 0.0,
         (min(X.o[i], c) - X.l[i]) / rng if rng > 0 else 0.0,
         (c - X.h[i - 1]) / a, (c - X.l[i - 1]) / a, (hi30 - c) / a, (c - lo30) / a,
         sum(1 for k in range(i - 4, i + 1) if X.h[k] > X.h[k - 1]), sum(1 for k in range(i - 4, i + 1) if X.l[k] < X.l[k - 1]),
         1 if c > hi30 else -1 if c < lo30 else 0,
         1 if res["A"]["checks"].get("pullback") and X.ema20[i] > X.ema50[i] else -1 if res["A"]["checks"].get("pullback") else 0,
         res["A"]["dir"], res["B"]["dir"], res["C"]["dir"]]
    f += [1 if ev["regime"] == r else 0 for r in C.REGIMES]
    f += [1 if asset == x else 0 for x in C.OTC_ASSETS]
    f += [X.cfg["candle_sec"], expiry, math.sin(2 * math.pi * hour / 24), math.cos(2 * math.pi * hour / 24), int(hour // 4)]
    if not ok(*f):
        return None, ev
    return f, ev


def label(X, i, expiry):
    """Outcome of a trade signalled at the close of candle i: entry = open of candle i+1 (the entry reference quote),
    settlement = close of the candle that ends at entry + expiry. None when a candle in between is missing (a gap)
    or the future is not known yet. Returns (call_win, put_win, entry, exit) with ties as (0, 0)."""
    sec = X.cfg["candle_sec"]
    h = expiry // sec
    j = i + h
    if j >= X.n or X.t[j] - X.t[i] != h * sec:
        return None
    entry, exit_ = X.o[i + 1], X.c[j]
    return (1 if exit_ > entry else 0, 1 if exit_ < entry else 0, entry, exit_)
