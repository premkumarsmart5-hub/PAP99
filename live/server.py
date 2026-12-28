#!/usr/bin/env python3
"""Premamulu Live - local data server for Termux.

Logs in to your IQ Option PRACTICE account, reads forex candles and serves them, together
with the Premamulu Live web app, at http://localhost:8080 on this phone only.

Safety:
  * READ-ONLY. This program contains no code that can place, change or close trades.
  * Your password is only sent to IQ Option (auth.iqoption.com) over verified HTTPS.
  * The server listens on 127.0.0.1, so other devices on your Wi-Fi cannot reach it.

Run:  python server.py            (asks for email and password, nothing is saved)
      python server.py --demo-data (fake candles, to try the app without logging in)
"""
import getpass
import json
import math
import os
import random
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Mobile Safari/537.36"
AUTH_URL = "https://auth.iqoption.com/api/v2/login"
WS_URL = "wss://iqoption.com/echo/websocket"
CANDLE_SECONDS = 300  # default 5-minute candles (forex/commodities); OTC mode asks for 60-second candles

# IQ Option asset ids (from the iqoptionapi constants table)
ASSETS = {
    # forex
    "EURUSD": 1, "EURGBP": 2, "GBPJPY": 3, "EURJPY": 4, "GBPUSD": 5, "USDJPY": 6, "NZDUSD": 8,
    "AUDUSD": 99, "USDCAD": 100, "AUDJPY": 101,
    # commodities: gold, silver, Brent oil, WTI oil, platinum
    "XAUUSD": 74, "XAGUSD": 75, "UKOUSD": 969, "USOUSD": 971, "XPTUSD": 970,
    # OTC (IQ Option's own weekend/night prices)
    "EURUSD-OTC": 76, "EURJPY-OTC": 79, "GBPUSD-OTC": 81, "USDJPY-OTC": 85,
}
INTERVALS = {"5sec": 5, "10sec": 10, "15sec": 15, "30sec": 30, "1min": 60, "5min": 300}

STATIC = {"/": ("index.html", "text/html; charset=utf-8"), "/index.html": ("index.html", "text/html; charset=utf-8"),
          "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
          "/sw.js": ("sw.js", "text/javascript; charset=utf-8"), "/icon-192.png": ("icon-192.png", "image/png"),
          "/icon-512.png": ("icon-512.png", "image/png"), "/apple-touch-icon.png": ("apple-touch-icon.png", "image/png")}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def load_config():
    """Optional live/config.env with IQ_EMAIL, IQ_PASSWORD, PORT. Environment variables override it."""
    cfg = {}
    path = os.path.join(HERE, "config.env")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    cfg[k.strip()] = v.strip().strip('"').strip("'")
    for k in ("IQ_EMAIL", "IQ_PASSWORD", "PORT"):
        if os.environ.get(k):
            cfg[k] = os.environ[k]
    return cfg


