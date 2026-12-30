#!/usr/bin/env python3
"""Alligator + RSI 50 backtest on a CSV of candles (plain Python, no numpy / pandas needed; runs in Termux).

    python3 alligator_backtest.py candles.csv --hold 2 --payout 0.85

CSV columns: time,open,high,low,close (a header row is optional). time = Unix seconds or milliseconds, or an ISO date.
Rules (same as the app's "Alligator + RSI 50" mode, mode "ag"):
  lips = SMMA 3 of close, shift 1 · jaws = SMMA 10 of close, shift 5 · RSI 10 (Wilder), only the 50 level.
  CALL at the close of candle i: lips cross above jaws on this candle (lips[i] vs jaws[i-4]), RSI above 50,
  RSI crossed 50 within the last 5 candles. PUT: the mirror.
  --after 2 adds the optional RSI AFTER signals: RSI crosses 50 one or two candles after the lines.
Entry = open of the candle after the signal; settled at the close `hold` candles later; equal price = tie.
Signals only: this never places a trade.
"""
import argparse, csv, sys
from datetime import datetime

NAN = float("nan")


def isnan(v):
    return v != v


def smma(x, n):
    """Smoothed MA: starts with the SMA of the first n, then (prev*(n-1)+x)/n."""
    out = [NAN] * len(x)
    if len(x) < n:
        return out
    out[n - 1] = sum(x[:n]) / n
    for i in range(n, len(x)):
        out[i] = (out[i - 1] * (n - 1) + x[i]) / n
    return out


def rsi_wilder(c, n=10):
    g = [max(c[i] - c[i - 1], 0.0) for i in range(1, len(c))]
    l = [max(c[i - 1] - c[i], 0.0) for i in range(1, len(c))]
    up, dn = smma(g, n), smma(l, n)
    r = [NAN if isnan(u) else (50.0 if u + d == 0 else 100 * u / (u + d)) for u, d in zip(up, dn)]
    return [NAN] + r


def alligator_rsi(close, lips_n=3, jaws_n=10, lips_shift=1, jaws_shift=5, rsi_n=10, rsi_window=5, after=0):
    """Returns (sig, gap, rsi). sig[i] = +1 CALL, -1 PUT, 0 none, decided at the CLOSE of candle i.
    after = 2 also signals when RSI crosses 50 up to 2 candles after the lines crossed (RSI AFTER)."""
    c = [float(v) for v in close]
    n = len(c)
    lips, jaws, rsi = smma(c, lips_n), smma(c, jaws_n), rsi_wilder(c, rsi_n)
    k = jaws_shift - lips_shift
    gap = [NAN] * n
    for i in range(k, n):
        gap[i] = lips[i] - jaws[i - k]
    sig = [0] * n
    for i in range(1, n):
        w = rsi[max(0, i - rsi_window):i + 1]
        if isnan(gap[i - 1]) or any(isnan(v) for v in w):
            continue
        if gap[i - 1] <= 0 < gap[i] and rsi[i] > 50 and min(w) <= 50:
            sig[i] = 1
        if gap[i - 1] >= 0 > gap[i] and rsi[i] < 50 and max(w) >= 50:
            sig[i] = -1
        for d in (1, -1):   # RSI AFTER: lines crossed at i-k and stayed, RSI on the wrong side from the cross until candle i-1
            for k in range(1, after + 1):
                if sig[i] or i - k < 1 or isnan(gap[i - k - 1]):
                    break
                held = all(d * gap[j] > 0 for j in range(i - k, i + 1))
                if (held and d * gap[i - k - 1] <= 0 and d * (rsi[i] - 50) > 0
                        and all(d * (rsi[j] - 50) <= 0 for j in range(i - k, i))):
                    sig[i] = d
    return sig, gap, rsi


def parse_time(v):
    v = v.strip()
    try:
        x = float(v)
        return x / 1000 if x > 1e11 else x
    except ValueError:
        return datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp()


def load_csv(path):
    rows = []
    with open(path, newline="") as f:
        for r in csv.reader(f):
            if len(r) < 5:
                continue
            try:
                rows.append((parse_time(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4])))
            except ValueError:
                continue   # header or a broken line
    rows.sort()
    return rows


def backtest(rows, hold=2, payout=0.85, candle=None, after=0):
    t = [r[0] for r in rows]
    o = [r[1] for r in rows]
    c = [r[4] for r in rows]
    if candle is None:   # candle size = the most common step between candles
        steps = {}
        for i in range(1, len(t)):
            d = round(t[i] - t[i - 1], 3)
            steps[d] = steps.get(d, 0) + 1
        candle = max(steps, key=steps.get) if steps else 60
    sig, _, _ = alligator_rsi(c, after=after)
    trades, gaps = [], 0
    for i in range(1, len(c) - hold):
        if not sig[i]:
            continue
        if abs(t[i + hold] - t[i] - hold * candle) > 1e-6:
            gaps += 1   # missing candles: cannot grade
            continue
        entry, exit_ = o[i + 1], c[i + hold]
        res = "T" if exit_ == entry else ("W" if (exit_ > entry) == (sig[i] > 0) else "L")
        trades.append((t[i], sig[i], entry, exit_, res))
    return trades, gaps, candle


def summary(trades, payout):
    w = sum(1 for x in trades if x[4] == "W")
    l = sum(1 for x in trades if x[4] == "L")
    tie = sum(1 for x in trades if x[4] == "T")
    rate = w / (w + l) if w + l else 0.0
    return {"signals": len(trades), "wins": w, "losses": l, "ties": tie, "win_rate": rate, "profit": w * payout - l}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Alligator + RSI 50 backtest (signals only)")
    ap.add_argument("csv")
    ap.add_argument("--strategy", default="alligator", choices=["alligator"])
    ap.add_argument("--hold", type=int, default=2, help="candles from entry to expiry (default 2)")
    ap.add_argument("--payout", type=float, default=0.85, help="payout as a fraction, e.g. 0.85")
    ap.add_argument("--candle", type=float, default=None, help="candle size in seconds (default: detected)")
    ap.add_argument("--after", type=int, default=0, choices=[0, 1, 2], help="also signal when RSI crosses 50 up to N candles after the lines (default 0)")
    a = ap.parse_args(argv)
    rows = load_csv(a.csv)
    if len(rows) < 30:
        sys.exit("not enough candles in the CSV")
    trades, gaps, candle = backtest(rows, a.hold, a.payout, a.candle, a.after)
    be = 1 / (1 + a.payout)
    mid = (rows[0][0] + rows[-1][0]) / 2

    def show(name, tr):
        s = summary(tr, a.payout)
        print(f"{name}: {s['signals']} signals · {s['wins']} wins · {s['losses']} losses · {s['ties']} ties · "
              f"win rate {s['win_rate'] * 100:.1f}% · profit {s['profit']:+.2f} units (1 unit per signal)")

    print(f"Alligator + RSI 50 · {len(rows)} candles of {candle:g} s · hold {a.hold} candles · payout {a.payout * 100:.0f}% "
          f"· break-even {be * 100:.1f}%")
    show("All        ", trades)
    show("First half ", [x for x in trades if x[0] < mid])
    show("Second half", [x for x in trades if x[0] >= mid])
    if gaps:
        print(f"{gaps} signal(s) not graded: missing candles")
    if len(trades) < 300:
        print(f"WARNING: only {len(trades)} signals. Fewer than 300 is too few to trust the win rate.")
    print("A backtest is history, not a promise.")


if __name__ == "__main__":
    main()
