from typing import Annotated

from fastapi import Depends, Request

from app.core.config import Settings
from app.db.base import Database
from app.db.mongo_db import MongoDatabase
from app.db.sqlite_db import SQLiteDatabase


def create_database(settings: Settings) -> Database:
    """Crea la base de datos que indica `DB_ENGINE`."""
    if settings.db_engine == "mongodb":
        return MongoDatabase(settings.mongodb_url.get_secret_value(), settings.mongodb_database)
    return SQLiteDatabase(settings.sqlite_path)


def get_database(request: Request) -> Database:
    """Devuelve la base de datos abierta al iniciar la aplicación."""
    database: Database = request.app.state.database
    return database


DatabaseDep = Annotated[Database, Depends(get_database)]
