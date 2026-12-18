"""SQLite journal: telemetry, every action with its verdict, and ASTRA's notes."""
from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from .models import Decision, Telemetry, Verdict

SCHEMA = """
CREATE TABLE IF NOT EXISTS telemetry (ts REAL PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS actions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, source TEXT, tool TEXT,
  requested TEXT, applied TEXT, allowed INTEGER, notes TEXT, reason TEXT);
CREATE TABLE IF NOT EXISTS decisions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, model TEXT, latency_s REAL, summary TEXT,
  effort TEXT, input_tokens INTEGER, cached_tokens INTEGER, output_tokens INTEGER, cost_usd REAL);
"""


class Journal:
    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript(SCHEMA)
        self.lock = threading.Lock()

    def telemetry(self, t: Telemetry) -> None:
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO telemetry VALUES (?, ?)", (t.ts, json.dumps(t.to_dict())))
            self.db.commit()

    def action(self, v: Verdict, ts: float) -> None:
        a = v.action
        with self.lock:
            self.db.execute(
                "INSERT INTO actions (ts, source, tool, requested, applied, allowed, notes, reason) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (ts, a.source, a.tool, json.dumps(a.args), json.dumps(v.final_args), int(v.allowed),
                 "; ".join(v.notes), a.reason))
            self.db.commit()

    def decision(self, d: Decision) -> None:
        with self.lock:
            u = d.usage
            self.db.execute(
                "INSERT INTO decisions (ts, model, latency_s, summary, effort, input_tokens, cached_tokens, "
                "output_tokens, cost_usd) VALUES (?,?,?,?,?,?,?,?,?)",
                (d.ts, d.model, d.latency_s, d.summary, d.effort, u.input_tokens if u else 0,
                 u.cached_tokens if u else 0, u.output_tokens if u else 0, u.cost_usd if u else 0.0))
            self.db.commit()

    def usage_since(self, since_ts: float) -> dict:
        with self.lock:
            r = self.db.execute(
                "SELECT COUNT(*), COALESCE(SUM(input_tokens),0), COALESCE(SUM(cached_tokens),0), "
                "COALESCE(SUM(output_tokens),0), COALESCE(SUM(cost_usd),0) FROM decisions WHERE ts >= ?",
                (since_ts,)).fetchone()
        return {"decisions": r[0], "input_tokens": r[1], "cached_tokens": r[2], "output_tokens": r[3],
                "cost_usd": round(r[4], 4)}

    def recent_telemetry(self, n: int = 720) -> list[dict]:
        with self.lock:
            rows = self.db.execute("SELECT data FROM telemetry ORDER BY ts DESC LIMIT ?", (n,)).fetchall()
        return [json.loads(r[0]) for r in reversed(rows)]

    def recent_decisions(self, n: int = 20) -> list[dict]:
        with self.lock:
            rows = self.db.execute(
                "SELECT ts, model, latency_s, summary, effort, cost_usd FROM decisions ORDER BY id DESC LIMIT ?",
                (n,)).fetchall()
        return [{"ts": r[0], "model": r[1], "latency_s": r[2], "summary": r[3], "effort": r[4], "cost_usd": r[5]}
                for r in rows]

    def recent_actions(self, n: int = 50) -> list[dict]:
        with self.lock:
            rows = self.db.execute(
                "SELECT ts, source, tool, applied, allowed, notes, reason FROM actions ORDER BY id DESC LIMIT ?",
                (n,)).fetchall()
        return [dict(ts=r[0], source=r[1], tool=r[2], applied=json.loads(r[3]), allowed=bool(r[4]),
                     notes=r[5], reason=r[6]) for r in rows]
