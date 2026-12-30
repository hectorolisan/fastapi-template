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
    """Users in MongoDB."""

    def __init__(self, collection: Collection) -> None:
        self._collection = collection

    async def _find(self, filters: Document) -> User | None:
        document = await self._collection.find_one(filters)
        return User(**_with_id(document)) if document else None

    async def get_by_id(self, user_id: str) -> User | None:
        """Find a user by ID."""
        return await self._find({"_id": user_id})

    async def get_by_username(self, username: str) -> User | None:
        """Find a user by username."""
        return await self._find({"username": username})

    async def add(self, user: User) -> None:
        """Store a user."""
        await _insert(self._collection, user)

    async def set_password(self, user_id: str, hashed_password: str) -> None:
        """Change the password hash of a user."""
        await self._collection.update_one({"_id": user_id}, {"$set": {"hashed_password": hashed_password}})


class MongoRevokedTokenRepository(RevokedTokenRepository):
    """Revoked tokens in MongoDB. A TTL index deletes the expired ones."""

    def __init__(self, collection: Collection) -> None:
        self._collection = collection

    async def add(self, token_id: str, expires_at: datetime) -> None:
        """Revoke a token."""
        await self._collection.update_one({"_id": token_id}, {"$set": {"expires_at": expires_at}}, upsert=True)

    async def contains(self, token_id: str) -> bool:
        """Tell if a token is revoked."""
        return await self._collection.find_one({"_id": token_id}) is not None


class MongoItemRepository(ItemRepository):
    """Items in MongoDB."""

    def __init__(self, collection: Collection) -> None:
        self._collection = collection

    async def _list(self, skip: int, limit: int, filters: Document) -> list[ItemResponse]:
        cursor = self._collection.find(filters).sort("_id").skip(skip).limit(limit)
        return [ItemResponse(**_with_id(document)) async for document in cursor]

    async def get_all(self, skip: int = 0, limit: int = 10) -> list[ItemResponse]:
        """List the items sorted by ID."""
        return await self._list(skip, limit, {})

    async def search(self, filters: ItemSearch) -> list[ItemResponse]:
        """List the items that match every filter."""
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
        """Find an item by ID."""
        document = await self._collection.find_one({"_id": item_id})
        return ItemResponse(**_with_id(document)) if document else None

    async def add(self, item: Item) -> None:
        """Store an item that already has an ID."""
        await _insert(self._collection, item)

    async def update(self, item_id: str, item: ItemUpdate) -> ItemResponse | None:
        """Replace the editable fields."""
        document = await self._collection.find_one_and_update(
            {"_id": item_id}, {"$set": item.model_dump()}, return_document=ReturnDocument.AFTER
        )
        return ItemResponse(**_with_id(document)) if document else None

    async def delete(self, item_id: str) -> bool:
        """Delete an item."""
        return (await self._collection.delete_one({"_id": item_id})).deleted_count > 0


class MongoDatabase(Database):
    """MongoDB database."""

    def __init__(self, url: str, name: str) -> None:
        self._client: AsyncMongoClient[Document] = AsyncMongoClient(url, serverSelectionTimeoutMS=SERVER_TIMEOUT_MS)
        self._database = self._client[name]
        self.users = MongoUserRepository(self._database["users"])
        self.items = MongoItemRepository(self._database["items"])
        self.revoked_tokens = MongoRevokedTokenRepository(self._database["revoked_tokens"])

    async def connect(self) -> None:
        """Create the missing indexes."""
        await self._database["users"].create_index("username", unique=True)
        await self._database["users"].create_index("email", unique=True)
        await self._database["items"].create_index("owner_id")
        await self._database["revoked_tokens"].create_index("expires_at", expireAfterSeconds=0)

    async def ping(self) -> bool:
        """Tell if the database responds."""
        try:
            await self._client.admin.command("ping")
        except PyMongoError:
            return False
        return True

    async def close(self) -> None:
        """Close the connections."""
        await self._client.close()
