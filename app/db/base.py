from abc import ABC, abstractmethod
from dataclasses import asdict
from datetime import datetime
from uuid import uuid4

from app.models.item import Item, User
from app.schemas.item import ItemCreate, ItemResponse, ItemSearch, ItemUpdate


class DuplicateError(Exception):
    """A record with the same unique value already exists."""


class UserRepository(ABC):
    """Access to the users."""

    @abstractmethod
    async def get_by_id(self, user_id: str) -> User | None:
        """Find a user by ID."""

    @abstractmethod
    async def get_by_username(self, username: str) -> User | None:
        """Find a user by username."""

    @abstractmethod
    async def add(self, user: User) -> None:
        """Store a user.

        Raises:
            DuplicateError: If the ID, the username or the email already exists.
        """

    @abstractmethod
    async def set_password(self, user_id: str, hashed_password: str) -> None:
        """Change the password hash of a user."""


class RevokedTokenRepository(ABC):
    """Tokens revoked before they expire."""

    @abstractmethod
    async def add(self, token_id: str, expires_at: datetime) -> None:
        """Revoke a token. It can be forgotten once it expires."""

    @abstractmethod
    async def contains(self, token_id: str) -> bool:
        """Tell if a token is revoked."""


class ItemRepository(ABC):
    """Access to the items."""

    @abstractmethod
    async def get_all(self, skip: int = 0, limit: int = 10) -> list[ItemResponse]:
        """List the items sorted by ID."""

    @abstractmethod
    async def search(self, filters: ItemSearch) -> list[ItemResponse]:
        """List the items that match every filter, sorted by ID."""

    @abstractmethod
    async def get_by_id(self, item_id: str) -> ItemResponse | None:
        """Find an item by ID."""

    @abstractmethod
    async def add(self, item: Item) -> None:
        """Store an item that already has an ID.

        Raises:
            DuplicateError: If the ID already exists.
        """

    async def create(self, item: ItemCreate, owner_id: str) -> ItemResponse:
        """Create an item with a new UUID."""
        new_item = Item(id=str(uuid4()), owner_id=owner_id, **item.model_dump())
        await self.add(new_item)
        return ItemResponse(**asdict(new_item))

    @abstractmethod
    async def update(self, item_id: str, item: ItemUpdate) -> ItemResponse | None:
        """Replace the editable fields. Return `None` if the item does not exist."""

    @abstractmethod
    async def delete(self, item_id: str) -> bool:
        """Delete an item. Return `False` if it does not exist."""


class Database(ABC):
    """Connection to a database and its repositories."""

    users: UserRepository
    items: ItemRepository
    revoked_tokens: RevokedTokenRepository

    @abstractmethod
    async def connect(self) -> None:
        """Create the missing tables or indexes."""

    @abstractmethod
    async def ping(self) -> bool:
        """Tell if the database responds."""

    @abstractmethod
    async def close(self) -> None:
        """Close the connections."""
