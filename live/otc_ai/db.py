"""SQLite storage (Python standard library). All times are UTC epoch seconds. Unique keys stop duplicate candles and
duplicate signals. Every call is guarded: a database error is logged and reported, never crashes the engine."""
import json
import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS market_candles (asset TEXT NOT NULL, tf INTEGER NOT NULL, ts INTEGER NOT NULL,
  o REAL NOT NULL, h REAL NOT NULL, l REAL NOT NULL, c REAL NOT NULL, received_at INTEGER NOT NULL,
  PRIMARY KEY (asset, tf, ts));
CREATE TABLE IF NOT EXISTS feature_snapshots (asset TEXT NOT NULL, ts INTEGER NOT NULL, regime TEXT, features TEXT,
  probs TEXT, models TEXT, created_at INTEGER NOT NULL, PRIMARY KEY (asset, ts));
CREATE TABLE IF NOT EXISTS strategy_results (asset TEXT NOT NULL, ts INTEGER NOT NULL, strategy TEXT NOT NULL,
  dir INTEGER NOT NULL, why TEXT, regime TEXT, eligible INTEGER NOT NULL, PRIMARY KEY (asset, ts, strategy));
CREATE TABLE IF NOT EXISTS trading_signals (id TEXT PRIMARY KEY, asset TEXT NOT NULL, direction TEXT NOT NULL,
  expiry INTEGER NOT NULL, candle_ts INTEGER NOT NULL, entry_ts INTEGER NOT NULL, expiry_ts INTEGER NOT NULL,
  entry_ref REAL NOT NULL, entry_price REAL, call_prob REAL, put_prob REAL, threshold REAL,
  regime TEXT NOT NULL, strategy TEXT NOT NULL, payout REAL NOT NULL, model_version TEXT, status TEXT NOT NULL,
  created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL, mode TEXT NOT NULL DEFAULT 'ai',
  UNIQUE (mode, asset, direction, expiry, candle_ts));
