from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from app.config import settings


def _conn() -> sqlite3.Connection:
    db_path: Path = settings.sqlite_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS qa_usage (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_hash TEXT NOT NULL,
                day_utc TEXT NOT NULL,
                ticker TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS hitl_feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT NOT NULL,
                quote_id TEXT NOT NULL,
                action TEXT NOT NULL,
                analyst_note TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_qa_usage_day ON qa_usage(day_utc)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_hitl_ticker ON hitl_feedback(ticker)")


def hash_client(client_ip: str, user_agent: str) -> str:
    raw = f"{client_ip}|{user_agent}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:32]


def get_qa_quota(client_hash: str) -> Dict[str, int]:
    init_db()
    day_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _conn() as conn:
        user_used = int(
            conn.execute("SELECT COUNT(*) FROM qa_usage WHERE client_hash = ?", (client_hash,)).fetchone()[0]
        )
        global_used = int(
            conn.execute("SELECT COUNT(*) FROM qa_usage WHERE day_utc = ?", (day_utc,)).fetchone()[0]
        )
    return {
        "user_used": user_used,
        "user_limit": settings.brief_user_limit,
        "user_remaining": max(0, settings.brief_user_limit - user_used),
        "global_used": global_used,
        "global_limit": settings.brief_global_daily_limit,
        "global_remaining": max(0, settings.brief_global_daily_limit - global_used),
    }


def record_qa_usage(client_hash: str, ticker: str) -> None:
    init_db()
    now = datetime.now(timezone.utc)
    with _conn() as conn:
        conn.execute(
            "INSERT INTO qa_usage (client_hash, day_utc, ticker, created_at) VALUES (?, ?, ?, ?)",
            (client_hash, now.strftime("%Y-%m-%d"), ticker, now.isoformat()),
        )


def record_hitl_feedback(ticker: str, quote_id: str, action: str, analyst_note: str) -> Dict[str, Any]:
    init_db()
    now = datetime.now(timezone.utc).isoformat()
    with _conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO hitl_feedback (ticker, quote_id, action, analyst_note, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (ticker, quote_id, action, analyst_note, now),
        )
        row_id = cur.lastrowid
        total = int(conn.execute("SELECT COUNT(*) FROM hitl_feedback").fetchone()[0])
    return {"id": row_id, "ticker": ticker, "quote_id": quote_id, "action": action, "created_at": now, "total_traces": total}


def list_hitl_feedback(limit: int = 20) -> List[Dict[str, Any]]:
    init_db()
    with _conn() as conn:
        rows = conn.execute(
            "SELECT id, ticker, quote_id, action, analyst_note, created_at FROM hitl_feedback ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]
