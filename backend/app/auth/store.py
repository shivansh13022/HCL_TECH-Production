from dataclasses import dataclass


@dataclass
class UserRecord:
    username: str
    email: str
    password_hash: str


class InMemoryUserStore:
    """Thread-safe-enough hackathon stub for user storage and token revocation.

    TODO (Member 3): Optionally swap to SQLite if persistence across restarts is needed.
    """

    def __init__(self) -> None:
        self._users: dict[str, UserRecord] = {}
        self._revoked_jtis: set[str] = set()

    def get_user(self, username: str) -> UserRecord | None:
        return self._users.get(username)

    def create_user(self, username: str, email: str, password_hash: str) -> UserRecord:
        if username in self._users:
            raise ValueError(f"User '{username}' already exists")
        record = UserRecord(username=username, email=email, password_hash=password_hash)
        self._users[username] = record
        return record

    def revoke_token(self, jti: str) -> None:
        self._revoked_jtis.add(jti)

    def is_revoked(self, jti: str) -> bool:
        return jti in self._revoked_jtis


user_store = InMemoryUserStore()
