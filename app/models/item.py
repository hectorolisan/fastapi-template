from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class User:
    """User of the application."""

    id: str
    username: str
    email: str
    hashed_password: str
    is_active: bool = True


@dataclass(frozen=True, slots=True)
class Item:
    """Item that belongs to a user."""

    id: str
    name: str
    description: str | None
    price: float
    tax: float | None
    owner_id: str
