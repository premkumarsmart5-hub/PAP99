"""Gradient-boosted decision trees for a yes/no target, plus Platt calibration.

* If the `xgboost` package is installed (and allowed in the config), the real XGBoost library trains the trees.
* Otherwise the built-in booster below is used. It implements the same algorithm as XGBoost's "hist" method:
  logistic loss with first and second derivatives, L2 leaf regularisation (lambda), minimum split gain (gamma),
  minimum child weight, learning rate (eta), row and column subsampling, and quantile-binned features.
  It needs only the Python standard library (numpy is used for speed when it is available).
Models are plain JSON, so they can be saved, versioned and loaded without pickle."""
import json
import math
import random

try:
    import numpy as np
except ImportError:   # Termux without numpy: pure Python
    np = None


def sigmoid(x):
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


def logit(p):
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def xgboost_available():
    try:
        import xgboost  # noqa: F401
        return True
    except Exception:  # noqa: BLE001  (missing or broken install)
        return False


# ---------------------------------------------------------------- built-in booster
def _edges(col, bins):
    v = sorted(col)
    n = len(v)
    out = []
    for k in range(1, bins):
        e = v[min(n - 1, int(k * n / bins))]
        if not out or e > out[-1]:
            out.append(e)
    if out and out[-1] >= v[-1]:
        out.pop()
    return out


def _bin(x, edges):
    lo, hi = 0, len(edges)
    while lo < hi:   # first edge >= x  ->  bin index; x <= edges[b] goes to bin b
        mid = (lo + hi) // 2
        if x <= edges[mid]:
            hi = mid
        else:
            lo = mid + 1
    return lo


class Builtin:
    kind = "builtin"

    def __init__(self, params):
        self.p = params
        self.trees, self.edges, self.base, self.gain = [], [], 0.0, []

    def fit(self, X, y):
        P = self.p
        n, m = len(X), len(X[0])
        rnd = random.Random(P.get("seed", 7))
        self.edges = [_edges([r[f] for r in X], P["bins"]) for f in range(m)]
        B = [[_bin(r[f], self.edges[f]) for f in range(m)] for r in X]
        nb = [len(e) + 1 for e in self.edges]
        pos = sum(y) / n
        self.base = logit(min(max(pos, 1e-3), 1 - 1e-3))
        marg = [self.base] * n
        self.gain = [0.0] * m
        Bn = np.array(B, dtype=np.int16) if np is not None else None
        for _ in range(P["trees"]):
            g = [sigmoid(marg[k]) - y[k] for k in range(n)]
            h = [max(sigmoid(marg[k]) * (1 - sigmoid(marg[k])), 1e-12) for k in range(n)]
            rows = [k for k in range(n) if rnd.random() < P["subsample"]] or list(range(n))
            cols = [f for f in range(m) if rnd.random() < P["colsample"]] or [rnd.randrange(m)]
            tree = []
            gn = np.array(g) if np is not None else None
            hn = np.array(h) if np is not None else None
            self._grow(tree, rows, 0, B, Bn, g, h, gn, hn, cols, nb)
            self.trees.append(tree)
            for k in range(n):
                marg[k] += P["eta"] * self._leaf(tree, B[k])
        return self

    def _grow(self, tree, rows, depth, B, Bn, g, h, gn, hn, cols, nb):
        P = self.p
        G = sum(g[k] for k in rows)
        H = sum(h[k] for k in rows)
        idx = len(tree)
        tree.append(None)
        best = None
        if depth < P["depth"] and H >= 2 * P["min_child_weight"]:
            parent = G * G / (H + P["lambda"])
            ra = np.array(rows) if np is not None else None
            for f in cols:
                if nb[f] < 2:
                    continue
                if np is not None:
                    bf = Bn[ra, f]
                    hg = np.bincount(bf, weights=gn[ra], minlength=nb[f]).tolist()
                    hh = np.bincount(bf, weights=hn[ra], minlength=nb[f]).tolist()
                else:
                    hg, hh = [0.0] * nb[f], [0.0] * nb[f]
                    for k in rows:
                        b = B[k][f]
                        hg[b] += g[k]
                        hh[b] += h[k]
                gl = hl = 0.0
                for b in range(nb[f] - 1):
                    gl += hg[b]
                    hl += hh[b]
                    hr = H - hl
                    if hl < P["min_child_weight"] or hr < P["min_child_weight"]:
                        continue
                    gr = G - gl
                    gain = 0.5 * (gl * gl / (hl + P["lambda"]) + gr * gr / (hr + P["lambda"]) - parent) - P["gamma"]
                    if gain > 1e-12 and (best is None or gain > best[0]):
                        best = (gain, f, b)
        if best is None:
            tree[idx] = {"v": -G / (H + P["lambda"])}
            return idx
        gain, f, b = best
        self.gain[f] += gain
        left = [k for k in rows if B[k][f] <= b]
        right = [k for k in rows if B[k][f] > b]
        node = {"f": f, "b": b, "t": self.edges[f][b]}
        tree[idx] = node
        node["l"] = self._grow(tree, left, depth + 1, B, Bn, g, h, gn, hn, cols, nb)
        node["r"] = self._grow(tree, right, depth + 1, B, Bn, g, h, gn, hn, cols, nb)
        return idx

    @staticmethod
    def _leaf(tree, brow):
        k = 0
        while "v" not in tree[k]:
            nd = tree[k]
            k = nd["l"] if brow[nd["f"]] <= nd["b"] else nd["r"]
        return tree[k]["v"]

    def margin(self, x):
        s = self.base
        for tree in self.trees:
            k = 0
            while "v" not in tree[k]:
                nd = tree[k]
                k = nd["l"] if x[nd["f"]] <= nd["t"] else nd["r"]
            s += self.p["eta"] * tree[k]["v"]
        return s

    def to_dict(self):
        return {"kind": self.kind, "params": self.p, "base": self.base, "trees": [[_slim(nd) for nd in t] for t in self.trees], "gain": self.gain}

    @classmethod
    def from_dict(cls, d):
        o = cls(d["params"])
        o.base, o.trees, o.gain = d["base"], d["trees"], d.get("gain", [])
        return o


