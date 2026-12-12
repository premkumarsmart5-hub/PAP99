"""Reconnect test with a fake websocket library (no network, no login).
Reproduces the phone bug: the library drops its socket (sock = None) without the server hearing
about it, so every request failed with 'Connection is already closed.'. Run:  python3 tests/reconnect_test.py"""
import json, os, sys, threading, time, types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
fails = 0


def ok(name, cond, extra=""):
    global fails
    print(("PASS " if cond else "FAIL ") + name, extra)
    fails += 0 if cond else 1


class Closed(Exception):
    pass


class FakeSock:
    connected = True


class FakeApp:
    made = []

    def __init__(self, url, header=None, on_open=None, on_message=None, on_close=None, on_error=None):
        self.on_open, self.on_message, self.on_close, self.on_error = on_open, on_message, on_close, on_error
        self.sock = None
        FakeApp.made.append(self)

    def run_forever(self, **kw):
        self.sock = FakeSock()
        self.on_open(self)
        self.on_message(self, json.dumps({"name": "timeSync", "msg": int(time.time() * 1000)}))
        self.on_message(self, json.dumps({"name": "profile", "msg": {"balances": [{"type": 4}]}}))

    def send(self, data):
        if self.sock is None:  # exactly what websocket-client does
            raise Closed("Connection is already closed.")
        m = json.loads(data)
        if m.get("name") == "sendMessage":
            b = m["msg"]["body"]
            t0 = b["to"] - b["count"] * b["size"]
            c = [{"from": t0 + k * b["size"], "open": 1, "close": 1, "max": 1, "min": 1} for k in range(b["count"])]
            threading.Timer(0.01, lambda: self.on_message(self, json.dumps({"name": "candles", "msg": {"candles": c}}))).start()

    def close(self):
        self.sock = None


sys.modules["websocket"] = types.SimpleNamespace(WebSocketApp=FakeApp)
sys.modules.setdefault("requests", types.SimpleNamespace())
import server  # noqa: E402

server.log = lambda *a: print("   log:", *a)
cl = server.IQClient("x", "y")
cl.ssid = "fake"
cl.connect()
ok("connects (fake)", cl.alive() and len(FakeApp.made) == 1)
r = cl.get_candles(76, 5, time.time(), 5)
ok("candles arrive", isinstance(r, list) and len(r) == 5)

# the bug: the library drops the socket silently, our flag still says connected
cl.ws.sock = None
ok("dead socket is noticed although the flag says connected", cl.status == "connected" and not cl.alive())
r = cl.get_candles(76, 5, time.time(), 5)
ok("next request reconnects by itself and returns candles", isinstance(r, list) and len(r) == 5 and len(FakeApp.made) == 2 and cl.alive())

# send raising mid-request (socket closes between the check and the send)
orig = FakeApp.send
n = {"k": 0}
def flaky(self, data):
    if n["k"] == 0 and json.loads(data).get("name") == "sendMessage":
        n["k"] = 1
        raise Closed("Connection is already closed.")
    return orig(self, data)
FakeApp.send = flaky
r = cl.get_candles(76, 5, time.time(), 5)
FakeApp.send = orig
ok("a send that fails with 'Connection is already closed.' is retried on a new connection", isinstance(r, list) and len(FakeApp.made) == 3)

# watchdog uses the real socket state
cl.ws.sock = None
th = threading.Thread(target=cl.watchdog, daemon=True)
th.start()
for _ in range(80):
    if cl.alive() and len(FakeApp.made) == 4:
        break
    time.sleep(0.1)
ok("background watchdog reconnects a silently dropped socket within ~5 s", cl.alive() and len(FakeApp.made) == 4)

# connection that cannot be restored -> friendly error, no crash
def boom(self, **kw):
    return  # never opens: no socket, no login reply
FakeApp.run_forever = boom
cl.ws.sock = None
cl.connect_timeout = 0
server_wait = threading.Event.wait
threading.Event.wait = lambda self, t=None: server_wait(self, 0.05)
try:
    cl.get_candles(76, 5, time.time(), 5)
    ok("network down -> clear error", False)
except RuntimeError as e:
    ok("network down -> clear error, server keeps running", "Reconnecting" in str(e), f"({e})")
threading.Event.wait = server_wait
print(f"\n{'all passed' if not fails else str(fails) + ' failed'}")
sys.exit(1 if fails else 0)
