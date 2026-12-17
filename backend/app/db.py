"""SQLite persistence. JSON columns hold structured documents (PO lines, extraction, match results)."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from .config import settings

_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS vendors (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    gstin TEXT,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS purchase_orders (
    po_number TEXT PRIMARY KEY,
    vendor_id TEXT NOT NULL,
    po_date TEXT,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS grns (
    grn_number TEXT PRIMARY KEY,
    po_number TEXT NOT NULL,
    received_date TEXT,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS invoices (
    id TEXT PRIMARY KEY,
    vendor_id TEXT,
    vendor_name TEXT,
    invoice_number TEXT,
    invoice_date TEXT,
    po_number TEXT,
    total_amount REAL,
    status TEXT NOT NULL,
    source TEXT NOT NULL,
    file_name TEXT,
    file_path TEXT,
    file_sha256 TEXT,
    extracted TEXT,
    match_result TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_inv_vendor ON invoices(vendor_id, invoice_number);
CREATE INDEX IF NOT EXISTS idx_inv_sha ON invoices(file_sha256);
CREATE TABLE IF NOT EXISTS investigations (
    id TEXT PRIMARY KEY,
    invoice_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    result TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id TEXT NOT NULL,
    action TEXT NOT NULL,
    notes TEXT,
    final_outcome TEXT,
    credit_note_number TEXT,
    credit_note_amount REAL,
    reviewer TEXT NOT NULL,
    ai_recommended_action TEXT,
    investigation_id TEXT,
    retained INTEGER NOT NULL DEFAULT 0,
    memory_document_id TEXT,
    memory_error TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS memory_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    operation TEXT NOT NULL,
    backend TEXT NOT NULL,
    vendor_id TEXT,
    invoice_id TEXT,
    request TEXT,
    response TEXT,
    success INTEGER NOT NULL,
    error TEXT,
    latency_ms INTEGER
);
CREATE TABLE IF NOT EXISTS vendor_onboarding (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vendor_id TEXT NOT NULL,
    invoice_id TEXT NOT NULL,
    reviewer TEXT NOT NULL,
    extracted TEXT NOT NULL,
    approved TEXT NOT NULL,
    edits TEXT NOT NULL,
    checks TEXT NOT NULL,
    linked_invoices TEXT NOT NULL,
    memory_ok INTEGER NOT NULL DEFAULT 0,
    memory_error TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS local_memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id TEXT UNIQUE,
    vendor_id TEXT,
    content TEXT NOT NULL,
    context TEXT,
    metadata TEXT,
    tags TEXT,
    timestamp TEXT,
    created_at TEXT NOT NULL
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _connect() -> sqlite3.Connection:
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.database_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


_conn: sqlite3.Connection | None = None


def get_conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = _connect()
        _conn.executescript(SCHEMA)
    return _conn


@contextmanager
def tx() -> Iterator[sqlite3.Connection]:
    with _lock:
        conn = get_conn()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def query(sql: str, params: tuple | dict = ()) -> list[dict[str, Any]]:
    with _lock:
        return [dict(r) for r in get_conn().execute(sql, params).fetchall()]


def query_one(sql: str, params: tuple | dict = ()) -> dict[str, Any] | None:
    rows = query(sql, params)
    return rows[0] if rows else None


def dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)


def loads(text: str | None, default: Any = None) -> Any:
    if text is None or text == "":
        return default
    return json.loads(text)


def reset_all() -> None:
    """Drop and recreate every table (used by the seed script)."""
    global _conn
    with _lock:
        if _conn is not None:
            _conn.close()
            _conn = None
        if settings.database_path.exists():
            settings.database_path.unlink()
        for suffix in ("-wal", "-shm"):
            p = settings.database_path.with_name(settings.database_path.name + suffix)
            if p.exists():
                p.unlink()
        get_conn()
