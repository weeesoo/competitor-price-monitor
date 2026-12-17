"""SQLite history: every price ever seen, every alert ever sent.

A file is enough here too, but price history grows without bound and the
questions asked of it are "what was the price before this one" and "did we
already alert about this", which is exactly what SQLite is for.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from .models import Alert, Snapshot

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    label TEXT,
    started_at TEXT,
    finished_at TEXT,
    offers INTEGER DEFAULT 0,
    alerts INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    product_id TEXT NOT NULL,
    competitor TEXT NOT NULL,
    price REAL,
    currency TEXT,
    in_stock INTEGER,
    title TEXT,
    method TEXT,
    captured_at TEXT,
    source TEXT
);
CREATE INDEX IF NOT EXISTS idx_snapshot_lookup ON snapshots(product_id, competitor, id DESC);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    product_id TEXT,
    competitor TEXT,
    kind TEXT,
    old_value TEXT,
    new_value TEXT,
    message TEXT,
    severity TEXT,
    created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_alert_lookup ON alerts(product_id, competitor, kind, created_at);
"""


class Store:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # -- runs ----------------------------------------------------------
    def start_run(self, run_id: str, label: str, started_at: str) -> None:
        self.conn.execute(
            "INSERT INTO runs (id, label, started_at) VALUES (?, ?, ?)", (run_id, label, started_at)
        )
        self.conn.commit()

    def finish_run(self, run_id: str, finished_at: str, offers: int, alerts: int) -> None:
        self.conn.execute(
            "UPDATE runs SET finished_at = ?, offers = ?, alerts = ? WHERE id = ?",
            (finished_at, offers, alerts, run_id),
        )
        self.conn.commit()

    # -- snapshots -----------------------------------------------------
    def add_snapshot(self, snapshot: Snapshot, run_id: str = "") -> Snapshot:
        cursor = self.conn.execute(
            """INSERT INTO snapshots
               (run_id, product_id, competitor, price, currency, in_stock, title, method, captured_at, source)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                run_id,
                snapshot.product_id,
                snapshot.competitor,
                snapshot.price,
                snapshot.currency,
                None if snapshot.in_stock is None else int(snapshot.in_stock),
                snapshot.title,
                snapshot.method,
                snapshot.captured_at,
                snapshot.source,
            ),
        )
        self.conn.commit()
        snapshot.id = int(cursor.lastrowid)
        return snapshot

    def latest(self, product_id: str, competitor: str, before_id: int | None = None) -> Snapshot | None:
        query = "SELECT * FROM snapshots WHERE product_id = ? AND competitor = ?"
        params: list = [product_id, competitor]
        if before_id is not None:
            query += " AND id < ?"
            params.append(before_id)
        query += " ORDER BY id DESC LIMIT 1"
        row = self.conn.execute(query, params).fetchone()
        return self._snapshot(row) if row else None

    def snapshots_for_run(self, run_id: str) -> list[Snapshot]:
        rows = self.conn.execute(
            "SELECT * FROM snapshots WHERE run_id = ? ORDER BY product_id, competitor", (run_id,)
        ).fetchall()
        return [self._snapshot(row) for row in rows]

    def history(self, product_id: str, competitor: str, limit: int = 30) -> list[Snapshot]:
        rows = self.conn.execute(
            "SELECT * FROM snapshots WHERE product_id = ? AND competitor = ? ORDER BY id DESC LIMIT ?",
            (product_id, competitor, limit),
        ).fetchall()
        return [self._snapshot(row) for row in rows]

    # -- alerts --------------------------------------------------------
    def add_alert(self, alert: Alert, run_id: str = "") -> Alert:
        self.conn.execute(
            """INSERT INTO alerts
               (run_id, product_id, competitor, kind, old_value, new_value, message, severity, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                run_id,
                alert.product_id,
                alert.competitor,
                alert.kind,
                alert.old_value,
                alert.new_value,
                alert.message_ar,
                alert.severity,
                alert.created_at,
            ),
        )
        self.conn.commit()
        return alert

    def alerts_for_run(self, run_id: str) -> list[Alert]:
        rows = self.conn.execute(
            "SELECT * FROM alerts WHERE run_id = ? ORDER BY id", (run_id,)
        ).fetchall()
        return [
            Alert(
                kind=row["kind"],
                product_id=row["product_id"],
                competitor=row["competitor"],
                message_ar=row["message"],
                old_value=row["old_value"] or "",
                new_value=row["new_value"] or "",
                severity=row["severity"] or "warning",
                created_at=row["created_at"] or "",
            )
            for row in rows
        ]

    def has_recent_alert(self, product_id: str, competitor: str, kind: str, since_iso: str) -> bool:
        row = self.conn.execute(
            """SELECT 1 FROM alerts
               WHERE product_id = ? AND competitor = ? AND kind = ? AND created_at >= ?
               LIMIT 1""",
            (product_id, competitor, kind, since_iso),
        ).fetchone()
        return row is not None

    @staticmethod
    def _snapshot(row: sqlite3.Row) -> Snapshot:
        return Snapshot(
            id=row["id"],
            product_id=row["product_id"],
            competitor=row["competitor"],
            price=row["price"],
            currency=row["currency"],
            in_stock=None if row["in_stock"] is None else bool(row["in_stock"]),
            title=row["title"],
            method=row["method"],
            captured_at=row["captured_at"],
            source=row["source"],
        )