def _slim(nd):
    return {k: v for k, v in nd.items() if k != "b"} if "v" not in nd else nd


# ---------------------------------------------------------------- real XGBoost (optional)
class XGB:
    kind = "xgboost"

    def __init__(self, params):
        self.p, self.bst, self.gain = params, None, []

    def fit(self, X, y):
        import xgboost as xgb
        P = self.p
        d = xgb.DMatrix(X, label=y)
        self.bst = xgb.train({"objective": "binary:logistic", "max_depth": P["depth"], "eta": P["eta"], "lambda": P["lambda"],
                              "gamma": P["gamma"], "min_child_weight": P["min_child_weight"], "subsample": P["subsample"],
                              "colsample_bytree": P["colsample"], "tree_method": "hist", "max_bin": max(P["bins"], 2),
                              "seed": P.get("seed", 7), "verbosity": 0}, d, num_boost_round=P["trees"])
        sc = self.bst.get_score(importance_type="total_gain")
        self.gain = [sc.get("f%d" % f, 0.0) for f in range(len(X[0]))]
        return self

    def margin(self, x):
        import xgboost as xgb
        return float(self.bst.predict(xgb.DMatrix([x]), output_margin=True)[0])

    def to_dict(self):
        raw = self.bst.save_raw("json")
        return {"kind": self.kind, "params": self.p, "booster": bytes(raw).decode("utf-8"), "gain": self.gain}

    @classmethod
    def from_dict(cls, d):
        import xgboost as xgb
        o = cls(d["params"])
        o.bst = xgb.Booster()
        o.bst.load_model(bytearray(d["booster"].encode("utf-8")))
        o.gain = d.get("gain", [])
        return o


def make(params, prefer_xgboost=True):
    return XGB(params) if prefer_xgboost and xgboost_available() else Builtin(params)


def from_dict(d):
    return XGB.from_dict(d) if d["kind"] == "xgboost" else Builtin.from_dict(d)


# ---------------------------------------------------------------- Platt calibration
def platt_fit(margins, y, iters=100):
    """Fit p = sigmoid(a * margin + b) on held-out data (Platt 1999, with its target smoothing). Newton's method."""
    n1 = sum(y)
    n0 = len(y) - n1
    t1, t0 = (n1 + 1) / (n1 + 2), 1 / (n0 + 2)
    T = [t1 if v else t0 for v in y]
    a, b = 1.0, 0.0
    for _ in range(iters):
        ga = gb = haa = hab = hbb = 0.0
        for m, t in zip(margins, T):
            p = sigmoid(a * m + b)
            d, w = p - t, max(p * (1 - p), 1e-12)
            ga += d * m
            gb += d
            haa += w * m * m
            hab += w * m
            hbb += w
        haa += 1e-9
        hbb += 1e-9
        det = haa * hbb - hab * hab
        if abs(det) < 1e-18:
            break
        da = (hbb * ga - hab * gb) / det
        db = (haa * gb - hab * ga) / det
        a, b = a - da, b - db
        if abs(da) < 1e-9 and abs(db) < 1e-9:
            break
    return {"a": a, "b": b}


def platt_apply(cal, m):
    return sigmoid(cal["a"] * m + cal["b"])


def dumps(obj):
    return json.dumps(obj, separators=(",", ":"))
