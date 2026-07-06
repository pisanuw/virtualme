"""SQLite-backed analytics: conversations, usage, and saved settings.

Stores lightweight usage data so the admin page can show activity and so
cost limits can be enforced. The database file is created automatically.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
from datetime import date, datetime, timezone

log = logging.getLogger(__name__)

# ── Database setup ────────────────────────────────────────────────────────

DB_PATH = os.getenv("ANALYTICS_DB_PATH", os.path.join(os.path.dirname(__file__), "analytics.db"))

_local = threading.local()


def _get_conn() -> sqlite3.Connection:
    """Get a thread-local SQLite connection."""
    if not hasattr(_local, "conn") or _local.conn is None:
        _local.conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _local.conn.row_factory = sqlite3.Row
        _local.conn.execute("PRAGMA journal_mode=WAL")
        _local.conn.execute("PRAGMA busy_timeout=5000")
    return _local.conn


def _init_db():
    """Create tables if they don't exist."""
    conn = _get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS conversations (
            session_id TEXT PRIMARY KEY,
            started_at TEXT NOT NULL,
            last_active TEXT NOT NULL,
            last_active_ts REAL NOT NULL,
            message_count INTEGER NOT NULL DEFAULT 0,
            first_question TEXT NOT NULL DEFAULT '',
            user_email TEXT,
            input_tokens INTEGER NOT NULL DEFAULT 0,
            output_tokens INTEGER NOT NULL DEFAULT 0,
            using_own_key INTEGER NOT NULL DEFAULT 0,
            client_info TEXT NOT NULL DEFAULT '{}'
        );

        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            input_tokens INTEGER NOT NULL DEFAULT 0,
            output_tokens INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (session_id) REFERENCES conversations(session_id)
        );

        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id);
        CREATE INDEX IF NOT EXISTS idx_conversations_last_active ON conversations(last_active_ts);
        CREATE INDEX IF NOT EXISTS idx_conversations_started ON conversations(started_at);
    """)
    conn.commit()


_init_db()
log.info("Analytics DB: %s", DB_PATH)


# ── Helpers ───────────────────────────────────────────────────────────────

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds") + "Z"


# ── Recording ────────────────────────────────────────────────────────────

def record_message(
    session_id: str,
    user_message: str,
    assistant_reply: str,
    input_tokens: int,
    output_tokens: int,
    user_email: str | None = None,
    using_own_key: bool = False,
    client_info: dict | None = None,
):
    """Call after each successful chat exchange."""
    conn = _get_conn()
    now = _now_iso()
    now_ts = datetime.now(timezone.utc).timestamp()

    existing = conn.execute(
        "SELECT session_id FROM conversations WHERE session_id = ?",
        (session_id,),
    ).fetchone()

    if existing is None:
        conn.execute(
            """INSERT INTO conversations
               (session_id, started_at, last_active, last_active_ts, message_count,
                first_question, user_email, input_tokens, output_tokens,
                using_own_key, client_info)
               VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?)""",
            (
                session_id, now, now, now_ts,
                user_message[:200],
                user_email,
                input_tokens, output_tokens,
                1 if using_own_key else 0,
                json.dumps(client_info or {}),
            ),
        )
    else:
        conn.execute(
            """UPDATE conversations
               SET last_active = ?, last_active_ts = ?,
                   message_count = message_count + 1,
                   input_tokens = input_tokens + ?,
                   output_tokens = output_tokens + ?
               WHERE session_id = ?""",
            (now, now_ts, input_tokens, output_tokens, session_id),
        )

    conn.execute(
        "INSERT INTO messages (session_id, role, content, created_at) VALUES (?, ?, ?, ?)",
        (session_id, "user", user_message, now),
    )
    conn.execute(
        """INSERT INTO messages (session_id, role, content, created_at, input_tokens, output_tokens)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (session_id, "assistant", assistant_reply, now, input_tokens, output_tokens),
    )
    conn.commit()


# ── Queries ──────────────────────────────────────────────────────────────

