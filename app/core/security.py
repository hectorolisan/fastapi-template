from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from passlib.context import CryptContext

from app.core.config import Settings, get_settings
from app.db import DatabaseDep
from app.models.item import User

ALGORITHM = "HS256"
# bcrypt ignores everything past byte 72
MAX_PASSWORD_BYTES = 72

pwd_context = CryptContext(schemes=["bcrypt"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token")


def is_hashable(password: str) -> bool:
    """Indica si bcrypt puede procesar la contraseña completa, sin truncarla."""
    return len(password.encode()) <= MAX_PASSWORD_BYTES and "\0" not in password


def hash_password(password: str) -> str:
    """Genera el hash bcrypt de una contraseña."""
    return str(pwd_context.hash(password))


def verify_password(password: str, user: User | None) -> bool:
    """Comprueba la contraseña de un usuario.

    Args:
        password: Contraseña en texto plano.
        user: Usuario encontrado, o `None` si no existe.

    Returns:
        `True` solo si el usuario existe y la contraseña coincide.
    """
    if user is None or not is_hashable(password):
        # same cost as a real check: response time must not reveal which users exist
        pwd_context.dummy_verify()
        return False
    return bool(pwd_context.verify(password, user.hashed_password))


def create_access_token(subject: str, settings: Settings) -> str:
    """Genera un JWT firmado.

    Args:
        subject: ID del usuario, guardado en `sub`.
        settings: Configuración con la clave y la expiración.

    Returns:
        El token codificado.
    """
    now = datetime.now(UTC)
    payload = {"sub": subject, "iat": now, "exp": now + timedelta(minutes=settings.access_token_expire_minutes)}
    return jwt.encode(payload, settings.secret_key.get_secret_value(), algorithm=ALGORITHM)


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    settings: Annotated[Settings, Depends(get_settings)],
    db: DatabaseDep,
) -> User:
    """Obtiene el usuario del JWT.

    Raises:
        HTTPException: 401 si el token no es válido, ha caducado o su usuario ya no existe.
    """
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED, "Credenciales no válidas", headers={"WWW-Authenticate": "Bearer"}
    )
    try:
        payload = jwt.decode(
            token,
            settings.secret_key.get_secret_value(),
            algorithms=[ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
    except jwt.InvalidTokenError as e:
        raise unauthorized from e
    user = await db.users.get_by_id(payload["sub"])
    if user is None:
        raise unauthorized
    return user


async def get_current_active_user(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Obtiene el usuario del JWT si está activo.

    Raises:
        HTTPException: 403 si el usuario está desactivado.
    """
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Usuario desactivado")
    return user


CurrentUser = Annotated[User, Depends(get_current_active_user)]
