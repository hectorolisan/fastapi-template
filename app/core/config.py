from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

DatabaseEngine = Literal["sqlite", "mongodb"]


class Settings(BaseSettings):
    """Configuración de la aplicación, leída del entorno o del archivo `.env`.

    Attributes:
        db_engine: Motor de base de datos activo.
        docs_enabled: Si se publican `/docs`, `/redoc` y el esquema de OpenAPI.
        sqlite_path: Ruta del archivo SQLite.
        mongodb_url: URL de conexión a MongoDB (puede incluir credenciales).
        mongodb_database: Nombre de la base de datos en MongoDB.
        secret_key: Clave para firmar los JWT, de 32 caracteres como mínimo.
        access_token_expire_minutes: Minutos de validez de cada JWT.
        seed_admin_password: Contraseña del usuario de ejemplo `admin`.
        seed_demo_password: Contraseña del usuario de ejemplo `demo`.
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
    """Devuelve la configuración, cargada una sola vez."""
    return Settings()
