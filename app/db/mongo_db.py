import re
from dataclasses import asdict
from datetime import datetime
from typing import Any

from pymongo import AsyncMongoClient, ReturnDocument
from pymongo.asynchronous.collection import AsyncCollection
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.db.base import Database, DuplicateError, ItemRepository, RevokedTokenRepository, UserRepository
from app.models.item import Item, User
from app.schemas.item import ItemResponse, ItemSearch, ItemUpdate

Document = dict[str, Any]
Collection = AsyncCollection[Document]

SERVER_TIMEOUT_MS = 3000


def _with_id(document: Document) -> Document:
    return {"id": document.pop("_id"), **document}


async def _insert(collection: Collection, record: User | Item) -> None:
    document = asdict(record)
    try:
        await collection.insert_one({"_id": document.pop("id"), **document})
    except DuplicateKeyError as e:
        raise DuplicateError(f"Registro duplicado en {collection.name}") from e


class MongoUserRepository(UserRepository):
    """Usuarios en MongoDB."""

    def __init__(self, collection: Collection) -> None:
        self._collection = collection

    async def _find(self, filters: Document) -> User | None:
        document = await self._collection.find_one(filters)
        return User(**_with_id(document)) if document else None

    async def get_by_id(self, user_id: str) -> User | None:
        """Busca un usuario por ID."""
        return await self._find({"_id": user_id})

    async def get_by_username(self, username: str) -> User | None:
        """Busca un usuario por nombre de usuario."""
        return await self._find({"username": username})

    async def add(self, user: User) -> None:
        """Guarda un usuario."""
        await _insert(self._collection, user)

    async def set_password(self, user_id: str, hashed_password: str) -> None:
        """Cambia el hash de la contraseña de un usuario."""
        await self._collection.update_one({"_id": user_id}, {"$set": {"hashed_password": hashed_password}})


class MongoRevokedTokenRepository(RevokedTokenRepository):
    """Tokens anulados en MongoDB. Un índice TTL borra los caducados."""

    def __init__(self, collection: Collection) -> None:
        self._collection = collection

    async def add(self, token_id: str, expires_at: datetime) -> None:
        """Anula un token."""
        await self._collection.update_one({"_id": token_id}, {"$set": {"expires_at": expires_at}}, upsert=True)

    async def contains(self, token_id: str) -> bool:
        """Indica si un token está anulado."""
        return await self._collection.find_one({"_id": token_id}) is not None


class MongoItemRepository(ItemRepository):
    """Artículos en MongoDB."""

    def __init__(self, collection: Collection) -> None:
        self._collection = collection

    async def _list(self, skip: int, limit: int, filters: Document) -> list[ItemResponse]:
        cursor = self._collection.find(filters).sort("_id").skip(skip).limit(limit)
        return [ItemResponse(**_with_id(document)) async for document in cursor]

    async def get_all(self, skip: int = 0, limit: int = 10) -> list[ItemResponse]:
        """Lista los artículos ordenados por ID."""
        return await self._list(skip, limit, {})

    async def search(self, filters: ItemSearch) -> list[ItemResponse]:
        """Lista los artículos que cumplen todos los filtros."""
        conditions: Document = {}
        if filters.name is not None:
            conditions["name"] = {"$regex": re.escape(filters.name), "$options": "i"}
        price: Document = {}
        if filters.min_price is not None:
            price["$gte"] = filters.min_price
        if filters.max_price is not None:
            price["$lte"] = filters.max_price
        if price:
            conditions["price"] = price
        if filters.owner_id is not None:
            conditions["owner_id"] = filters.owner_id
        return await self._list(filters.skip, filters.limit, conditions)

    async def get_by_id(self, item_id: str) -> ItemResponse | None:
        """Busca un artículo por ID."""
        document = await self._collection.find_one({"_id": item_id})
        return ItemResponse(**_with_id(document)) if document else None

    async def add(self, item: Item) -> None:
        """Guarda un artículo que ya tiene ID."""
        await _insert(self._collection, item)

    async def update(self, item_id: str, item: ItemUpdate) -> ItemResponse | None:
        """Reemplaza los campos editables."""
        document = await self._collection.find_one_and_update(
            {"_id": item_id}, {"$set": item.model_dump()}, return_document=ReturnDocument.AFTER
        )
        return ItemResponse(**_with_id(document)) if document else None

    async def delete(self, item_id: str) -> bool:
        """Elimina un artículo."""
        return (await self._collection.delete_one({"_id": item_id})).deleted_count > 0


class MongoDatabase(Database):
    """Base de datos MongoDB."""

    def __init__(self, url: str, name: str) -> None:
        self._client: AsyncMongoClient[Document] = AsyncMongoClient(url, serverSelectionTimeoutMS=SERVER_TIMEOUT_MS)
        self._database = self._client[name]
        self.users = MongoUserRepository(self._database["users"])
        self.items = MongoItemRepository(self._database["items"])
        self.revoked_tokens = MongoRevokedTokenRepository(self._database["revoked_tokens"])

    async def connect(self) -> None:
        """Crea los índices que falten."""
        await self._database["users"].create_index("username", unique=True)
        await self._database["users"].create_index("email", unique=True)
        await self._database["items"].create_index("owner_id")
        await self._database["revoked_tokens"].create_index("expires_at", expireAfterSeconds=0)

    async def ping(self) -> bool:
        """Indica si la base de datos responde."""
        try:
            await self._client.admin.command("ping")
        except PyMongoError:
            return False
        return True

    async def close(self) -> None:
        """Cierra las conexiones."""
        await self._client.close()
