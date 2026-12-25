"""Performance numbers for a list of graded trades. A trade: {"res": "W"/"L"/"D", "prob": p or None, ...}.
Profit is in stake units: a win pays +payout, a loss -1, a tie 0. Nothing here is a promise of future results."""
import math


def summarize(trades, payout, eligible=None):
    w = sum(1 for x in trades if x["res"] == "W")
    lo = sum(1 for x in trades if x["res"] == "L")
    d = sum(1 for x in trades if x["res"] == "D")
    n = w + lo + d
    eq = peak = dd = 0.0
    for x in trades:
        eq += payout if x["res"] == "W" else -1.0 if x["res"] == "L" else 0.0
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    probs = [(x["prob"], 1 if x["res"] == "W" else 0) for x in trades if x.get("prob") is not None]
    brier = sum((p - y) ** 2 for p, y in probs) / len(probs) if probs else None
    ll = -sum(math.log(min(max(p if y else 1 - p, 1e-9), 1)) for p, y in probs) / len(probs) if probs else None
    return {"signals": n, "wins": w, "losses": lo, "ties": d, "win_rate": w / (w + lo) if w + lo else None,
            "net_units": w * payout - lo, "expectancy": (w * payout - lo) / n if n else None,
            "max_drawdown": dd, "profit_factor": (w * payout / lo) if lo else None,
            "precision": w / n if n else None, "coverage": (n / eligible) if eligible else None,
            "brier": brier, "log_loss": ll, "break_even": 1 / (1 + payout)}


def group(trades, key, payout):
    g = {}
    for x in trades:
        g.setdefault(str(x.get(key)), []).append(x)
    return {k: summarize(v, payout) for k, v in sorted(g.items())}


def brier(ps, ys):
    return sum((p - y) ** 2 for p, y in zip(ps, ys)) / len(ys) if ys else None


def log_loss(ps, ys):
    return -sum(math.log(min(max(p if y else 1 - p, 1e-9), 1)) for p, y in zip(ps, ys)) / len(ys) if ys else None


def calibration(ps, ys, edges=(0.0, 0.45, 0.5, 0.52, 0.54, 0.56, 0.58, 0.6, 0.65, 1.01)):
    """Predicted probability vs what actually happened, by probability bucket."""
    out = []
    for a, b in zip(edges, edges[1:]):
        sel = [(p, y) for p, y in zip(ps, ys) if a <= p < b]
        if sel:
            out.append({"from": a, "to": min(b, 1.0), "n": len(sel), "predicted": sum(p for p, _ in sel) / len(sel),
                        "actual": sum(y for _, y in sel) / len(sel)})
    return out
