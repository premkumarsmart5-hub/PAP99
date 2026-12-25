"""The ensemble decision: market regime -> eligible strategies -> strategy confirmation -> calibrated model probability
above a payout-aware threshold -> asset/expiry history -> data quality. Anything missing or in conflict = NO TRADE."""


def break_even(payout):
    """payout = net payout as a fraction (0.85 for 85%). Break-even probability P_BE = 1 / (1 + payout)."""
    return 1.0 / (1.0 + payout)


def decide(ev, probs, payout, margin, history=None, data_ok=True, data_why="", min_n=30):
    """ev: strategies.evaluate() result. probs: {"call": p, "put": p} from the calibrated model, or None when no
    validated model is available. history: {"n": graded signals, "wins": wins} for this asset and expiry, or None.
    Returns {"action": "CALL"/"PUT"/"NO TRADE", "reason", "strategy", "threshold"}."""
    thr = break_even(payout) + margin
    out = {"action": "NO TRADE", "reason": "", "strategy": None, "threshold": thr}
    if not data_ok:
        out["reason"] = "data check failed: " + (data_why or "unreliable data")
        return out
    rg = ev["regime"]
    if rg in ("HIGH_VOLATILITY", "UNCERTAIN"):
        out["reason"] = "regime %s: no trade" % rg
        return out
    conf = ev["confirm"]
    dirs = {d for _, d in conf}
    if not conf:
        out["reason"] = "no eligible strategy confirms (%s allows %s)" % (rg, "/".join(ev["eligible"]))
        return out
    if len(dirs) > 1:
        out["reason"] = "strategies disagree (CALL and PUT)"
        return out
    d = dirs.pop()
    strat = ",".join(k for k, _ in conf)
    out["strategy"] = strat
    if probs is None:
        out["reason"] = "strategy %s says %s but no validated AI model for this expiry" % (strat, "CALL" if d > 0 else "PUT")
        return out
    p_side, p_other = (probs["call"], probs["put"]) if d > 0 else (probs["put"], probs["call"])
    if p_other >= thr:
        out["reason"] = "conflict: the model also favours the opposite side"
        return out
    if p_side < thr:
        out["reason"] = "AI probability %.1f%% below the %.1f%% needed (break-even + %.0f%%)" % (100 * p_side, 100 * thr, 100 * margin)
        return out
    if history and history.get("n", 0) >= min_n and history["wins"] / history["n"] < break_even(payout):
        out["reason"] = "this asset/expiry is below break-even in past signals (%d of %d)" % (history["wins"], history["n"])
        return out
    out.update(action="CALL" if d > 0 else "PUT", reason="strategy %s + AI %.1f%% >= %.1f%%" % (strat, 100 * p_side, 100 * thr))
    return out
