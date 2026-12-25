"""Expiry-specific models (OTC_AI_2M / 3M / 5M / 10M), each with its own dataset, CALL model, PUT model, Platt
calibration, walk-forward evaluation, validation gate, version and fallback.

Data flow (no look-ahead): a row is the closed candle i of one OTC asset. Features use candles 0..i only. The label
uses the entry quote (open of candle i+1) and the settlement quote (close of the candle ending at entry + expiry).
Training rows whose label window reaches into a test period are purged, plus an embargo of a few candles."""
import json
import os
import time

from . import config as C
from . import gbt
from . import metrics as M
from .decide import decide, break_even
from .features import FEATURES, row, label
from .strategies import Analysis, evaluate

EXP_IDX = FEATURES.index("expiry")


def prepare(candles_by_asset, cfg, progress=None):
    """One record per usable closed candle: features, strategy evaluation and the outcome for every expiry."""
    recs = []
    for asset, cs in candles_by_asset.items():
        if asset not in C.OTC_ASSETS or len(cs) < 200:
            continue
        X = Analysis(cs, cfg)
        for i in range(60, X.n):
            ev = evaluate(X, i)
            f, _ = row(X, i, asset, 0, ev)
            if f is None:
                continue
            recs.append({"t": X.t[i], "asset": asset, "f": f, "regime": ev["regime"], "confirm": ev["confirm"],
                         "eligible": ev["eligible"], "strats": {k: v["dir"] for k, v in ev["results"].items()},
                         "lab": {e: label(X, i, e) for e in cfg["expiries"]}})
        if progress:
            progress("features ready for " + asset)
    recs.sort(key=lambda r: (r["t"], r["asset"]))
    return recs


class Bundle:
    """A trained expiry model: CALL booster, PUT booster and their Platt calibrations."""

    def __init__(self, d):
        self.d = d
        self.version, self.expiry, self.kind = d["version"], d["expiry"], d["kind"]
        self.call, self.put = gbt.from_dict(d["call"]), gbt.from_dict(d["put"])

    def predict(self, f):
        if len(f) != len(self.d["features"]):
            raise ValueError("feature count changed: retrain needed")
        return {"call": gbt.platt_apply(self.d["cal_call"], self.call.margin(f)),
                "put": gbt.platt_apply(self.d["cal_put"], self.put.margin(f))}


def _x(r, e):
    f = list(r["f"])
    f[EXP_IDX] = e
    return f


def _purge(rows, start_t, e, cfg):
    """Training rows whose outcome window (plus embargo) reaches the start of the next period are removed."""
    sec = cfg["candle_sec"]
    gap = sec + e + cfg["model"]["embargo"] * sec
    return [r for r in rows if r["t"] + gap <= start_t]


def fit_bundle(rows, e, cfg, version="tmp"):
    """Boosters on the first part, Platt calibration on the later part (chronological, purged)."""
    P = dict(cfg["model"])
    cut = int(len(rows) * (1 - P["calib_frac"]))
    cal = rows[cut:]
    fit = _purge(rows[:cut], cal[0]["t"], e, cfg) if cal else rows
    if len(fit) < 200 or len(cal) < 100:
        raise ValueError("not enough rows to train and calibrate")
    out = {"version": version, "expiry": e, "features": FEATURES}
    for side, k in (("call", 0), ("put", 1)):
        m = gbt.make(P, P.get("use_xgboost", True)).fit([_x(r, e) for r in fit], [r["lab"][e][k] for r in fit])
        out[side] = m.to_dict()
        out["cal_" + side] = gbt.platt_fit([m.margin(_x(r, e)) for r in cal], [r["lab"][e][k] for r in cal])
        out["kind"] = m.kind
    return Bundle(out)