def get_summary() -> dict:
    """Overall summary stats."""
    conn = _get_conn()
    row = conn.execute(
        """SELECT
            COUNT(*) as total_conversations,
            COALESCE(SUM(message_count), 0) as total_messages,
            COALESCE(SUM(input_tokens), 0) as total_input_tokens,
            COALESCE(SUM(output_tokens), 0) as total_output_tokens,
            COALESCE(SUM(CASE WHEN user_email IS NOT NULL THEN 1 ELSE 0 END), 0) as signed_in_conversations
           FROM conversations"""
    ).fetchone()
    return dict(row)


def get_daily_stats(days: int = 7) -> list[dict]:
    """Per-day stats for the last N days."""
    conn = _get_conn()
    today = date.today()
    result = []

    for i in range(days):
        d = date.fromordinal(today.toordinal() - i)
        day_str = d.isoformat()
        day_start = day_str + "T00:00:00Z"
        day_end = day_str + "T23:59:59Z"

        row = conn.execute(
            """SELECT
                COUNT(*) as conversations,
                COALESCE(SUM(message_count), 0) as messages,
                COALESCE(SUM(input_tokens), 0) as input_tokens,
                COALESCE(SUM(output_tokens), 0) as output_tokens
               FROM conversations
               WHERE started_at >= ? AND started_at <= ?""",
            (day_start, day_end),
        ).fetchone()

        result.append({
            "date": day_str,
            "conversations": row["conversations"],
            "messages": row["messages"],
            "input_tokens": row["input_tokens"],
            "output_tokens": row["output_tokens"],
        })
    return result


def get_recent_conversations(limit: int = 50) -> list[dict]:
    """Most recent conversations, newest first. Emails are masked for privacy."""
    conn = _get_conn()
    rows = conn.execute(
        """SELECT session_id, started_at, last_active, message_count,
                  first_question, user_email, input_tokens, output_tokens, using_own_key
           FROM conversations
           ORDER BY last_active DESC
           LIMIT ?""",
        (limit,),
    ).fetchall()

    result = []
    for row in rows:
        entry = dict(row)
        entry["using_own_key"] = bool(entry["using_own_key"])
        if entry["user_email"]:
            parts = entry["user_email"].split("@")
            if len(parts) == 2:
                entry["user_email"] = parts[0][0] + "***@" + parts[1]
        result.append(entry)
    return result


def get_day_usage(day_str: str) -> dict:
    """Total input/output tokens for a specific day (server-key usage only)."""
    conn = _get_conn()
    day_start = day_str + "T00:00:00Z"
    day_end = day_str + "T23:59:59Z"
    row = conn.execute(
        """SELECT
            COALESCE(SUM(input_tokens), 0) as input_tokens,
            COALESCE(SUM(output_tokens), 0) as output_tokens
           FROM conversations
           WHERE started_at >= ? AND started_at <= ? AND using_own_key = 0""",
        (day_start, day_end),
    ).fetchone()
    return {"input_tokens": row["input_tokens"], "output_tokens": row["output_tokens"]}


def get_month_cost(month_str: str, input_cost: float, output_cost: float) -> float:
    """Total cost for a month (server-key usage only). Costs are per-token."""
    conn = _get_conn()
    month_start = month_str + "-01T00:00:00Z"
    month_end = month_str + "-31T23:59:59Z"
    row = conn.execute(
        """SELECT
            COALESCE(SUM(input_tokens), 0) as input_tokens,
            COALESCE(SUM(output_tokens), 0) as output_tokens
           FROM conversations
           WHERE started_at >= ? AND started_at <= ? AND using_own_key = 0""",
        (month_start, month_end),
    ).fetchone()
    return row["input_tokens"] * input_cost + row["output_tokens"] * output_cost


# ── Persistent settings ───────────────────────────────────────────────────

def save_setting(key: str, value: str):
    """Save a setting to the database."""
    conn = _get_conn()
    now = _now_iso()
    conn.execute(
        """INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)
           ON CONFLICT(key) DO UPDATE SET value = ?, updated_at = ?""",
        (key, value, now, value, now),
    )
    conn.commit()


def load_settings() -> dict[str, str]:
    """Load all saved settings from the database."""
    conn = _get_conn()
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    return {row["key"]: row["value"] for row in rows}
