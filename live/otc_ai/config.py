"""All engine settings in one place. Every value can be changed in live/otc_ai_config.json (created on first run)."""
import copy
import json
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_FILE = os.path.join(HERE, "otc_ai_config.json")

OTC_ASSETS = ["EURUSD-OTC", "EURJPY-OTC", "GBPUSD-OTC", "USDJPY-OTC"]   # OTC only: never mixed with normal forex data
EXPIRIES = [120, 180, 300, 600]                                         # seconds
MODEL_NAMES = {120: "OTC_AI_2M", 180: "OTC_AI_3M", 300: "OTC_AI_5M", 600: "OTC_AI_10M"}
REGIMES = ["TRENDING_BULLISH", "TRENDING_BEARISH", "SIDEWAYS", "HIGH_VOLATILITY", "UNCERTAIN"]

DEFAULTS = {
    "candle_sec": 60,
    "assets": OTC_ASSETS,
    "expiries": EXPIRIES,
    "strategy_a": {"ema_fast": 20, "ema_slow": 50, "adx": 14, "rsi": 14, "atr": 14, "adx_min": 20, "adx_no_trade": 18,
                   "rsi_lo": 50, "rsi_hi": 68, "slope_len": 5, "pullback_len": 3, "pullback_atr": 0.10,
                   "cross_stable": 10, "abnormal_atr": 3.0},
    "strategy_b": {"bb": 20, "bb_dev": 2.0, "rsi": 14, "stoch_k": 5, "stoch_smooth": 3, "stoch_d": 3, "adx": 14, "atr": 14,
                   "rsi_low": 30, "rsi_high": 70, "stoch_low": 20, "stoch_high": 80, "adx_max": 22, "wick_min": 0.30},
    "strategy_c": {"lookback": 30, "atr": 14, "ema_fast": 20, "ema_slow": 50, "adx": 14, "break_atr": 0.15,
                   "retest_within": 5, "retest_atr": 0.10, "adx_min": 18, "abnormal_atr": 3.0},
    "regime": {"adx_trend": 20, "adx_sideways": 20, "slope_len": 5, "vol_ratio": 2.0, "vol_window": 100, "range_atr": 4.0},
    "model": {"trees": 60, "depth": 3, "eta": 0.1, "lambda": 1.0, "gamma": 0.0, "min_child_weight": 5.0, "subsample": 0.7,
              "colsample": 0.7, "bins": 16, "max_rows": 12000, "folds": 4, "calib_frac": 0.2, "embargo": 5, "seed": 7,
              "use_xgboost": True, "min_rows": 1500},
    "decision": {"margin": 0.05, "margins_tested": [0.03, 0.05, 0.08], "min_asset_n": 30, "entry_window_sec": 15,
                 "stale_sec": 150, "check_candles": 120},
    "retrain": {"hour_utc": 3, "min_new_rows": 500},
    "monitor": {"window": 50},
    "history_candles": 10000,
    "notify": True,
}


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = _merge(out[k], v)
        elif k in out and type(v) in (int, float, bool, list, str) and (isinstance(out[k], (int, float)) == isinstance(v, (int, float))):
            out[k] = v
    return out


def load(path=CONFIG_FILE):
    """Defaults, overridden by otc_ai_config.json. A broken file falls back to the defaults (never to nothing)."""
    over = {}
    try:
        with open(path, encoding="utf-8") as f:
            over = json.load(f)
    except (OSError, ValueError):
        over = {}
    cfg = _merge(DEFAULTS, over if isinstance(over, dict) else {})
    cfg["assets"] = [a for a in cfg["assets"] if a in OTC_ASSETS] or list(OTC_ASSETS)   # OTC assets only
    cfg["expiries"] = [e for e in cfg["expiries"] if e in EXPIRIES] or list(EXPIRIES)
    return cfg


def save(cfg, path=CONFIG_FILE):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=1)