def signal_trades(rows, probs, e, payout, margin):
    """The decision engine on rows with known outcomes -> graded trades (used for out-of-sample evaluation)."""
    out = []
    for r, p in zip(rows, probs):
        ev = {"regime": r["regime"], "confirm": r["confirm"], "eligible": r["eligible"]}
        dcs = decide(ev, p, payout, margin)
        if dcs["action"] == "NO TRADE":
            continue
        cw, pw, en, ex = r["lab"][e]
        call = dcs["action"] == "CALL"
        res = "W" if (cw if call else pw) else "L" if (pw if call else cw) else "D"
        out.append({"t": r["t"], "asset": r["asset"], "side": dcs["action"], "strategy": dcs["strategy"], "regime": r["regime"],
                    "prob": p["call"] if call else p["put"], "entry": en, "exit": ex, "res": res})
    return out


def strategy_only(rows, e):
    """Baseline without the model: every eligible, non-conflicting strategy confirmation is traded."""
    out = []
    for r in rows:
        dirs = {d for _, d in r["confirm"]}
        if r["regime"] in ("HIGH_VOLATILITY", "UNCERTAIN") or len(dirs) != 1:
            continue
        d = dirs.pop()
        cw, pw, en, ex = r["lab"][e]
        res = "W" if (cw if d > 0 else pw) else "L" if (pw if d > 0 else cw) else "D"
        for k, _ in r["confirm"]:
            out.append({"t": r["t"], "asset": r["asset"], "side": "CALL" if d > 0 else "PUT", "strategy": k, "regime": r["regime"],
                        "prob": None, "entry": en, "exit": ex, "res": res})
    return out


def walk_forward(recs, e, cfg, payout, progress=None):
    """Expanding-window walk-forward: train on everything before each test block (purged), test on the block.
    Returns out-of-sample predictions, metrics and the signal backtest for each tested margin."""
    P = cfg["model"]
    rows = [r for r in recs if r["lab"].get(e) is not None][-P["max_rows"]:]
    F = P["folds"]
    n = len(rows)
    oos, oos_rows, folds = [], [], []
    for k in range(1, F + 1):
        a, b = k * n // (F + 1), (k + 1) * n // (F + 1)
        test = rows[a:b]
        if not test:
            continue
        train = _purge(rows[:a], test[0]["t"], e, cfg)
        try:
            bnd = fit_bundle(train, e, cfg)
        except ValueError:
            continue
        ps = [bnd.predict(_x(r, e)) for r in test]
        oos += ps
        oos_rows += test
        base_c = sum(r["lab"][e][0] for r in train) / len(train)
        base_p = sum(r["lab"][e][1] for r in train) / len(train)
        folds.append({"fold": k, "train": len(train), "test": len(test), "from": test[0]["t"], "to": test[-1]["t"],
                      "base_call": base_c, "base_put": base_p,
                      "brier_call": M.brier([p["call"] for p in ps], [r["lab"][e][0] for r in test]),
                      "brier_put": M.brier([p["put"] for p in ps], [r["lab"][e][1] for r in test]),
                      "brier_base_call": M.brier([base_c] * len(test), [r["lab"][e][0] for r in test]),
                      "brier_base_put": M.brier([base_p] * len(test), [r["lab"][e][1] for r in test])})
        if progress:
            progress("%s walk-forward fold %d/%d" % (C.MODEL_NAMES[e], k, F))
    return rows, oos_rows, oos, folds


