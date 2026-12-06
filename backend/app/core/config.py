import os
from pathlib import Path

from sqlalchemy.engine import URL


class Settings:
    @property
    def async_database_url(self) -> URL:
        password_path = Path(os.environ["DATABASE_PASSWORD_FILE"])
        password = password_path.read_text(encoding="utf-8").strip()
        if not password:
            raise RuntimeError("The database password secret is empty")

        return URL.create(
            drivername="postgresql+asyncpg",
            username=os.environ["DATABASE_USER"],
            password=password,
            host=os.environ["DATABASE_HOST"],
            port=int(os.environ["DATABASE_PORT"]),
            database=os.environ["DATABASE_NAME"],
        )


settings = Settings()
