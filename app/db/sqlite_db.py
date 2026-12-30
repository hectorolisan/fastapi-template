from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import (
    URL,
    Boolean,
    Column,
    ColumnElement,
    Connection,
    Float,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    delete,
    event,
    func,
    insert,
    select,
    text,
    update,
)
from sqlalchemy.dialects import sqlite
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.db.base import Database, DuplicateError, ItemRepository, RevokedTokenRepository, UserRepository
from app.models.item import Item, User
from app.schemas.item import ItemResponse, ItemSearch, ItemUpdate

metadata = MetaData()

users = Table(
    "users",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("username", String(50), nullable=False, unique=True, index=True),
    Column("email", String(254), nullable=False, unique=True, index=True),
    Column("hashed_password", String(60), nullable=False),
    Column("is_active", Boolean, nullable=False),
)

items = Table(
    "items",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("name", String(50), nullable=False),
    Column("description", String(500)),
    Column("price", Float, nullable=False),
    Column("tax", Float),
    Column("owner_id", ForeignKey("users.id"), nullable=False, index=True),
)

revoked_tokens = Table(
    "revoked_tokens",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("expires_at", Integer, nullable=False, index=True),
)


def _create_schema(connection: Connection) -> None:
    metadata.create_all(connection)
    # create_all skips the new indexes of a table that already exists
    for table in metadata.sorted_tables:
        for index in table.indexes:
            index.create(connection, checkfirst=True)


def _configure_connection(connection: Any, _record: Any) -> None:
    # SQLite skips foreign keys unless asked, on every connection
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()
    # built-in lower() only handles ASCII: "MECÁNICO" would not match "Mecánico"
    connection.create_function("lower", 1, lambda value: value.lower() if value else value)


async def _insert(engine: AsyncEngine, table: Table, record: User | Item) -> None:
    try:
        async with engine.begin() as connection:
            await connection.execute(insert(table).values(**asdict(record)))
    except IntegrityError as e:
        raise DuplicateError(f"Registro duplicado en {table.name}") from e


class SQLiteUserRepository(UserRepository):
    """Usuarios en SQLite."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def _find(self, condition: ColumnElement[bool]) -> User | None:
        async with self._engine.connect() as connection:
            row = (await connection.execute(select(users).where(condition))).one_or_none()
        return User(**row._mapping) if row else None

    async def get_by_id(self, user_id: str) -> User | None:
        """Busca un usuario por ID."""
        return await self._find(users.c.id == user_id)

    async def get_by_username(self, username: str) -> User | None:
        """Busca un usuario por nombre de usuario."""
        return await self._find(users.c.username == username)

    async def add(self, user: User) -> None:
        """Guarda un usuario."""
        await _insert(self._engine, users, user)

    async def set_password(self, user_id: str, hashed_password: str) -> None:
        """Cambia el hash de la contraseña de un usuario."""
        async with self._engine.begin() as connection:
            await connection.execute(update(users).where(users.c.id == user_id).values(hashed_password=hashed_password))


class SQLiteRevokedTokenRepository(RevokedTokenRepository):
    """Tokens anulados en SQLite."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def add(self, token_id: str, expires_at: datetime) -> None:
        """Anula un token y olvida los caducados."""
        new_token = sqlite.insert(revoked_tokens).values(id=token_id, expires_at=int(expires_at.timestamp()))
        now = int(datetime.now(UTC).timestamp())
        async with self._engine.begin() as connection:
            await connection.execute(delete(revoked_tokens).where(revoked_tokens.c.expires_at < now))
            await connection.execute(new_token.on_conflict_do_nothing())

    async def contains(self, token_id: str) -> bool:
        """Indica si un token está anulado."""
        query = select(revoked_tokens.c.id).where(revoked_tokens.c.id == token_id)
        async with self._engine.connect() as connection:
            return (await connection.execute(query)).first() is not None


class SQLiteItemRepository(ItemRepository):
    """Artículos en SQLite."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def _list(self, skip: int, limit: int, *conditions: ColumnElement[bool]) -> list[ItemResponse]:
        query = select(items).where(*conditions).order_by(items.c.id).offset(skip).limit(limit)
        async with self._engine.connect() as connection:
            return [ItemResponse.model_validate(row) for row in await connection.execute(query)]

    async def get_all(self, skip: int = 0, limit: int = 10) -> list[ItemResponse]:
        """Lista los artículos ordenados por ID."""
        return await self._list(skip, limit)

    async def search(self, filters: ItemSearch) -> list[ItemResponse]:
        """Lista los artículos que cumplen todos los filtros."""
        conditions: list[ColumnElement[bool]] = []
        if filters.name is not None:
            conditions.append(func.lower(items.c.name).contains(filters.name.lower(), autoescape=True))
        if filters.min_price is not None:
            conditions.append(items.c.price >= filters.min_price)
        if filters.max_price is not None:
            conditions.append(items.c.price <= filters.max_price)
        if filters.owner_id is not None:
            conditions.append(items.c.owner_id == filters.owner_id)
        return await self._list(filters.skip, filters.limit, *conditions)

    async def get_by_id(self, item_id: str) -> ItemResponse | None:
        """Busca un artículo por ID."""
        found = await self._list(0, 1, items.c.id == item_id)
        return found[0] if found else None

    async def add(self, item: Item) -> None:
        """Guarda un artículo que ya tiene ID."""
        await _insert(self._engine, items, item)

    async def update(self, item_id: str, item: ItemUpdate) -> ItemResponse | None:
        """Reemplaza los campos editables."""
        query = update(items).where(items.c.id == item_id).values(**item.model_dump()).returning(*items.c)
        async with self._engine.begin() as connection:
            row = (await connection.execute(query)).one_or_none()
        return ItemResponse.model_validate(row) if row else None

    async def delete(self, item_id: str) -> bool:
        """Elimina un artículo."""
        async with self._engine.begin() as connection:
            result = await connection.execute(delete(items).where(items.c.id == item_id))
        return result.rowcount > 0


class SQLiteDatabase(Database):
    """Base de datos SQLite."""

    def __init__(self, path: str) -> None:
        self._path = Path(path)
        self._engine = create_async_engine(URL.create("sqlite+aiosqlite", database=path))
        event.listen(self._engine.sync_engine, "connect", _configure_connection)
        self.users = SQLiteUserRepository(self._engine)
        self.items = SQLiteItemRepository(self._engine)
        self.revoked_tokens = SQLiteRevokedTokenRepository(self._engine)

    async def connect(self) -> None:
        """Crea el archivo, las tablas y los índices que falten."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        async with self._engine.begin() as connection:
            await connection.run_sync(_create_schema)

    async def ping(self) -> bool:
        """Indica si la base de datos responde."""
        try:
            async with self._engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
        except SQLAlchemyError:
            return False
        return True

    async def close(self) -> None:
        """Cierra las conexiones."""
        await self._engine.dispose()