class IQClient:
    """Minimal read-only IQ Option client: login, keep-alive, get-candles. Nothing else."""

    def __init__(self, email, password):
        import requests  # noqa: F401  (checked early so the error message is clear)
        import websocket  # noqa: F401
        self.email, self.password = email, password
        self.ssid = None
        self.ws = None
        self.ready = threading.Event()
        self.auth_ok = None
        self.lock = threading.Lock()  # one candle request at a time
        self.reply = None
        self.reply_evt = threading.Event()
        self.server_ms = None
        self.sync_at = None
        self.status = "starting"

    def login(self):
        import requests
        r = requests.post(AUTH_URL, data={"identifier": self.email, "password": self.password},
                          headers={"User-Agent": UA}, timeout=25)
        ssid = r.cookies.get("ssid")
        if not ssid:
            try:
                body = r.json()
            except ValueError:
                body = {"message": r.text[:200]}
            code = str(body.get("code", "")) + " " + str(body.get("message", body))
            if "verify" in code.lower() or "2fa" in code.lower():
                raise RuntimeError("This account uses 2-step verification. Turn it off for the demo login, then try again.")
            raise RuntimeError("Login failed: " + code.strip()[:200])
        self.ssid = ssid
        log("Logged in to IQ Option.")

    def _on_open(self, ws):
        ws.send(json.dumps({"name": "ssid", "msg": self.ssid, "request_id": ""}))

    def _on_message(self, ws, raw):
        try:
            m = json.loads(raw)
        except ValueError:
            return
        name = m.get("name")
        if name == "timeSync":
            self.server_ms = m.get("msg")
            self.sync_at = time.time()
        elif name == "heartbeat":
            ws.send(json.dumps({"name": "heartbeat", "request_id": "",
                                "msg": {"heartbeatTime": m.get("msg"), "userTime": int(time.time() * 1000)}}))
        elif name in ("profile", "authenticated"):
            if m.get("msg") is False:
                self.auth_ok = False
            else:
                if self.auth_ok is not True:
                    bal = []
                    if name == "profile" and isinstance(m.get("msg"), dict):
                        bal = [b.get("type") for b in m["msg"].get("balances", []) if isinstance(b, dict)]
                    log("Connected." + (" Practice (demo) balance found." if 4 in bal else ""))
                self.auth_ok = True
            self.ready.set()
        elif name == "candles":
            msg = m.get("msg") or {}
            self.reply = msg.get("candles") if isinstance(msg, dict) else None
            self.reply_evt.set()

    def _on_close(self, ws, *a):
        if ws is not self.ws:  # a late notice from an old, replaced connection: ignore it
            return
        if self.status == "connected":
            log("Connection to IQ Option dropped - reconnecting automatically...")
        self.status = "disconnected"
        self.ready.clear()

    def _on_error(self, ws, err):
        if ws is not self.ws:
            return
        msg = str(err)[:160]
        if "ping/pong" in msg or "timed out" in msg:
            log("Network paused (" + msg + ") - will reconnect.")
        else:
            log("Connection error:", msg)

    def connect(self):
        import websocket
        if not self.ssid:
            self.login()
        self.ready.clear()
        self.auth_ok = None
        self.ws = websocket.WebSocketApp(WS_URL, header=["User-Agent: " + UA, "Origin: https://iqoption.com"],
                                         on_open=self._on_open, on_message=self._on_message,
                                         on_close=self._on_close, on_error=self._on_error)
        # mobile networks pause often: ping every 25 s and allow 20 s for the answer
        threading.Thread(target=self.ws.run_forever, kwargs={"ping_interval": 25, "ping_timeout": 20},
                         daemon=True).start()
        if not self.ready.wait(25):
            raise RuntimeError("IQ Option did not answer. Check your internet connection.")
        if self.auth_ok is False:  # old session expired: log in again once
            self.ssid = None
            self.close()
            self.login()
            return self.connect()
        if not self._sock_open():  # dropped again while logging in
            raise RuntimeError("IQ Option closed the connection right after login.")
        self.status = "connected"

    def _sock_open(self):
        ws = self.ws
        sock = getattr(ws, "sock", None) if ws else None
        return bool(sock is not None and getattr(sock, "connected", True))

    def alive(self):
        """Connected by our flag AND the socket really open. The websocket library can drop the
        socket without us hearing about it, which made every request fail with
        'Connection is already closed.' until the server was restarted."""
        return self.status == "connected" and self._sock_open()

    def server_now(self):
        """IQ Option's own clock (from its timeSync messages), so 'closed candle' means closed on IQ Option."""
        if isinstance(self.server_ms, (int, float)) and self.sync_at and time.time() - self.sync_at < 120:
            return self.server_ms / 1000.0 + (time.time() - self.sync_at)
        return time.time()

    def close(self):
        try:
            self.ws and self.ws.close()
        except Exception:
            pass

    def watchdog(self):
        """Reconnect in the background as soon as the link drops, so the next analysis is not delayed."""
        wait = 5
        while True:
            time.sleep(wait)
            if self.alive():
                wait = 5
                continue
            if not self.lock.acquire(timeout=1):  # a candle request is already reconnecting
                continue
            try:
                self.close()
                self.connect()
                log("Reconnected to IQ Option.")
                wait = 5
            except Exception as e:  # noqa: BLE001
                log("Reconnect failed (" + str(e)[:80] + "), retrying...")
                wait = min(60, wait * 2)
            finally:
                self.lock.release()

    def get_candles(self, active_id, count, to_ts, sec=CANDLE_SECONDS):
        with self.lock:
            err = None
            for attempt in range(3):
                try:
                    if not self.alive():
                        if self.status == "connected":
                            log("Connection to IQ Option was closed - reconnecting...")
                        self.status = "disconnected"
                        self.close()
                        self.connect()
                        log("Reconnected to IQ Option.")
                    self.reply, self.reply_evt = None, threading.Event()
                    self.ws.send(json.dumps({"name": "sendMessage", "request_id": str(int(time.time() * 1000)),
                                         "msg": {"name": "get-candles", "version": "2.0",
                                                 "body": {"active_id": active_id, "split_normalization": True,
                                                          "size": int(sec), "to": int(to_ts),
                                                          "count": int(count), "": active_id}}}))
                except Exception as e:  # noqa: BLE001  (closed socket, network error, failed login)
                    err = e
                    log("Connection problem (" + str(e)[:80] + "), reconnecting...")
                    self.status = "disconnected"
                    self.close()
                    time.sleep(min(4, 1 + attempt * 2))
                    continue
                if self.reply_evt.wait(20) and isinstance(self.reply, list):
                    return self.reply
                log("No candle reply, reconnecting...")
                self.status = "disconnected"
                self.close()
            if err is not None and ("Login failed" in str(err) or "2-step" in str(err)):
                raise err
            raise RuntimeError("Reconnecting to IQ Option... the next candle will try again.")


