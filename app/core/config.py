from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

DatabaseEngine = Literal["sqlite", "mongodb"]


class Settings(BaseSettings):
    """Application settings, read from the environment or the `.env` file.

    Attributes:
        db_engine: Active database engine.
        docs_enabled: Whether to serve `/docs`, `/redoc` and the OpenAPI schema.
        sqlite_path: Path of the SQLite file.
        mongodb_url: MongoDB connection URL, which may include credentials.
        mongodb_database: Name of the MongoDB database.
        secret_key: Key that signs the JWTs, 32 characters or more.
        access_token_expire_minutes: Lifetime of each JWT in minutes.
        seed_admin_password: Password of the example user `admin`.
        seed_demo_password: Password of the example user `demo`.
    """

    # hide_input_in_errors: a rejected secret must not reach the logs
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore", hide_input_in_errors=True)

    db_engine: DatabaseEngine = "sqlite"
    docs_enabled: bool = True
    sqlite_path: str = "data/app.db"
    mongodb_url: SecretStr = SecretStr("mongodb://localhost:27017")
    mongodb_database: str = "fastapi_template"
    secret_key: SecretStr = Field(min_length=32)
    access_token_expire_minutes: int = Field(default=30, gt=0, le=1440)
    seed_admin_password: SecretStr | None = None
    seed_demo_password: SecretStr | None = None


@lru_cache
def get_settings() -> Settings:
    """Return the settings, loaded only once."""
    return Settings()
