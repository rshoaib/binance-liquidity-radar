"""SQLite persistence for single-worker paper simulation.

Set PAPER_DB_PATH to a path on a persistent mounted disk for durability.
"""
import json
import os
import sqlite3

DB_PATH = os.environ.get("PAPER_DB_PATH", "paper_trades.sqlite3")


class PaperStore:
    def __init__(self, path=DB_PATH):
        self.path = path
        with self.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS paper_state (key TEXT PRIMARY KEY, value TEXT NOT NULL)")

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def load(self):
        with self.connect() as db:
            rows = db.execute("SELECT key,value FROM paper_state").fetchall()
        return {key: json.loads(value) for key, value in rows}

    def save(self, **values):
        with self.connect() as db:
            db.executemany(
                "INSERT INTO paper_state(key,value) VALUES (?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                [(k, json.dumps(v)) for k, v in values.items()],
            )