CREATE TABLE IF NOT EXISTS signal_outcomes (signal_id TEXT PRIMARY KEY REFERENCES trading_signals(id),
  entry_price REAL, exit_price REAL, result TEXT NOT NULL, profit REAL NOT NULL, settled_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS model_versions (version TEXT PRIMARY KEY, expiry INTEGER NOT NULL, name TEXT NOT NULL,
  kind TEXT NOT NULL, status TEXT NOT NULL, path TEXT NOT NULL, created_at INTEGER NOT NULL, rows INTEGER NOT NULL,
  data_from INTEGER, data_to INTEGER, metrics TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS model_performance (id INTEGER PRIMARY KEY AUTOINCREMENT, model_version TEXT NOT NULL,
  expiry INTEGER NOT NULL, kind TEXT NOT NULL, period TEXT, metrics TEXT NOT NULL, created_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS ix_sig_status ON trading_signals(status);
CREATE INDEX IF NOT EXISTS ix_sig_created ON trading_signals(created_at);
"""

OPEN_STATES = ("GENERATED", "PENDING_ENTRY", "ACTIVE", "EXPIRED")


class DB:
    def __init__(self, path, log=print):
        self.path, self.log = path, log
        self.lock = threading.RLock()
        self.ok, self.error = True, None
        try:
            self.con = sqlite3.connect(path, check_same_thread=False, timeout=10)
            self.con.execute("PRAGMA journal_mode=WAL")
            self._migrate()
            self.con.executescript(SCHEMA)
            self.con.commit()
        except sqlite3.Error as e:   # database unavailable: everything that needs it returns empty / NO TRADE
            self.ok, self.error = False, str(e)[:200]
            self.log("database error: " + self.error)
            self.con = sqlite3.connect(":memory:", check_same_thread=False)
            self.con.executescript(SCHEMA)

    def _migrate(self):
        """Signals carry a mode: 'ai', or 'oa' / 'ob' / 'oc' in rows kept from the removed OTC A / B / C modes. Older databases have no 'mode' column: rebuild trading_signals with it (old rows = 'ai')."""
        cols = [r[1] for r in self.con.execute("PRAGMA table_info(trading_signals)")]
        if not cols or "mode" in cols:
            return
        self.con.execute("ALTER TABLE trading_signals RENAME TO trading_signals_old")
        self.con.executescript(SCHEMA)
        self.con.execute("INSERT INTO trading_signals (%s, mode) SELECT %s, 'ai' FROM trading_signals_old" % (",".join(cols), ",".join(cols)))
        self.con.execute("DROP TABLE trading_signals_old")
        self.con.commit()

    def _fail(self):
        return not self.ok and self.error and self.error.startswith("unable to open")

    def _run(self, sql, args=(), many=False, fetch=False):
        if self._fail():
            return [] if fetch else 0
        with self.lock:
            try:
                cur = self.con.executemany(sql, args) if many else self.con.execute(sql, args)
                rows = cur.fetchall() if fetch else cur.rowcount
                self.con.commit()
                self.ok, self.error = True, None
                return rows
            except sqlite3.Error as e:
                self.ok, self.error = False, str(e)[:200]
                self.log("database error: " + self.error)
                try:
                    self.con.rollback()
                except sqlite3.Error:
                    pass
                return [] if fetch else 0

    # candles ------------------------------------------------------------
    def add_candles(self, asset, tf, candles):
        """Insert new candles; existing (asset, tf, ts) rows are kept (duplicates rejected). Returns rows added."""
        if not asset.endswith("-OTC"):
            raise ValueError("only OTC data is stored")   # never mix normal forex data into the OTC dataset
        now = int(time.time())
        return self._run("INSERT OR IGNORE INTO market_candles VALUES (?,?,?,?,?,?,?,?)",
                         [(asset, tf, x["t"], x["o"], x["h"], x["l"], x["c"], now) for x in candles], many=True)

    def count_candles(self, asset, tf):
        r = self._run("SELECT COUNT(*) FROM market_candles WHERE asset=? AND tf=?", (asset, tf), fetch=True)
        return r[0][0] if r else 0

    def candles(self, asset, tf, limit=None, until=None):
        q = "SELECT ts,o,h,l,c FROM market_candles WHERE asset=? AND tf=?" + (" AND ts<=?" if until else "") + " ORDER BY ts DESC"
        args = (asset, tf) + ((until,) if until else ())
        if limit:
            q += " LIMIT %d" % int(limit)
        rows = self._run(q, args, fetch=True)
        return [{"t": r[0], "o": r[1], "h": r[2], "l": r[3], "c": r[4]} for r in reversed(rows)]

    def candle_range(self, asset, tf):
        r = self._run("SELECT MIN(ts), MAX(ts), COUNT(*) FROM market_candles WHERE asset=? AND tf=?", (asset, tf), fetch=True)
        return r[0] if r else (None, None, 0)

    # snapshots ------------------------------------------------------------
    def add_snapshot(self, asset, ts, regime, features, probs, models, strategies, eligible):
        now = int(time.time())
        self._run("INSERT OR REPLACE INTO feature_snapshots VALUES (?,?,?,?,?,?,?)",
                  (asset, ts, regime, json.dumps(features), json.dumps(probs), json.dumps(models), now))
        self._run("INSERT OR REPLACE INTO strategy_results VALUES (?,?,?,?,?,?,?)",
                  [(asset, ts, k, v["dir"], v["why"][:200], regime, 1 if k in eligible else 0) for k, v in strategies.items()], many=True)

    # signals ------------------------------------------------------------
    def add_signal(self, s):
        """False when the same mode, asset, direction, expiry and candle already has a signal (duplicate)."""
        s = dict({"mode": "ai"}, **s)
        cols = ("id", "asset", "direction", "expiry", "candle_ts", "entry_ts", "expiry_ts", "entry_ref", "entry_price", "call_prob", "put_prob",
                "threshold", "regime", "strategy", "payout", "model_version", "status", "created_at", "updated_at", "mode")
        n = self._run("INSERT OR IGNORE INTO trading_signals (%s) VALUES (%s)" % (",".join(cols), ",".join("?" * len(cols))),
                      tuple(s.get(k) for k in cols))
        return n == 1

    def set_status(self, sid, status, entry_price=None):
        self._run("UPDATE trading_signals SET status=?, entry_price=COALESCE(?, entry_price), updated_at=? WHERE id=?",
                  (status, entry_price, int(time.time()), sid))

    def settle(self, sid, entry, exit_, result, profit):
        self._run("INSERT OR REPLACE INTO signal_outcomes VALUES (?,?,?,?,?,?)", (sid, entry, exit_, result, profit, int(time.time())))
        self.set_status(sid, result, entry)

    def signals(self, where="1=1", args=(), limit=500):
        rows = self._run("SELECT s.id, s.asset, s.direction, s.expiry, s.candle_ts, s.entry_ts, s.expiry_ts, s.entry_ref, s.entry_price, s.call_prob, "
                         "s.put_prob, s.threshold, s.regime, s.strategy, s.payout, s.model_version, s.status, s.created_at, s.updated_at, s.mode, "
                         "o.exit_price, o.result, o.profit FROM trading_signals s LEFT JOIN signal_outcomes o ON o.signal_id=s.id WHERE "
                         + where + " ORDER BY s.candle_ts DESC LIMIT %d" % int(limit), args, fetch=True)
        cols = ("id", "asset", "direction", "expiry", "candle_ts", "entry_ts", "expiry_ts", "entry_ref", "entry_price", "call_prob", "put_prob",
                "threshold", "regime", "strategy", "payout", "model_version", "status", "created_at", "updated_at", "mode", "exit_price", "result", "profit")
        return [dict(zip(cols, r)) for r in rows]

    def open_signals(self):
        return self.signals("s.status IN (%s)" % ",".join("?" * len(OPEN_STATES)), OPEN_STATES, 2000)

    # models ------------------------------------------------------------
    def add_model(self, m):
        self._run("INSERT OR REPLACE INTO model_versions VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                  (m["version"], m["expiry"], m["name"], m["kind"], m["status"], m["path"], m["created_at"], m["rows"],
                   m.get("data_from"), m.get("data_to"), json.dumps(m.get("metrics", {})), m.get("note", "")))

    def models(self, expiry=None):
        rows = self._run("SELECT * FROM model_versions" + (" WHERE expiry=?" if expiry else "") + " ORDER BY created_at DESC",
                         (expiry,) if expiry else (), fetch=True)
        cols = ("version", "expiry", "name", "kind", "status", "path", "created_at", "rows", "data_from", "data_to", "metrics", "note")
        out = []
        for r in rows:
            d = dict(zip(cols, r))
            d["metrics"] = json.loads(d["metrics"] or "{}")
            out.append(d)
        return out

    def set_model_status(self, version, status, note=None):
        self._run("UPDATE model_versions SET status=?, note=COALESCE(?, note) WHERE version=?", (status, note, version))

    def add_performance(self, version, expiry, kind, period, metrics):
        self._run("INSERT INTO model_performance (model_version, expiry, kind, period, metrics, created_at) VALUES (?,?,?,?,?,?)",
                  (version, expiry, kind, period, json.dumps(metrics), int(time.time())))

    def performance(self, kind, limit=50):
        rows = self._run("SELECT model_version, expiry, kind, period, metrics, created_at FROM model_performance WHERE kind=? ORDER BY id DESC LIMIT %d" % int(limit),
                         (kind,), fetch=True)
        return [{"version": r[0], "expiry": r[1], "kind": r[2], "period": r[3], "metrics": json.loads(r[4]), "at": r[5]} for r in rows]
