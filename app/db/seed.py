"""Rellena las bases de datos con los mismos datos de ejemplo.

Uso: python -m app.db.seed [sqlite] [mongodb]
"""

import asyncio
import sys
from collections.abc import Sequence
from typing import get_args

from pydantic import SecretStr

from app.core.config import DatabaseEngine, Settings, get_settings
from app.core.security import check_new_password, hash_password
from app.db import create_database
from app.models.item import Item, User
from decorators import handle_errors, print_styled

ENGINES: tuple[DatabaseEngine, ...] = get_args(DatabaseEngine)

ITEMS = (
    Item("item-001", "Laptop Pro", "Portátil de alto rendimiento", 1200.50, 21.0, "user-admin"),
    Item("item-002", "Teclado Mecánico", "Switches Cherry MX Red", 85.00, 21.0, "user-admin"),
    Item("item-003", "Monitor 4K", "Panel IPS 27 pulgadas", 350.99, 21.0, "user-demo"),
)


def build_user(username: str, password: SecretStr | None) -> User:
    """Crea un usuario de ejemplo con la contraseña del entorno.

    Raises:
        ValueError: Si la contraseña falta o no cumple la política.
    """
    variable = f"SEED_{username.upper()}_PASSWORD"
    if password is None:
        raise ValueError(f"Define {variable} en .env")
    try:
        check_new_password(password.get_secret_value())
    except ValueError as e:
        raise ValueError(f"{variable}: {e}") from e
    return User(
        id=f"user-{username}",
        username=username,
        email=f"{username}@example.com",
        hashed_password=hash_password(password.get_secret_value()),
    )


async def seed(settings: Settings) -> None:
    """Inserta en la base de datos activa los usuarios y artículos que falten."""
    users = (
        build_user("admin", settings.seed_admin_password),
        build_user("demo", settings.seed_demo_password),
    )
    database = create_database(settings)
    try:
        await database.connect()
        for user in users:
            if await database.users.get_by_id(user.id) is None:
                await database.users.add(user)
        for item in ITEMS:
            if await database.items.get_by_id(item.id) is None:
                await database.items.add(item)
    finally:
        await database.close()


@handle_errors("Error al insertar los datos de ejemplo")
def main(arguments: Sequence[str]) -> None:
    """Rellena los motores indicados, o todos si no se indica ninguno.

    Raises:
        ValueError: Si algún motor no existe.
    """
    if unknown := set(arguments) - set(ENGINES):
        raise ValueError(f"Motor desconocido: {', '.join(sorted(unknown))}. Usa: {', '.join(ENGINES)}")
    for engine in ENGINES:
        if not arguments or engine in arguments:
            print_styled(f"Insertando datos en {engine}...", color="cyan")
            asyncio.run(seed(get_settings().model_copy(update={"db_engine": engine})))
            print_styled(f"✓ {engine}: 2 usuarios y {len(ITEMS)} artículos disponibles", color="green")


if __name__ == "__main__":
    main(sys.argv[1:])
