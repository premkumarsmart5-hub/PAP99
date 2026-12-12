"""The candle cache shared by the app, the All 3 strategy copies and the background watchers.
Run:  python3 tests/store_cache_test.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server  # noqa: E402

fails = 0


def ok(name, cond, extra=""):
    global fails
    print(("PASS " if cond else "FAIL ") + name, extra)
    fails += 0 if cond else 1


class Clock:
    t = 1797000000.0


class FakeIQ:
    """IQ Option stand-in: returns candles up to 'now', the newest one still forming (its close changes)."""
    def __init__(self):
        self.calls = 0

    def server_now(self):
        return Clock.t

    def get_candles(self, aid, count, to_ts, sec):
        self.calls += 1
        now = Clock.t
        end = int(now // sec) * sec            # the candle forming now starts here
        out = []
        for k in range(int(count) - 1, -1, -1):
            t = end - k * sec
            if t > to_ts:
                continue
            forming = t + sec > now
            out.append({"from": t, "open": 1.0, "max": 2.0, "min": 0.5, "close": 1.5 if forming else 1.0})
        return out


iq = FakeIQ()
st = server.Store(iq)
server.time.time = lambda: Clock.t          # the store also uses the local clock
sym, sec = "EURUSD-OTC", 5
Clock.t = 1797000002.0                       # 2 s into a 5-second candle
a = st.candles(sym, 50, sec)
n0 = iq.calls
b = st.candles(sym, 50, sec)
c = st.candles(sym, 50, sec)
ok("Same candle, three requests (app copy + watchers): only the first goes to IQ Option", iq.calls == n0 and a == b == c, f"({n0} call(s) for the first)")
ok("Only closed candles are served", all(server.datetime.strptime(r["datetime"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=server.timezone.utc).timestamp() + sec <= Clock.t for r in a))
Clock.t += 5                                 # next candle closed
d = st.candles(sym, 50, sec)
ok("After the next candle closes, the cache fetches again (one request)", iq.calls == n0 + 1 and d[0]["datetime"] != a[0]["datetime"])
ok("A candle fetched while it was still forming is served with its FINAL values once closed", d[0]["close"] == 1.0, f"(close {d[0]['close']})")
Clock.t += 0.3
st.candles(sym, 50, sec)
ok("Within the same candle again: no new request", iq.calls == n0 + 1)
Clock.t += 60                                # 12 candles missed (e.g. phone asleep)
e = st.candles(sym, 50, sec)
times = [r["datetime"] for r in e]
ok("After a pause the missing candles are filled (no gap)", len(e) == 50 and len(set(times)) == 50)
st.candles("GBPUSD-OTC", 50, 60)
ok("Other pairs / candle sizes have their own cache", ("GBPUSD-OTC", 60) in st.data and (sym, sec) in st.data)
ok("Requests in the last minute are counted for the status line (older ones drop out)", st.rate() == 2, f"({st.rate()} of {iq.calls} total)")
print("\n" + ("all passed" if not fails else f"{fails} failed"))
sys.exit(1 if fails else 0)
