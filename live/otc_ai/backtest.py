"""Backtest of each strategy on its own (the OTC A / B / C modes): every candle where the strategy's rules are met
(high volatility and failed data excluded) is traded at every expiry. Entry = open of the next candle, exit = close at
expiry, ties counted apart. Uses candles 0..i only for the decision at candle i. History, not a promise."""
from datetime import datetime, timezone

from . import metrics as M
from .features import label
from .strategies import Analysis, STRATS, regime


def standalone(candles_by_asset, cfg, payout, progress=None):
    exps = cfg["expiries"]
    trades = {k: {e: [] for e in exps} for k in STRATS}
    for a, cs in candles_by_asset.items():
        if len(cs) < 300:
            continue
        if progress:
            progress("strategy backtest " + a)
        X = Analysis(cs, cfg)
        for i in range(200, X.n - 1):
            rg = None
            for k, f in STRATS.items():
                d = f(X, i)["dir"]
                if not d:
                    continue
                rg = rg or regime(X, i)
                if rg == "HIGH_VOLATILITY":
                    break
                for e in exps:
                    lab = label(X, i, e)
                    if lab is None:
                        continue
                    cw, pw = lab[0], lab[1]
                    res = "W" if (cw if d > 0 else pw) else "L" if (pw if d > 0 else cw) else "D"
                    day = datetime.fromtimestamp(X.t[i], timezone.utc).strftime("%Y-%m-%d")
                    trades[k][e].append({"t": X.t[i], "asset": a, "side": "CALL" if d > 0 else "PUT", "regime": rg, "res": res, "prob": None, "day": day})
    out = {}
    for k, by_e in trades.items():
        out[k] = {}
        for e, tr in by_e.items():
            tr.sort(key=lambda x: x["t"])
            days = sorted({x["day"] for x in tr})
            out[k][str(e)] = {"all": M.summarize(tr, payout), "by_asset": M.group(tr, "asset", payout), "by_side": M.group(tr, "side", payout),
                              "by_regime": M.group(tr, "regime", payout), "days": len(days),
                              "per_day": round(len(tr) / len(days), 1) if days else 0}
    return out
