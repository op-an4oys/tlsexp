"""Sqlite cache so repeated cron runs stay off the network."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from model import CertResult

DEFAULT_TTL = 900
SCHEMA = """
CREATE TABLE IF NOT EXISTS results (
    label TEXT PRIMARY KEY,
    fetched_at REAL NOT NULL,
    payload TEXT NOT NULL
)
"""


def default_path() -> Path:
    return Path.home() / ".cache" / "tlsexp" / "results.sqlite3"


class ResultCache:
    """Stores the last result per host label for a short window."""

    def __init__(self, path: Path | None = None, ttl: int = DEFAULT_TTL) -> None:
        self.path = Path(path) if path is not None else default_path()
        self.ttl = ttl
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.execute(SCHEMA)
        self.conn.commit()

    def get(self, label: str, threshold: int) -> CertResult | None:
        row = self.conn.execute(
            "SELECT fetched_at, payload FROM results WHERE label = ?", (label,)
        ).fetchone()
        if row is None:
            return None
        fetched_at, payload = row
        if time.time() - fetched_at > self.ttl:
            return None
        data = json.loads(payload)
        if data.get("threshold") != threshold:
            return None
        return CertResult(**data["result"])

    def put(self, result: CertResult, threshold: int) -> None:
        payload = json.dumps(
            {
                "threshold": threshold,
                "result": {
                    "host": result.host,
                    "port": result.port,
                    "ok": result.ok,
                    "days_left": result.days_left,
                    "not_after": result.not_after,
                    "error": result.error,
                },
            }
        )
        self.conn.execute(
            "INSERT INTO results (label, fetched_at, payload) VALUES (?, ?, ?) "
            "ON CONFLICT(label) DO UPDATE SET fetched_at = excluded.fetched_at, payload = excluded.payload",
            (result.label, time.time(), payload),
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()