def report(e, rows, oos_rows, oos, folds, cfg, payout):
    yc = [r["lab"][e][0] for r in oos_rows]
    yp = [r["lab"][e][1] for r in oos_rows]
    pc = [p["call"] for p in oos]
    pp = [p["put"] for p in oos]
    rep = {"expiry": e, "name": C.MODEL_NAMES[e], "rows": len(rows), "oos_rows": len(oos_rows), "payout": payout,
           "break_even": break_even(payout), "folds": folds,
           "brier_call": M.brier(pc, yc), "brier_put": M.brier(pp, yp), "log_loss_call": M.log_loss(pc, yc), "log_loss_put": M.log_loss(pp, yp),
           "brier_base_call": sum(f["brier_base_call"] * f["test"] for f in folds) / max(1, sum(f["test"] for f in folds)) if folds else None,
           "brier_base_put": sum(f["brier_base_put"] * f["test"] for f in folds) / max(1, sum(f["test"] for f in folds)) if folds else None,
           "mean_pred_call": sum(pc) / len(pc) if pc else None, "rate_call": sum(yc) / len(yc) if yc else None,
           "mean_pred_put": sum(pp) / len(pp) if pp else None, "rate_put": sum(yp) / len(yp) if yp else None,
           "calibration_call": M.calibration(pc, yc), "calibration_put": M.calibration(pp, yp),
           "data_from": rows[0]["t"] if rows else None, "data_to": rows[-1]["t"] if rows else None, "margins": {}}
    eligible = sum(1 for r in oos_rows if r["confirm"])
    for mg in cfg["decision"]["margins_tested"]:
        tr = signal_trades(oos_rows, oos, e, payout, mg)
        rep["margins"]["%.2f" % mg] = {"all": M.summarize(tr, payout, eligible or None), "by_asset": M.group(tr, "asset", payout),
                                       "by_strategy": M.group(tr, "strategy", payout), "by_regime": M.group(tr, "regime", payout),
                                       "by_side": M.group(tr, "side", payout)}
    so = strategy_only(oos_rows, e)
    rep["strategy_only"] = {"all": M.summarize(so, payout), "by_strategy": M.group(so, "strategy", payout), "by_asset": M.group(so, "asset", payout),
                            "by_regime": M.group(so, "regime", payout)}
    return rep


def validate(rep, cfg, prod_fold_brier=None, new_fold_brier=None):
    """A new model may go live only if, out of sample, it is at least as good as a constant guess, is calibrated,
    and is not worse than the current production model on the newest test period."""
    why = []
    if rep["oos_rows"] < 300:
        why.append("only %d out-of-sample rows (need 300)" % rep["oos_rows"])
    else:
        for s in ("call", "put"):
            if rep["brier_" + s] is None or rep["brier_" + s] > rep["brier_base_" + s] + 1e-4:
                why.append("%s model: Brier %.4f is worse than a constant guess %.4f" % (s.upper(), rep["brier_" + s] or 9, rep["brier_base_" + s] or 0))
            if rep["mean_pred_" + s] is not None and abs(rep["mean_pred_" + s] - rep["rate_" + s]) > 0.03:
                why.append("%s model badly calibrated (predicts %.1f%%, actual %.1f%%)" % (s.upper(), 100 * rep["mean_pred_" + s], 100 * rep["rate_" + s]))
    if prod_fold_brier is not None and new_fold_brier is not None and new_fold_brier > prod_fold_brier + 0.001:
        why.append("worse than the current production model on the newest period (%.4f vs %.4f)" % (new_fold_brier, prod_fold_brier))
    return (not why), why


def importance(bundle, top=10):
    g = [a + b for a, b in zip(bundle.call.gain or [0] * len(FEATURES), bundle.put.gain or [0] * len(FEATURES))]
    tot = sum(g) or 1
    return sorted(([FEATURES[i], v / tot] for i, v in enumerate(g) if v > 0), key=lambda x: -x[1])[:top]


