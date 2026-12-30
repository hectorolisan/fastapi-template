from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class User:
    """Usuario de la aplicación."""

    id: str
    username: str
    email: str
    hashed_password: str
    is_active: bool = True


@dataclass(frozen=True, slots=True)
class Item:
    """Artículo que pertenece a un usuario."""

    id: str
    name: str
    description: str | None
    price: float
    tax: float | None
    owner_id: str
