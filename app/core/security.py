import hashlib
import hmac
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import uuid4

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from passlib.context import CryptContext

from app.core.config import Settings, get_settings
from app.db import DatabaseDep
from app.models.item import User

ALGORITHM = "HS256"
# bcrypt ignores everything past byte 72
MAX_PASSWORD_BYTES = 72
# NIST SP 800-63B-4 minimum when the password is the only factor
MIN_PASSWORD_LENGTH = 15

pwd_context = CryptContext(schemes=["bcrypt"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token")


def is_hashable(password: str) -> bool:
    """Indica si bcrypt puede procesar la contraseña completa, sin truncarla."""
    return len(password.encode()) <= MAX_PASSWORD_BYTES and "\0" not in password


def check_new_password(password: str) -> None:
    """Comprueba que una contraseña nueva sea segura.

    Raises:
        ValueError: Si es corta, demasiado larga o fácil de adivinar.
    """
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres")
    if not is_hashable(password):
        raise ValueError(f"La contraseña no puede superar {MAX_PASSWORD_BYTES} bytes ni contener caracteres nulos")
    # shortcut: only digits and repeated blocks, use a list of leaked passwords to block all common ones
    lowered = password.lower()
    if lowered.isdigit() or lowered in (lowered * 2)[1:-1]:
        raise ValueError("La contraseña no puede ser solo números ni un texto repetido")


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


def _password_mark(user: User, settings: Settings) -> str:
    # changes with the password, so every token issued before stops working
    key = settings.secret_key.get_secret_value().encode()
    return hmac.new(key, f"password:{user.hashed_password}".encode(), hashlib.sha256).hexdigest()


def create_access_token(user: User, settings: Settings) -> str:
    """Genera un JWT firmado.

    Args:
        user: Usuario al que identifica el token. Su ID se guarda en `sub`.
        settings: Configuración con la clave y la expiración.

    Returns:
        El token codificado.
    """
    now = datetime.now(UTC)
    payload = {
        "sub": user.id,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
        "jti": str(uuid4()),
        "pwd": _password_mark(user, settings),
    }
    return jwt.encode(payload, settings.secret_key.get_secret_value(), algorithm=ALGORITHM)


@dataclass(frozen=True, slots=True)
class Session:
    """Usuario autenticado y datos de su token."""

    user: User
    token_id: str
    expires_at: datetime


async def get_session(
    request: Request,
    token: Annotated[str, Depends(oauth2_scheme)],
    settings: Annotated[Settings, Depends(get_settings)],
    db: DatabaseDep,
) -> Session:
    """Obtiene la sesión del JWT.

    Raises:
        HTTPException: 401 si el token no es válido, ha caducado, está anulado o es anterior a un cambio de contraseña.
    """
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED, "Credenciales no válidas", headers={"WWW-Authenticate": "Bearer"}
    )
    try:
        payload = jwt.decode(
            token,
            settings.secret_key.get_secret_value(),
            algorithms=[ALGORITHM],
            options={"require": ["exp", "sub", "jti", "pwd"]},
        )
    except jwt.InvalidTokenError as e:
        raise unauthorized from e
    user = await db.users.get_by_id(payload["sub"])
    if user is None or not hmac.compare_digest(payload["pwd"], _password_mark(user, settings)):
        raise unauthorized
    request.state.user = user.id
    if await db.revoked_tokens.contains(payload["jti"]):
        raise unauthorized
    return Session(user, payload["jti"], datetime.fromtimestamp(payload["exp"], UTC))


CurrentSession = Annotated[Session, Depends(get_session)]


async def get_current_active_user(session: CurrentSession) -> User:
    """Obtiene el usuario del JWT si está activo.

    Raises:
        HTTPException: 403 si el usuario está desactivado.
    """
    if not session.user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Usuario desactivado")
    return session.user


CurrentUser = Annotated[User, Depends(get_current_active_user)]
