"""Indicators on plain lists. Each value at index i uses only candles 0..i (no look-ahead). Warm-up values are NaN."""
import math

NAN = float("nan")


def ok(*xs):
    return all(isinstance(x, (int, float)) and math.isfinite(x) for x in xs)


def sma(src, n):
    out, s = [NAN] * len(src), 0.0
    for i, v in enumerate(src):
        s += v
        if i >= n:
            s -= src[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def ema(src, n):
    """Seeded with the simple average of the first n values (as on TradingView / IQ Option)."""
    out = [NAN] * len(src)
    if len(src) < n:
        return out
    e = sum(src[:n]) / n
    out[n - 1] = e
    a = 2.0 / (n + 1)
    for i in range(n, len(src)):
        e = a * src[i] + (1 - a) * e
        out[i] = e
    return out


def _wilder(vals, n, start):
    """Wilder smoothing of vals[start:], seeded with their first-n average."""
    out = [NAN] * len(vals)
    if len(vals) - start < n:
        return out
    a = sum(vals[start:start + n]) / n
    out[start + n - 1] = a
    for i in range(start + n, len(vals)):
        a = (a * (n - 1) + vals[i]) / n
        out[i] = a
    return out


def rsi(close, n=14):
    m = len(close)
    out = [NAN] * m
    if m <= n:
        return out
    g = [0.0] + [max(close[i] - close[i - 1], 0.0) for i in range(1, m)]
    l = [0.0] + [max(close[i - 1] - close[i], 0.0) for i in range(1, m)]
    ag, al = _wilder(g, n, 1), _wilder(l, n, 1)
    for i in range(m):
        if ok(ag[i], al[i]):
            out[i] = 100.0 if al[i] == 0 and ag[i] > 0 else 50.0 if al[i] == 0 else 100 - 100 / (1 + ag[i] / al[i])
    return out


def true_range(h, l, c):
    return [h[0] - l[0]] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, len(c))]


def atr(h, l, c, n=14):
    return _wilder(true_range(h, l, c), n, 0)


def adx(h, l, c, n=14):
    """Wilder ADX (with +DI / -DI)."""
    m = len(c)
    tr = true_range(h, l, c)
    pdm, ndm = [0.0] * m, [0.0] * m
    for i in range(1, m):
        up, dn = h[i] - h[i - 1], l[i - 1] - l[i]
        pdm[i] = up if up > dn and up > 0 else 0.0
        ndm[i] = dn if dn > up and dn > 0 else 0.0
    st, sp, sn = _wilder(tr, n, 1), _wilder(pdm, n, 1), _wilder(ndm, n, 1)
    pdi, ndi, dx = [NAN] * m, [NAN] * m, [NAN] * m
    for i in range(m):
        if ok(st[i], sp[i], sn[i]) and st[i] > 0:
            pdi[i], ndi[i] = 100 * sp[i] / st[i], 100 * sn[i] / st[i]
            s = pdi[i] + ndi[i]
            dx[i] = 0.0 if s == 0 else 100 * abs(pdi[i] - ndi[i]) / s
    first = next((i for i in range(m) if ok(dx[i])), None)
    out = [NAN] * m
    if first is not None:
        out = _wilder([0.0 if not ok(v) else v for v in dx], n, first)
    return out, pdi, ndi


def bollinger(c, n=20, k=2.0):
    mid, up, lo, bw = sma(c, n), [NAN] * len(c), [NAN] * len(c), [NAN] * len(c)
    for i in range(n - 1, len(c)):
        w = c[i - n + 1:i + 1]
        sd = math.sqrt(sum((x - mid[i]) ** 2 for x in w) / n)   # population deviation, as on TradingView
        up[i], lo[i] = mid[i] + k * sd, mid[i] - k * sd
        bw[i] = (up[i] - lo[i]) / mid[i] if mid[i] else NAN
    return mid, up, lo, bw


def stochastic(h, l, c, k=5, smooth=3, d=3):
    m = len(c)
    raw = [NAN] * m
    for i in range(k - 1, m):
        hh, ll = max(h[i - k + 1:i + 1]), min(l[i - k + 1:i + 1])
        raw[i] = 50.0 if hh == ll else 100 * (c[i] - ll) / (hh - ll)
    kk = _sma_nan(raw, smooth)
    return kk, _sma_nan(kk, d)


def _sma_nan(src, n):
    out = [NAN] * len(src)
    for i in range(n - 1, len(src)):
        w = src[i - n + 1:i + 1]
        if all(ok(x) for x in w):
            out[i] = sum(w) / n
    return out


def macd(c, fast=12, slow=26, sig=9):
    f, s = ema(c, fast), ema(c, slow)
    line = [f[i] - s[i] if ok(f[i], s[i]) else NAN for i in range(len(c))]
    start = slow - 1
    sg = [NAN] * len(c)
    if len(c) > start:
        e = ema(line[start:], sig)
        for i, v in enumerate(e):
            sg[start + i] = v
    hist = [line[i] - sg[i] if ok(line[i], sg[i]) else NAN for i in range(len(c))]
    return line, sg, hist
