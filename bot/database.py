"""SQLite persistence layer for payments, settings, and admin conversation states."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from bot.utils import DEFAULT_ANNOUNCEMENT_TEMPLATE


DEFAULT_SETTINGS = {
    "payment_group_id": "",
    "join_url": "http://t.me/tasksfun_bot/start",
    "txn_explorer_url": "https://bscscan.com/tx/",
    "announcement_template": DEFAULT_ANNOUNCEMENT_TEMPLATE,
    "currency_format": "${amount}",
    "banner_theme": "coral_red",
    "banner_subtitle": "Official Payment Confirmation",
    "banner_footer": "Verified & Processed by Task Fun",
    "logo_path": "assets/logo.png",
}


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


class Database:
    """Thread-safe SQLite database manager."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL;")
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS payments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    amount REAL NOT NULL,
                    amount_display TEXT NOT NULL,
                    full_transaction_id TEXT NOT NULL,
                    masked_transaction_id TEXT NOT NULL,
                    txn_url TEXT NOT NULL DEFAULT '',
                    description TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    admin_id INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    telegram_message_id INTEGER,
                    group_id TEXT,
                    banner_path TEXT,
                    error_message TEXT
                );
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS admin_states (
                    admin_id INTEGER PRIMARY KEY,
                    step TEXT NOT NULL,
                    data_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            # Safe migration for existing databases missing txn_url
            cols = {row["name"] for row in cur.execute("PRAGMA table_info(payments)").fetchall()}
            if "txn_url" not in cols:
                cur.execute("ALTER TABLE payments ADD COLUMN txn_url TEXT NOT NULL DEFAULT ''")
            self._conn.commit()

    def seed_default_settings(self, overrides: dict[str, str] | None = None) -> None:
        """Insert default settings only if they do not already exist."""
        merged = dict(DEFAULT_SETTINGS)
        if overrides:
            for k, v in overrides.items():
                if v:
                    merged[k] = v
        now = utc_now_iso()
        with self._lock:
            cur = self._conn.cursor()
            for key, value in merged.items():
                cur.execute(
                    "INSERT OR IGNORE INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
                    (key, str(value), now),
                )
            self._conn.commit()

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------
    def get_setting(self, key: str, default: str = "") -> str:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM settings WHERE key = ?", (key,)
            ).fetchone()
            if row is not None:
                return str(row["value"])
        return DEFAULT_SETTINGS.get(key, default)

    def set_setting(self, key: str, value: str) -> None:
        now = utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, str(value), now),
            )
            self._conn.commit()

    def get_all_settings(self) -> dict[str, str]:
        result = dict(DEFAULT_SETTINGS)
        with self._lock:
            rows = self._conn.execute("SELECT key, value FROM settings").fetchall()
            for row in rows:
                result[str(row["key"])] = str(row["value"])
        return result

    # ------------------------------------------------------------------
    # Admin Conversation State
    # ------------------------------------------------------------------
    def get_admin_state(self, admin_id: int) -> tuple[str, dict[str, Any]] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT step, data_json FROM admin_states WHERE admin_id = ?",
                (admin_id,),
            ).fetchone()
            if row is None:
                return None
            return str(row["step"]), json.loads(row["data_json"])

    def set_admin_state(
        self, admin_id: int, step: str, data: dict[str, Any] | None = None
    ) -> None:
        now = utc_now_iso()
        payload = json.dumps(data or {}, ensure_ascii=False)
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO admin_states (admin_id, step, data_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(admin_id) DO UPDATE SET
                    step = excluded.step,
                    data_json = excluded.data_json,
                    updated_at = excluded.updated_at
                """,
                (admin_id, step, payload, now),
            )
            self._conn.commit()

    def clear_admin_state(self, admin_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM admin_states WHERE admin_id = ?", (admin_id,)
            )
            self._conn.commit()
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Payments
    # ------------------------------------------------------------------
    def create_payment(
        self,
        *,
        username: str,
        amount: float,
        amount_display: str,
        full_transaction_id: str,
        masked_transaction_id: str,
        description: str,
        admin_id: int,
        banner_path: str,
        txn_url: str = "",
        status: str = "pending",
    ) -> int:
        now = utc_now_iso()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO payments (
                    username, amount, amount_display, full_transaction_id,
                    masked_transaction_id, txn_url, description, created_at,
                    admin_id, status, banner_path
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    username,
                    amount,
                    amount_display,
                    full_transaction_id,
                    masked_transaction_id,
                    txn_url,
                    description,
                    now,
                    admin_id,
                    status,
                    banner_path,
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def get_payment(self, payment_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM payments WHERE id = ?", (payment_id,)
            ).fetchone()
            return dict(row) if row is not None else None

    def claim_payment_for_publishing(self, payment_id: int) -> bool:
        """Atomically transition payment from 'pending'/'failed' to 'publishing'.

        Prevents duplicate publishing on double-clicks or concurrent callbacks.
        """
        with self._lock:
            cur = self._conn.execute(
                """
                UPDATE payments
                SET status = 'publishing', error_message = NULL
                WHERE id = ? AND status IN ('pending', 'failed')
                """,
                (payment_id,),
            )
            self._conn.commit()
            return cur.rowcount == 1

    def mark_payment_published(
        self, payment_id: int, telegram_message_id: int, group_id: str
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                UPDATE payments
                SET status = 'published',
                    telegram_message_id = ?,
                    group_id = ?,
                    error_message = NULL
                WHERE id = ?
                """,
                (telegram_message_id, group_id, payment_id),
            )
            self._conn.commit()

    def mark_payment_failed(self, payment_id: int, error_message: str) -> None:
        with self._lock:
            self._conn.execute(
                """
                UPDATE payments
                SET status = 'failed', error_message = ?
                WHERE id = ?
                """,
                (error_message[:500], payment_id),
            )
            self._conn.commit()

    def mark_payment_cancelled(self, payment_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute(
                """
                UPDATE payments
                SET status = 'cancelled'
                WHERE id = ? AND status IN ('pending', 'failed')
                """,
                (payment_id,),
            )
            self._conn.commit()
            return cur.rowcount == 1

    def list_recent_payments(self, limit: int = 10, offset: int = 0) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM payments
                ORDER BY id DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_statistics(self) -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT
                    COUNT(*) AS total_count,
                    SUM(CASE WHEN status = 'published' THEN 1 ELSE 0 END) AS published_count,
                    SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) AS failed_count,
                    SUM(CASE WHEN status = 'cancelled' THEN 1 ELSE 0 END) AS cancelled_count,
                    SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending_count,
                    COALESCE(SUM(CASE WHEN status = 'published' THEN amount ELSE 0 END), 0.0) AS total_published_amount
                FROM payments
                """
            ).fetchone()
            return {
                "total_count": int(row["total_count"] or 0),
                "published_count": int(row["published_count"] or 0),
                "failed_count": int(row["failed_count"] or 0),
                "cancelled_count": int(row["cancelled_count"] or 0),
                "pending_count": int(row["pending_count"] or 0),
                "total_published_amount": float(row["total_published_amount"] or 0.0),
            }

    def close(self) -> None:
        with self._lock:
            self._conn.close()