class Registry:
    """Model files on disk + versions in the database. One production model per expiry; the previous production
    model is kept as 'fallback' for rollback."""

    def __init__(self, db, folder, log=print):
        self.db, self.folder, self.log = db, folder, log
        os.makedirs(folder, exist_ok=True)
        self.loaded = {}   # expiry -> Bundle
        self.errors = {}

    def production(self, e):
        for m in self.db.models(e):
            if m["status"] == "production":
                return m
        return None

    def load(self, e):
        """The production model, or None (then that expiry gives NO TRADE). Load errors are reported, not raised."""
        m = self.production(e)
        if not m:
            self.loaded.pop(e, None)
            return None
        cur = self.loaded.get(e)
        if cur and cur.version == m["version"]:
            return cur
        try:
            with open(m["path"], encoding="utf-8") as f:
                b = Bundle(json.load(f))
            if b.d.get("features") != FEATURES:
                raise ValueError("model was trained with different features")
            self.loaded[e] = b
            self.errors.pop(e, None)
            return b
        except Exception as ex:  # noqa: BLE001  (missing / corrupt file, xgboost not installed any more, ...)
            self.errors[e] = str(ex)[:160]
            self.log("model load failed for %s: %s" % (m["version"], self.errors[e]))
            self.loaded.pop(e, None)
            return None

    def save(self, bundle, rep, ok, why, imp, margin=0.05):
        e = bundle.expiry
        now = int(time.time())
        path = os.path.join(self.folder, bundle.version + ".json")
        d = dict(bundle.d)
        d["report"] = {k: v for k, v in rep.items() if k not in ("margins", "strategy_only")}
        mg = rep.get("margins", {}).get("%.2f" % margin) or {}
        d["report"]["by_asset"] = mg.get("by_asset", {})   # out-of-sample result per asset at the margin in use
        with open(path, "w", encoding="utf-8") as f:
            f.write(gbt.dumps(d))
        status = "production" if ok else "rejected"
        if ok:
            for m in self.db.models(e):
                if m["status"] == "production":
                    self.db.set_model_status(m["version"], "fallback", "replaced by " + bundle.version)
                elif m["status"] == "fallback":
                    self.db.set_model_status(m["version"], "retired")
        self.db.add_model({"version": bundle.version, "expiry": e, "name": C.MODEL_NAMES[e], "kind": bundle.kind, "status": status, "path": path,
                           "created_at": now, "rows": rep["rows"], "data_from": rep["data_from"], "data_to": rep["data_to"],
                           "metrics": {k: rep.get(k) for k in ("brier_call", "brier_put", "brier_base_call", "brier_base_put", "log_loss_call", "log_loss_put",
                                                                "oos_rows", "mean_pred_call", "rate_call", "mean_pred_put", "rate_put")} | {"importance": imp},
                           "note": "; ".join(why) if why else "passed validation"})
        self.db.add_performance(bundle.version, e, "oos", "walk-forward", rep)
        return status

    def rollback(self, e):
        """Production -> retired, fallback -> production. Returns the new production version or None."""
        prod, fb = None, None
        for m in self.db.models(e):
            if m["status"] == "production" and not prod:
                prod = m
            elif m["status"] == "fallback" and not fb:
                fb = m
        if not fb:
            return None
        if prod:
            self.db.set_model_status(prod["version"], "retired", "rolled back")
        self.db.set_model_status(fb["version"], "production", "restored by rollback")
        self.loaded.pop(e, None)
        return fb["version"]


def train_all(recs, cfg, registry, payout, progress=None):
    """Walk-forward evaluation + final model for every expiry. Returns a summary per expiry."""
    out = {}
    for e in cfg["expiries"]:
        name = C.MODEL_NAMES[e]
        rows, oos_rows, oos, folds = walk_forward(recs, e, cfg, payout, progress)
        if len(rows) < cfg["model"]["min_rows"] or not folds:
            out[e] = {"status": "skipped", "why": ["only %d rows with known outcomes (need %d)" % (len(rows), cfg["model"]["min_rows"])]}
            continue
        rep = report(e, rows, oos_rows, oos, folds, cfg, payout)
        version = "%s-%s-%s" % (name, time.strftime("%Y%m%d-%H%M%S", time.gmtime()), "xgb" if cfg["model"].get("use_xgboost", True) and gbt.xgboost_available() else "gbt")
        final = fit_bundle(rows, e, cfg, version)
        # compare with the current production model on the newest test block
        prod = registry.load(e)
        last = folds[-1]
        test = [r for r in rows if last["from"] <= r["t"] <= last["to"]]
        yb = [r["lab"][e][0] for r in test]
        pb = None
        if prod is not None:
            try:
                pb = M.brier([prod.predict(_x(r, e))["call"] for r in test], yb)
            except Exception:  # noqa: BLE001  (old model cannot predict these features)
                pb = None
        ok, why = validate(rep, cfg, pb, last["brier_call"] if pb is not None else None)
        imp = importance(final)
        status = registry.save(final, rep, ok, why, imp, cfg["decision"]["margin"])
        registry.load(e)
        out[e] = {"status": status, "version": version, "why": why, "kind": final.kind}
        if progress:
            progress("%s: %s" % (name, status + ("" if ok else " (" + "; ".join(why) + ")")))
    return out
