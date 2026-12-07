from dataclasses import dataclass


@dataclass
class UserRecord:
    username: str
    email: str
    password_hash: str
    provider: str = "local"
    provider_id: str | None = None
    avatar_url: str | None = None


class InMemoryUserStore:
    """Thread-safe-enough hackathon stub for user storage and token revocation.

    TODO (Member 3): Optionally swap to SQLite if persistence across restarts is needed.
    """

    def __init__(self) -> None:
        self._users: dict[str, UserRecord] = {}
        self._revoked_jtis: set[str] = set()

    def get_user(self, username: str) -> UserRecord | None:
        return self._users.get(username)

    def get_user_by_email(self, email: str) -> UserRecord | None:
        target = email.strip().lower()
        for record in self._users.values():
            if record.email.strip().lower() == target:
                return record
        return None

    def create_user(
        self,
        username: str,
        email: str,
        password_hash: str,
        provider: str = "local",
        provider_id: str | None = None,
        avatar_url: str | None = None,
    ) -> UserRecord:
        if username in self._users:
            raise ValueError(f"User '{username}' already exists")
        record = UserRecord(
            username=username,
            email=email,
            password_hash=password_hash,
            provider=provider,
            provider_id=provider_id,
            avatar_url=avatar_url,
        )
        self._users[username] = record
        return record

    def upsert_oauth_user(
        self,
        provider: str,
        provider_id: str,
        email: str,
        preferred_username: str,
        avatar_url: str | None = None,
    ) -> UserRecord:
        """Find an existing user by email or create a new OAuth user."""
        existing = self.get_user_by_email(email)
        if existing is not None:
            if avatar_url and not existing.avatar_url:
                existing.avatar_url = avatar_url
            return existing

        base_username = "".join(ch for ch in preferred_username if ch.isalnum() or ch in "_-")[:40]
        if len(base_username) < 3:
            base_username = f"{provider}_user"

        username = base_username
        suffix = 1
        while username in self._users:
            username = f"{base_username}_{suffix}"
            suffix += 1

        return self.create_user(
            username=username,
            email=email,
            password_hash="",
            provider=provider,
            provider_id=provider_id,
            avatar_url=avatar_url,
        )

    def revoke_token(self, jti: str) -> None:
        self._revoked_jtis.add(jti)

    def is_revoked(self, jti: str) -> bool:
        return jti in self._revoked_jtis


user_store = InMemoryUserStore()