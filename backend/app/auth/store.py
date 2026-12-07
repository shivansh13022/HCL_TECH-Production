<<<<<<< HEAD
from __future__ import annotations

import sqlite3
import threading
=======
import sqlite3
>>>>>>> origin/shubham
from dataclasses import dataclass
from pathlib import Path

from app.core.config import get_settings


@dataclass(frozen=True)
class UserRecord:
    username: str
    email: str
    password_hash: str


<<<<<<< HEAD
class SQLiteUserStore:
    """Persistent user + token-revocation store backed by SQLite.

    DATABASE_PATH must point inside the Railway volume mount (/app/data)
    so accounts and logout revocations survive restarts and deploys.
    """
=======
class InMemoryUserStore:
    """Legacy in-memory store, kept for compatibility with existing callers."""
>>>>>>> origin/shubham

    def __init__(self, db_path: str | None = None) -> None:
        path = Path(db_path or get_settings().database_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        with self._lock, self._conn:
            self._conn.execute(
                """CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY,
                    email TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )
            self._conn.execute(
                """CREATE TABLE IF NOT EXISTS revoked_tokens (
                    jti TEXT PRIMARY KEY,
                    revoked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )

    def get_user(self, username: str) -> UserRecord | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT username, email, password_hash FROM users WHERE username = ?",
                (username,),
            ).fetchone()
        return UserRecord(*row) if row else None

    def create_user(self, username: str, email: str, password_hash: str) -> UserRecord:
<<<<<<< HEAD
        record = UserRecord(username, email, password_hash)
        try:
            with self._lock, self._conn:
                self._conn.execute(
                    "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
                    (username, email, password_hash),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"User '{username}' already exists") from exc
=======
        if username in self._users:
            raise ValueError(f"User '{username}' already exists")
        record = UserRecord(username, email, password_hash)
        self._users[username] = record
>>>>>>> origin/shubham
        return record

    def revoke_token(self, jti: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO revoked_tokens (jti) VALUES (?)", (jti,)
            )

    def is_revoked(self, jti: str) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM revoked_tokens WHERE jti = ?", (jti,)
            ).fetchone()
        return row is not None


<<<<<<< HEAD
# Backwards-compatible name for any code/tests importing the old stub class.
InMemoryUserStore = SQLiteUserStore

user_store = SQLiteUserStore()
=======
class SQLiteUserStore:
    """Small SQLite-backed user store; token revocation stays in memory."""

    def __init__(self, db_path: str) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._revoked_jtis: set[str] = set()
        with sqlite3.connect(self._db_path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY,
                    email TEXT NOT NULL,
                    password_hash TEXT NOT NULL
                )
                """
            )

    def get_user(self, username: str) -> UserRecord | None:
        with sqlite3.connect(self._db_path) as connection:
            row = connection.execute(
                "SELECT username, email, password_hash FROM users WHERE username = ?",
                (username,),
            ).fetchone()
        return UserRecord(*row) if row else None

    def create_user(self, username: str, email: str, password_hash: str) -> UserRecord:
        try:
            with sqlite3.connect(self._db_path) as connection:
                connection.execute(
                    "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
                    (username, email, password_hash),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"User '{username}' already exists") from exc
        return UserRecord(username, email, password_hash)

    def revoke_token(self, jti: str) -> None:
        self._revoked_jtis.add(jti)

    def is_revoked(self, jti: str) -> bool:
        return jti in self._revoked_jtis


user_store = SQLiteUserStore(get_settings().user_db_path)
>>>>>>> origin/shubham
