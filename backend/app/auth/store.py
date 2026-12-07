import sqlite3
from dataclasses import dataclass
from pathlib import Path

from app.core.config import get_settings


@dataclass
class UserRecord:
    username: str
    email: str
    password_hash: str


class InMemoryUserStore:
    """Legacy in-memory store, kept for compatibility with existing callers."""

    def __init__(self) -> None:
        self._users: dict[str, UserRecord] = {}
        self._revoked_jtis: set[str] = set()

    def get_user(self, username: str) -> UserRecord | None:
        return self._users.get(username)

    def create_user(self, username: str, email: str, password_hash: str) -> UserRecord:
        if username in self._users:
            raise ValueError(f"User '{username}' already exists")
        record = UserRecord(username, email, password_hash)
        self._users[username] = record
        return record

    def revoke_token(self, jti: str) -> None:
        self._revoked_jtis.add(jti)

    def is_revoked(self, jti: str) -> bool:
        return jti in self._revoked_jtis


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
