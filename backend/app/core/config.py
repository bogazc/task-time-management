import os
from pathlib import Path

from sqlalchemy.engine import URL


class Settings:
    @staticmethod
    def _read_secret(environment_variable: str) -> str:
        secret_path = Path(os.environ[environment_variable])
        secret = secret_path.read_text(encoding="utf-8").strip()
        if not secret:
            raise RuntimeError(f"The secret configured by {environment_variable} is empty")
        return secret

    @property
    def async_database_url(self) -> URL:
        return URL.create(
            drivername="postgresql+asyncpg",
            username=os.environ["DATABASE_USER"],
            password=self._read_secret("DATABASE_PASSWORD_FILE"),
            host=os.environ["DATABASE_HOST"],
            port=int(os.environ["DATABASE_PORT"]),
            database=os.environ["DATABASE_NAME"],
        )

    @property
    def jwt_signing_key(self) -> str:
        key = self._read_secret("JWT_SIGNING_KEY_FILE")
        if len(key.encode("utf-8")) < 32:
            raise RuntimeError("The JWT signing key must contain at least 32 bytes")
        return key

    @property
    def bootstrap_admin_email(self) -> str:
        return os.environ.get("BOOTSTRAP_ADMIN_EMAIL", "admin@tasktime.com").strip().lower()

    @property
    def bootstrap_admin_password(self) -> str:
        return self._read_secret("BOOTSTRAP_ADMIN_PASSWORD_FILE")

    jwt_issuer = "task-time-management"
    jwt_algorithm = "HS256"
    access_token_minutes = 15
    refresh_token_days = 7


settings = Settings()