class DemoClient:
    """Fake candles (consistent over time) so the app can be tried without logging in."""
    status = "demo data"

    def server_now(self):
        return time.time()
    T0 = 1767225600  # 2026-01-01 UTC

    def __init__(self):
        self.series = {}

    def _t0(self, sec):
        if sec >= 60:
            return self.T0
        return self.__dict__.setdefault("t0s", {}).setdefault(sec, int(time.time() // 86400 * 86400) - 3 * 86400)

    def _upto(self, aid, idx, sec=CANDLE_SECONDS):
        s = self.series.setdefault((aid, sec), [])
        p = s[-1][1] if s else 1.0 + aid / 100
        while len(s) <= idx:
            i = len(s)
            rnd = random.Random(aid * 1000003 + i)
            o = p
            p = o + (rnd.random() - 0.5) * 0.0009 + 0.00015 * math.sin(i / 8 + aid)
            s.append((o, p, max(o, p) + rnd.random() * 0.0002, min(o, p) - rnd.random() * 0.0002))
        return s

    def get_candles(self, active_id, count, to_ts, sec=CANDLE_SECONDS):
        if os.environ.get("DEMO_LATENCY_MS"):   # testing only: behave like a slow phone connection
            time.sleep(int(os.environ["DEMO_LATENCY_MS"]) / 1000)
        t0 = self._t0(sec)
        end = (int(to_ts) - t0) // sec
        s = self._upto(active_id, end, sec)
        out = []
        for i in range(max(0, end - int(count) + 1), end + 1):
            o, c, hi, lo = s[i]
            t = t0 + i * sec
            out.append({"from": t, "to": t + sec, "open": o, "close": c, "max": hi, "min": lo,
                        "volume": 50 + (i * 7919) % 200})
        return out


class Store:
    """Keeps up to 25000 candles per pair and candle size, so refreshes only download the newest few.
    The app, its All 3 strategy copies and the background watchers often ask for the same pair at the same
    candle close: once a candle has closed and been fetched, everyone gets it from this cache, so only ONE
    request per pair and candle size goes to IQ Option (they are answered one at a time)."""

    def __init__(self, client):
        self.client = client
        self.data = {}
        self.fetched = {}   # (symbol, sec) -> IQ Option clock time of the last fetch
        self.locks = {}
        self.lock = threading.Lock()
        self.calls = []     # times of requests sent to IQ Option (for /api/status)

    def _get(self, aid, count, to_ts, sec):
        self.calls.append(time.time())
        return self.client.get_candles(aid, count, to_ts, sec)

    def rate(self):
        """Requests sent to IQ Option in the last minute."""
        cut = time.time() - 60
        with self.lock:
            self.calls = [t for t in self.calls if t > cut]
            return len(self.calls)

    def candles(self, symbol, size, sec=CANDLE_SECONDS):
        aid = ASSETS[symbol]
        key = (symbol, sec)
        with self.lock:
            klock = self.locks.setdefault(key, threading.Lock())
        with klock:   # one pair/size at a time; other pairs are not held up
            have = self.data.setdefault(key, {})
            snow = self.client.server_now()
            closed_end = int((snow - 0.5) // sec) * sec   # end of the newest closed candle
            # fetch only when the cache does not yet hold the newest closed candle in its final form
            if not (len(have) >= size and self.fetched.get(key, 0) - 0.5 >= closed_end):
                newest = max(have) if have else 0
                behind = int((closed_end - newest) // sec) + 5 if newest else 1000
                at = snow
                fresh = self._get(aid, 1000 if len(have) < size else max(100, min(1000, behind)), time.time(), sec)
                for c in fresh:
                    have[int(c["from"])] = c
                self.fetched[key] = at
            while len(have) < size:
                oldest = min(have) if have else int(time.time())
                chunk = self._get(aid, 1000, oldest - 1, sec)
                added = 0
                for c in chunk:
                    if int(c["from"]) not in have:
                        have[int(c["from"])] = c
                        added += 1
                if not added:
                    break
            ks = sorted(have)
            for k in ks[:-25000]:
                del have[k]
            closed_until = snow - 0.5   # half a second to settle
            keys = [k for k in ks[-25000:] if k + sec <= closed_until][-size:]
            rows = []
            for k in reversed(keys):  # newest first, like Twelve Data
                c = have[k]
                hi, lo = c.get("max", c.get("high")), c.get("min", c.get("low"))
                if None in (hi, lo, c.get("open"), c.get("close")):
                    continue
                rows.append({"datetime": datetime.fromtimestamp(k, timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                             "open": c["open"], "high": hi, "low": lo, "close": c["close"],
                             "volume": c.get("volume", 0) or 0})
            return rows


SETTINGS_FILE = os.path.join(HERE, "settings.json")
WATCH = {"procs": {}, "port": None, "lock": threading.Lock()}  # "" = the background watcher
SIGNALS = []  # signals the background watcher sent as notifications (shown in the app)
RESULTS_FILE = os.path.join(HERE, "results.json")
try:
    with open(RESULTS_FILE, encoding="utf-8") as _f:
        RESULTS = {x["id"]: x for x in json.load(_f) if isinstance(x, dict) and isinstance(x.get("id"), str)}
except (OSError, ValueError):
    RESULTS = {}  # every graded signal from the background watcher (kept across restarts, for the results analysis)
HEARTS = {}   # latest heartbeat of the background watcher
AI_MODES = ("ai", "oa", "ob", "oc")   # modes served by the OTC AI engine (AI ensemble + strategies A, B, C alone)
AI = {"engine": None}   # the OTC AI signal engine (otc_ai package): signals only, reads candles through Store


def _finite(o):
    """JSON without NaN / Infinity (the browser cannot read those)."""
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {str(k): _finite(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_finite(v) for v in o]
    return o


def ai_notify(title, body, nid):
    """Phone notification for an OTC AI signal or result, only while the OTC AI mode is selected in the app."""
    import shutil
    import subprocess
    st = load_settings()
    if st.get("mkt") not in AI_MODES or st.get("notify") is False:
        return
    log("NOTIFY: " + title + " | " + body.replace("\n", " | "))
    if shutil.which("termux-notification"):
        subprocess.Popen(["termux-notification", "--id", str(nid), "--title", title, "--content", body,
                          "--priority", "high", "--vibrate", "300,150,300", "--sound"])


def ai_post(v):
    """OTC AI signals also appear in the app's 'Signals sent as notifications' list (OTC AI mode only)."""
    if load_settings().get("mkt") not in AI_MODES:
        return
    for x in SIGNALS:
        if x.get("id") == v.get("id"):
            x.update(v)
            break
    else:
        if "pair" in v:
            SIGNALS.append(v)
    del SIGNALS[:-200]


def load_settings():
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            v = json.load(f)
            v = v if isinstance(v, dict) else {}
            if v.get("mkt") in ("zz", "combo", "al"):   # removed strategies (not profitable): Bollinger + EMA 200 instead, as in the app
                v.update({"mkt": "bb", "exp": 5})
            if v.get("mkt") == "wm":   # EMA 95 + MACD + Woodies CCI was removed: All strategies instead, as in the app
                v.update({"mkt": "as", "exp": 1})
            return v
    except (OSError, ValueError):
        return {}


def num(x, lo, hi):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and lo <= x <= hi


def clean_settings(v):
    """Only accept known keys with sane values (the background watcher reads these)."""
    out = {}
    if v.get("mkt") in ("fx", "otc", "tf", "bb", "rs", "eg", "as", "ag", "fr", "dv", "ai", "oa", "ob", "oc"):
        out["mkt"] = v["mkt"]
    names = {k[:3] + "/" + k[3:] if "-OTC" not in k else k[:3] + "/" + k[3:] for k in ASSETS}
    if isinstance(v.get("pairs"), list):
        out["pairs"] = [p for p in v["pairs"] if isinstance(p, str) and p in names][:20]
    if v.get("exp") in (0.5, 1, 2, 3, 5, 10, 15):   # minutes (0.5 = the 30-second expiry)
        out["exp"] = v["exp"]
    if isinstance(v.get("payout"), (int, float)) and 50 <= v["payout"] <= 100:
        out["payout"] = int(v["payout"])
    for k in ("strict", "mtf", "auto", "notify"):
        if isinstance(v.get(k), bool):
            out[k] = v[k]
    t = v.get("tf")
    if isinstance(t, dict):  # Trendline + Fibonacci strategy settings
        tf = {}
        for k, lo, hi in (("tfSec", 5, 60), ("pivot", 1, 20), ("tolMult", 0.01, 5), ("zoneTol", 0.05, 5), ("minZone", 1, 10), ("srLook", 50, 2000),
                          ("minTouches", 2, 10), ("wick", 0.5, 10), ("strongBody", 0.1, 1), ("invLook", 1, 20), ("minScore", 0, 100), ("delaySec", 0, 30),
                          ("stake", 0, 1e6), ("maxStake", 0, 1e6), ("maxDayLoss", 0, 1e7), ("maxConsec", 1, 100), ("maxDay", 1, 1000), ("resumeAt", 0, 10**14)):
            if num(t.get(k), lo, hi):
                tf[k] = t[k]
        if isinstance(t.get("stop"), bool):
            tf["stop"] = t["stop"]
        if isinstance(t.get("fibLevels"), list):
            tf["fibLevels"] = [x for x in t["fibLevels"] if x in (0.236, 0.382, 0.5, 0.618)]
        if isinstance(t.get("show"), dict):
            tf["show"] = {k: bool(t["show"].get(k)) for k in ("tl", "fib", "sr", "mk")}
        if tf:
            out["tf"] = tf
    b = v.get("bb")
    if isinstance(b, dict) and isinstance(b.get("cool"), int) and not isinstance(b.get("cool"), bool) and 0 <= b["cool"] <= 60:
        out["bb"] = {"cool": b["cool"]}  # Bollinger + EMA 200: cooldown candles after each signal
    b = v.get("rs")
    if isinstance(b, dict) and isinstance(b.get("cool"), int) and not isinstance(b.get("cool"), bool) and 0 <= b["cool"] <= 60:
        out["rs"] = {"cool": b["cool"]}  # RSI + BB snap-back: cooldown candles after each signal
    e = v.get("eg")
    if isinstance(e, dict):  # End Game: RSI period, oversold / overbought levels, minimum AI confidence (whole numbers)
        eg = {k: e[k] for k, lo, hi in (("rsi", 2, 50), ("os", 5, 45), ("ob", 55, 95), ("minConf", 0, 100))
              if isinstance(e.get(k), int) and not isinstance(e.get(k), bool) and lo <= e[k] <= hi}
        if eg:
            out["eg"] = eg
    c = v.get("as")
    if isinstance(c, dict):  # All strategies: minimum backtest results, hours between re-tests, strategies switched on (0/1)
        lims = (("minN", 10, 200), ("hours", 1, 12)) + tuple(("on_" + s, 0, 1) for s in ("bb", "rs", "eg"))
        d = {k: c[k] for k, lo, hi in lims if isinstance(c.get(k), int) and not isinstance(c.get(k), bool) and lo <= c[k] <= hi}
        if d:
            out["as"] = d
    a = v.get("ag")
    if isinstance(a, dict):  # Alligator + RSI 50: candle size (30 or 60 seconds), EARLY signals on (1) / off (0)
        d = {k: a[k] for k, ok in (("tfSec", (30, 60)), ("early", (0, 1))) if isinstance(a.get(k), int) and not isinstance(a.get(k), bool) and a[k] in ok}
        if d:
            out["ag"] = d
    f = v.get("fr")
    if isinstance(f, dict) and f.get("stop") in ("fractal", "loss"):  # Fractal + RSI 50: when a cycle of trades stops
        out["fr"] = {"stop": f["stop"]}
    return out


def make_handler(store):
    class H(BaseHTTPRequestHandler):
        server_version = "PremamuluLive"
        sys_version = ""

        def log_message(self, fmt, *args):
            pass

        def _send(self, code, body, ctype, cache="no-store"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; script-src 'self' 'unsafe-inline'; worker-src 'self' blob:; "
                             "style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; "
                             "frame-src https://s.tradingview.com https://www.tradingview.com; "
                             "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
            self.send_header("Content-Length", str(len(body)))
            try:
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass  # Chrome stopped waiting (page refreshed or closed): nothing to send it

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj).encode(), "application/json")

        def do_GET(self):
            u = urlparse(self.path)
            host = (self.headers.get("Host") or "").split(":")[0]
            if host not in ("localhost", "127.0.0.1"):  # blocks DNS-rebinding tricks
                return self._send(403, b"forbidden", "text/plain")
            if u.path == "/api/candles":
                q = parse_qs(u.query)
                sym = (q.get("symbol") or [""])[0]
                try:
                    size = max(10, min(20000, int((q.get("outputsize") or ["100"])[0])))
                except ValueError:
                    size = 100
                sec = INTERVALS.get((q.get("interval") or ["5min"])[0], CANDLE_SECONDS)
                if sym not in ASSETS:
                    return self._json({"status": "error", "message": "Unknown pair"})
                try:
                    return self._json({"status": "ok", "values": store.candles(sym, size, sec)})
                except Exception as e:  # noqa: BLE001
                    log("Candle error:", str(e)[:160])
                    return self._json({"status": "error", "message": str(e)[:160]})
            if u.path == "/api/status":
                alive = any(p and p.poll() is None for p in list(WATCH["procs"].values()))
                return self._json({"status": getattr(store.client, "status", "?"), "pairs": list(ASSETS), "watcher": alive,
                                   "clock_offset": round(time.time() - store.client.server_now(), 1),
                                   "heartbeat": HEARTS.get("") or None, "iq_requests_per_min": store.rate()})
            if u.path == "/api/signals":
                return self._json({"status": "ok", "signals": SIGNALS[-50:]})
            if u.path == "/api/results":
                return self._json({"status": "ok", "trades": sorted(RESULTS.values(), key=lambda x: x.get("closeT") or 0)[-5000:]})
            if u.path == "/api/settings":
                return self._json(load_settings())
            if u.path in ("/api/ai/state", "/api/ai/report"):
                eng = AI["engine"]
                if eng is None:
                    return self._json({"status": "off", "message": "The OTC AI engine is not running (started with --no-ai?)."})
                try:
                    return self._json(_finite(eng.snapshot() if u.path == "/api/ai/state" else eng.report()))
                except Exception as e:  # noqa: BLE001
                    return self._json({"status": "error", "message": str(e)[:160]})
            if u.path in STATIC:
                name, ctype = STATIC[u.path]
                p = os.path.join(WEB, name)
                if os.path.exists(p):
                    with open(p, "rb") as f:
                        return self._send(200, f.read(), ctype, "no-cache")
            return self._send(404, b"not found", "text/plain")

        def do_POST(self):
            u = urlparse(self.path)
            host = (self.headers.get("Host") or "").split(":")[0]
            origin = self.headers.get("Origin")
            # same phone only, JSON only (a web page elsewhere cannot send this), small bodies only
            if host not in ("localhost", "127.0.0.1") or u.path not in ("/api/settings", "/api/signals", "/api/heartbeat", "/api/test-notify", "/api/results",
                                                                                "/api/ai/train", "/api/ai/rollback", "/api/ai/margin"):
                return self._send(403, b"forbidden", "text/plain")
            if origin and urlparse(origin).hostname not in ("localhost", "127.0.0.1"):
                return self._send(403, b"forbidden", "text/plain")
            if "application/json" not in (self.headers.get("Content-Type") or ""):
                return self._send(415, b"json only", "text/plain")
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n <= 0 or n > (65536 if u.path == "/api/results" else 4096):
                    raise ValueError
                v = json.loads(self.rfile.read(n).decode("utf-8"))
                if not isinstance(v, dict):
                    raise ValueError
            except (ValueError, UnicodeDecodeError):
                return self._json({"status": "error", "message": "bad settings"}, 400)
            if u.path.startswith("/api/ai/"):   # OTC AI engine controls: train, roll back a model, choose the safety margin
                eng = AI["engine"]
                if eng is None:
                    return self._json({"status": "off"})
                if u.path == "/api/ai/train":
                    return self._json({"status": "ok" if eng.train_now("button in the app") else "busy"})
                if u.path == "/api/ai/rollback":
                    e = v.get("expiry")
                    if e not in eng.cfg["expiries"]:
                        return self._json({"status": "error", "message": "bad expiry"}, 400)
                    ver = eng.rollback(e)
                    return self._json({"status": "ok" if ver else "error", "version": ver, "message": None if ver else "no fallback model to restore"})
                m = v.get("margin")
                return self._json({"status": "ok" if eng.set_margin(m) else "error"})
            if u.path == "/api/results":  # graded signals from the background watcher
                rows = v.get("trades")
                if not isinstance(rows, list):
                    return self._json({"status": "error", "message": "bad results"}, 400)
                for r in rows[:200]:
                    if not isinstance(r, dict) or not isinstance(r.get("id"), str) or len(r["id"]) > 80 or r.get("res") not in ("W", "L", "D"):
                        continue
                    RESULTS[r["id"]] = {k: r[k] for k in ("id", "mode", "pair", "side", "exp", "closeT", "res", "dev", "cool", "frozen")
                                        if k in r and isinstance(r[k], (str, int, float, bool, type(None)))}
                if len(RESULTS) > 5000:
                    for k in sorted(RESULTS, key=lambda k: RESULTS[k].get("closeT") or 0)[:len(RESULTS) - 5000]:
                        del RESULTS[k]
                try:
                    with open(RESULTS_FILE, "w", encoding="utf-8") as f:
                        json.dump(list(RESULTS.values()), f)
                except OSError:
                    pass
                return self._json({"status": "ok", "count": len(RESULTS)})
            if u.path == "/api/heartbeat":
                if "" not in WATCH["procs"]:   # a watcher that was just stopped
                    return self._json({"status": "ok"})
                HEARTS[""] = h = {}
                h.update({k: v[k] for k in ("at", "last", "mkt", "exp", "pairs", "today", "notify")
                              if k in v and isinstance(v[k], (str, int, float, bool, type(None)))})
                return self._json({"status": "ok"})
            if u.path == "/api/test-notify":
                import shutil
                import subprocess
                if not shutil.which("termux-notification"):
                    return self._json({"status": "error", "message": "termux-notification is not installed. In Termux run: pkg install termux-api (and install the Termux:API app from F-Droid)."})
                subprocess.Popen(["termux-notification", "--id", "97", "--title", "✅ Premamulu test notification",
                                  "--content", "Notifications work. Signals and WIN/LOSS results will look like this.",
                                  "--priority", "high", "--vibrate", "300,150,300", "--sound"])
                return self._json({"status": "ok"})
            if u.path == "/api/signals" and v.get("clear") is True:   # "Clear list" in the app: only this list
                SIGNALS.clear()
                return self._json({"status": "ok"})
            if u.path == "/api/signals":   # the background watcher reports its signals and results here
                sid = v.get("id")
                if not isinstance(sid, str) or len(sid) > 80:
                    return self._json({"status": "error", "message": "bad signal"}, 400)
                keep = {k: v[k] for k in ("id", "pair", "side", "label", "mode", "exp", "closeT", "expiryAt", "until", "entry", "exit",
                                          "res", "conf", "info") if k in v and isinstance(v[k], (str, int, float, type(None)))}
                for x in SIGNALS:
                    if x.get("id") == sid:
                        x.update(keep)
                        break
                else:
                    if "pair" in keep:  # a late result for a signal that was cleared is ignored
                        SIGNALS.append(keep)
                del SIGNALS[:-200]
                return self._json({"status": "ok"})
            cur = load_settings()
            cur.update(clean_settings(v))
            try:
                with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                    json.dump(cur, f)
            except OSError:
                return self._json({"status": "error", "message": "could not save"}, 500)
            sync_watchers()
            return self._json({"status": "ok", "settings": cur})

    return H


def start_watcher(port):
    """Run the analysis 24/7 in the background (Node.js) and send phone notifications."""
    import shutil
    if "--no-watch" in sys.argv:
        return
    if not shutil.which("node"):
        log("Background alerts are OFF: Node.js is not installed. Run:  pkg install nodejs termux-api")
        return
    if not shutil.which("termux-notification"):
        log("Note: termux-notification not found, alerts will only be printed here. Run:  pkg install termux-api")
        log("      and install the Termux:API app from F-Droid, then allow its notifications.")
    WATCH["port"] = port
    sync_watchers()
    log("Background watcher started: signals and WIN/LOSS results will be sent as notifications.")


def sync_watchers():
    """One background watcher, for the selected strategy only (restarted when the selection changes)."""
    import shutil
    import subprocess
    port, node = WATCH["port"], shutil.which("node")
    if not port or not node:
        return
    mkt = load_settings().get("mkt") or "fx"
    want = [] if mkt in AI_MODES else [""]   # OTC AI: the engine inside this server sends its own notifications
    with WATCH["lock"]:
        procs = WATCH["procs"]
        for k in list(procs):
            # restart on a strategy change, so the strategy you left never sends another signal
            if k not in want or procs[k].poll() is not None or WATCH.get("mkt") != mkt:
                p = procs.pop(k)
                if p.poll() is None:
                    p.terminate()
                HEARTS.pop(k, None)
        for k in want:
            if k not in procs:
                procs[k] = subprocess.Popen([node, os.path.join(HERE, "watcher.js"), "--port", str(port)], cwd=HERE)
                WATCH["mkt"] = mkt
                log("Background watcher now follows: " + {"fx": "Forex & commodities", "otc": "OTC", "tf": "Trendline + Fib", "bb": "Bollinger + EMA 200", "rs": "RSI + BB snap-back", "eg": "End Game (AI RSI Reversal)", "as": "All strategies", "ag": "Alligator + RSI 50", "fr": "Fractal + RSI 50", "dv": "Darvas Box breakout"}.get(mkt, mkt) + " only.")
        if not want and WATCH.get("mkt") != mkt:
            WATCH["mkt"] = mkt
            log("%s mode: notifications come from the OTC AI engine in this server." % {"ai": "OTC AI", "oa": "OTC A (EMA trend pullback)",
                "ob": "OTC B (Bollinger mean reversion)", "oc": "OTC C (S/R breakout retest)"}[mkt])


def stop_watchers():
    with WATCH["lock"]:
        for p in WATCH["procs"].values():
            if p.poll() is None:
                p.terminate()
        WATCH["procs"].clear()


class QuietServer(ThreadingHTTPServer):
    """Does not print a long error when the browser closes a connection early."""
    daemon_threads = True

    def handle_error(self, request, client_address):
        err = sys.exc_info()[1]
        if isinstance(err, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            return
        log("Request error:", str(err)[:160])


def main():
    cfg = load_config()
    port = int(cfg.get("PORT", "8080"))
    if "--demo-data" in sys.argv:
        client = DemoClient()
        log("DEMO DATA mode: fake candles, no IQ Option login.")
    else:
        try:
            import requests  # noqa: F401
            import websocket  # noqa: F401
        except ImportError:
            print("Missing packages. Run:  pip install websocket-client requests")
            sys.exit(1)
        email = cfg.get("IQ_EMAIL") or input("IQ Option DEMO account email: ").strip()
        password = cfg.get("IQ_PASSWORD") or getpass.getpass("Password (hidden, not saved): ")
        client = IQClient(email, password)
        try:
            client.connect()
        except Exception as e:  # noqa: BLE001
            print("Could not connect:", e)
            sys.exit(1)
    if isinstance(client, IQClient):
        threading.Thread(target=client.watchdog, daemon=True).start()
    store = Store(client)
    if "--no-ai" not in sys.argv:
        try:
            from otc_ai.engine import Engine
            AI["engine"] = Engine(store, HERE, settings=load_settings, notify=ai_notify, post=ai_post, log=log,
                                  demo=isinstance(client, DemoClient))
            AI["engine"].start()
            log("OTC AI engine started (signals only, OTC candles, uses this server's IQ Option connection).")
        except Exception as e:  # noqa: BLE001  (the rest of the app keeps working)
            log("OTC AI engine could not start: " + str(e)[:160])
    srv = QuietServer(("127.0.0.1", port), make_handler(store))
    log(f"Premamulu Live is running. Open  http://localhost:{port}  in Chrome on this phone.")
    log("Keep Termux open. Press Ctrl+C to stop.")
    import signal
    signal.signal(signal.SIGTERM, lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))  # pkill = clean stop
    threading.Thread(target=lambda: (time.sleep(2), start_watcher(port)), daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        log("Stopped.")
    finally:
        stop_watchers()


if __name__ == "__main__":
    main()
