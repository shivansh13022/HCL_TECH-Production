from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import sqlite3
import threading

from app.core.config import get_settings


@dataclass(frozen=True)
class UserRecord:
    username: str
    email: str
    password_hash: str
    oauth_provider: str | None = None
    oauth_subject: str | None = None
    avatar_url: str | None = None


class SQLiteUserStore:
    """Persistent user + token-revocation store backed by SQLite.

    DATABASE_PATH should point inside the persistent volume mount (/app/data)
    so accounts and logout revocations survive restarts and deploys.
    """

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
                    oauth_provider TEXT,
                    oauth_subject TEXT,
                    avatar_url TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )
            self._conn.execute(
                """CREATE TABLE IF NOT EXISTS revoked_tokens (
                    jti TEXT PRIMARY KEY,
                    revoked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )
            existing_cols = {
                row[1] for row in self._conn.execute("PRAGMA table_info(users)").fetchall()
            }
            for col_name, col_def in (
                ("oauth_provider", "TEXT"),
                ("oauth_subject", "TEXT"),
                ("avatar_url", "TEXT"),
            ):
                if col_name not in existing_cols:
                    self._conn.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_def}")

    def get_user(self, username: str) -> UserRecord | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT username, email, password_hash, oauth_provider, oauth_subject, avatar_url "
                "FROM users WHERE username = ?",
                (username,),
            ).fetchone()
        return UserRecord(*row) if row else None

    def get_user_by_email(self, email: str) -> UserRecord | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT username, email, password_hash, oauth_provider, oauth_subject, avatar_url "
                "FROM users WHERE email = ?",
                (email,),
            ).fetchone()
        return UserRecord(*row) if row else None

    def create_user(
        self,
        username: str,
        email: str,
        password_hash: str,
        oauth_provider: str | None = None,
        oauth_subject: str | None = None,
        avatar_url: str | None = None,
    ) -> UserRecord:
        record = UserRecord(
            username=username,
            email=email,
            password_hash=password_hash,
            oauth_provider=oauth_provider,
            oauth_subject=oauth_subject,
            avatar_url=avatar_url,
        )
        try:
            with self._lock, self._conn:
                self._conn.execute(
                    "INSERT INTO users "
                    "(username, email, password_hash, oauth_provider, oauth_subject, avatar_url) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (username, email, password_hash, oauth_provider, oauth_subject, avatar_url),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"User '{username}' already exists") from exc
        return record

    def upsert_oauth_user(
        self,
        provider: str,
        provider_id: str,
        email: str,
        preferred_username: str,
        avatar_url: str = "",
    ) -> UserRecord:
        with self._lock:
            row = self._conn.execute(
                "SELECT username, email, password_hash, oauth_provider, oauth_subject, avatar_url "
                "FROM users WHERE oauth_provider = ? AND oauth_subject = ?",
                (provider, provider_id),
            ).fetchone()
            if row:
                return UserRecord(*row)

            if email:
                existing_by_email = self.get_user_by_email(email)
                if existing_by_email:
                    return existing_by_email

        cleaned = re.sub(r"[^A-Za-z0-9_.-]", "_", preferred_username).strip("._-")[:48] or "user"
        candidate = f"{provider}_{cleaned}"[:64]
        suffix = 1
        while self.get_user(candidate) is not None:
            candidate = f"{provider}_{cleaned[:40]}_{suffix}"[:64]
            suffix += 1

        return self.create_user(
            username=candidate,
            email=email or f"{candidate}@oauth.local",
            password_hash="",
            oauth_provider=provider,
            oauth_subject=provider_id,
            avatar_url=avatar_url or None,
        )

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


# Backwards-compatible alias for any code/tests importing the old stub class.
InMemoryUserStore = SQLiteUserStore

user_store = SQLiteUserStore()
