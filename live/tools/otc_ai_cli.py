"""OTC AI command line: status, walk-forward backtest, train, rollback. Works on the candles the engine has stored
in otc_ai.db (collected from IQ Option through server.py). Signals only: this tool cannot trade.

  python3 tools/otc_ai_cli.py status
  python3 tools/otc_ai_cli.py backtest [--payout 85] [--expiry 300]     walk-forward report, saves nothing
  python3 tools/otc_ai_cli.py train [--payout 85]                       train + validate; promotes only validated models
  python3 tools/otc_ai_cli.py rollback --expiry 300
  add --demo to use the demo database (otc_ai_demo.db)"""
import argparse, json, os, sys
LIVE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, LIVE)
from otc_ai import config as C, model as MD  # noqa: E402
from otc_ai.db import DB  # noqa: E402


def pct(x):
    return "-" if x is None else "%.1f%%" % (100 * x)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["status", "backtest", "train", "rollback"])
    ap.add_argument("--payout", type=float, default=85)
    ap.add_argument("--expiry", type=int)
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    sfx = "_demo" if a.demo else ""
    cfg = C.load(os.path.join(LIVE, "otc_ai_config%s.json" % sfx))
    db = DB(os.path.join(LIVE, "otc_ai%s.db" % sfx))
    reg = MD.Registry(db, os.path.join(LIVE, "otc_ai_models%s" % sfx))
    if a.expiry:
        if a.expiry not in C.EXPIRIES:
            sys.exit("expiry must be one of %s (seconds)" % C.EXPIRIES)
        cfg["expiries"] = [a.expiry]
    po = a.payout / 100
    if a.cmd == "status":
        for s in cfg["assets"]:
            lo, hi, n = db.candle_range(s, cfg["candle_sec"])
            print("%-11s %6d candles" % (s, n))
        for e in cfg["expiries"]:
            p = reg.production(e)
            print("%-11s %s" % (C.MODEL_NAMES[e], p["version"] if p else "no validated model -> NO TRADE"))
        return
    if a.cmd == "rollback":
        print(reg.rollback(a.expiry) or "no fallback model") if a.expiry else sys.exit("--expiry needed")
        return
    data = {s: db.candles(s, cfg["candle_sec"]) for s in cfg["assets"]}
    recs = MD.prepare(data, cfg, progress=lambda m: print("  " + m))
    if a.cmd == "train":
        for e, v in MD.train_all(recs, cfg, reg, po, progress=lambda m: print("  " + m)).items():
            print(C.MODEL_NAMES[e], v["status"], "; ".join(v.get("why", [])))
        return
    for e in cfg["expiries"]:
        rows, oos_rows, oos, folds = MD.walk_forward(recs, e, cfg, po)
        if not folds:
            print(C.MODEL_NAMES[e], ": not enough data")
            continue
        rep = MD.report(e, rows, oos_rows, oos, folds, cfg, po)
        print("\n== %s  (%d out-of-sample candles, payout %d%%, break-even %s)" % (C.MODEL_NAMES[e], rep["oos_rows"], a.payout, pct(1 / (1 + po))))
        print("Brier CALL %.4f (constant %.4f)  PUT %.4f (%.4f)" % (rep["brier_call"], rep["brier_base_call"], rep["brier_put"], rep["brier_base_put"]))
        for m, v in rep["margins"].items():
            s = v["all"]
            print("  AI + strategy, margin +%2.0f%%: %4d signals  win %-6s  units %+.1f  max DD %.1f" % (100 * float(m), s["signals"], pct(s["win_rate"]), s["net_units"] or 0, s["max_drawdown"] or 0))
        s = rep["strategy_only"]["all"]
        print("  strategies only          : %4d signals  win %-6s  units %+.1f" % (s["signals"], pct(s["win_rate"]), s["net_units"] or 0))
        ok, why = MD.validate(rep, cfg)
        print("  validation:", "PASS" if ok else "FAIL - " + "; ".join(why))


if __name__ == "__main__":
    main()
