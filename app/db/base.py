from abc import ABC, abstractmethod
from dataclasses import asdict
from uuid import uuid4

from app.models.item import Item, User
from app.schemas.item import ItemCreate, ItemResponse, ItemSearch, ItemUpdate


class DuplicateError(Exception):
    """Ya existe un registro con el mismo valor único."""


class UserRepository(ABC):
    """Acceso a los usuarios."""

    @abstractmethod
    async def get_by_id(self, user_id: str) -> User | None:
        """Busca un usuario por ID."""

    @abstractmethod
    async def get_by_username(self, username: str) -> User | None:
        """Busca un usuario por nombre de usuario."""

    @abstractmethod
    async def add(self, user: User) -> None:
        """Guarda un usuario.

        Raises:
            DuplicateError: Si el ID o el nombre de usuario ya existen.
        """


class ItemRepository(ABC):
    """Acceso a los artículos."""

    @abstractmethod
    async def get_all(self, skip: int = 0, limit: int = 10) -> list[ItemResponse]:
        """Lista los artículos ordenados por ID."""

    @abstractmethod
    async def search(self, filters: ItemSearch) -> list[ItemResponse]:
        """Lista los artículos que cumplen todos los filtros, ordenados por ID."""

    @abstractmethod
    async def get_by_id(self, item_id: str) -> ItemResponse | None:
        """Busca un artículo por ID."""

    @abstractmethod
    async def add(self, item: Item) -> None:
        """Guarda un artículo que ya tiene ID.

        Raises:
            DuplicateError: Si el ID ya existe.
        """

    async def create(self, item: ItemCreate, owner_id: str) -> ItemResponse:
        """Crea un artículo con un UUID nuevo."""
        new_item = Item(id=str(uuid4()), owner_id=owner_id, **item.model_dump())
        await self.add(new_item)
        return ItemResponse(**asdict(new_item))

    @abstractmethod
    async def update(self, item_id: str, item: ItemUpdate) -> ItemResponse | None:
        """Reemplaza los campos editables. Devuelve `None` si el artículo no existe."""

    @abstractmethod
    async def delete(self, item_id: str) -> bool:
        """Elimina un artículo. Devuelve `False` si no existe."""


class Database(ABC):
    """Conexión a una base de datos y sus repositorios."""

    users: UserRepository
    items: ItemRepository

    @abstractmethod
    async def connect(self) -> None:
        """Crea las tablas o índices que falten."""

    @abstractmethod
    async def ping(self) -> bool:
        """Indica si la base de datos responde."""

    @abstractmethod
    async def close(self) -> None:
        """Cierra las conexiones."""
