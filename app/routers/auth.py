from typing import Annotated, Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.security import OAuth2PasswordRequestForm

from app.core.audit import log_event
from app.core.config import Settings, get_settings
from app.core.rate_limit import account_limiter, client_key, ip_account_limiter, login_limiter, register_limiter
from app.core.security import CurrentSession, CurrentUser, create_access_token, hash_password, verify_password
from app.db import DatabaseDep
from app.db.base import DuplicateError
from app.models.item import User
from app.schemas.auth import PasswordChange, Token, UserCreate, UserResponse

TOO_MANY: dict[int | str, dict[str, Any]] = {429: {"description": "Demasiadas peticiones o intentos fallidos"}}

router = APIRouter(prefix="/auth", tags=["Auth"], responses=TOO_MANY)


@router.post(
    "/token",
    summary="Obtener un token",
    dependencies=[Depends(login_limiter)],
    responses={401: {"description": "Usuario o contraseña incorrectos"}},
)
async def login(
    request: Request,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    settings: Annotated[Settings, Depends(get_settings)],
    db: DatabaseDep,
) -> Token:
    """Genera un JWT a partir del usuario y la contraseña (OAuth2 Form Data)."""
    request.state.user = account = form.username[:50].lower()
    # counted before the check, so parallel attempts cannot pass the limit
    ip_account = f"{client_key(request)} {account}"
    ip_account_limiter.hit(ip_account)
    account_limiter.hit(account)
    user = await db.users.get_by_username(form.username.lower())
    # bcrypt is slow on purpose: in a thread it does not block other requests
    valid = await run_in_threadpool(verify_password, form.password, user)
    if user is None or not valid or not user.is_active:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Usuario o contraseña incorrectos",
            headers={"WWW-Authenticate": "Bearer"},
        )
    ip_account_limiter.forgive(ip_account)
    account_limiter.forgive(account)
    log_event(request, "login")
    return Token(access_token=create_access_token(user, settings))


@router.post(
    "/register",
    summary="Registrar un usuario",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(register_limiter)],
    responses={409: {"description": "El nombre de usuario o el email ya están en uso"}},
)
async def register(request: Request, data: UserCreate, db: DatabaseDep) -> UserResponse:
    """Crea un usuario activo."""
    user = User(
        id=str(uuid4()),
        username=data.username,
        email=data.email,
        hashed_password=await run_in_threadpool(hash_password, data.password.get_secret_value()),
    )
    try:
        await db.users.add(user)
    except DuplicateError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, "El nombre de usuario o el email ya están en uso") from e
    log_event(request, "register", user.id)
    return UserResponse.model_validate(user)


@router.post(
    "/logout",
    summary="Cerrar sesión",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={401: {"description": "Falta el token o no es válido"}},
)
async def logout(request: Request, session: CurrentSession, db: DatabaseDep) -> None:
    """Anula el token con el que se hace la petición."""
    await db.revoked_tokens.add(session.token_id, session.expires_at)
    log_event(request, "logout")


@router.put(
    "/password",
    summary="Cambiar la contraseña",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(login_limiter)],
    responses={
        400: {"description": "La contraseña actual no es correcta"},
        401: {"description": "Falta el token o no es válido"},
    },
)
async def change_password(request: Request, data: PasswordChange, user: CurrentUser, db: DatabaseDep) -> None:
    """Cambia la contraseña y anula todos los tokens anteriores del usuario."""
    if not await run_in_threadpool(verify_password, data.current_password.get_secret_value(), user):
        log_event(request, "password_change_failed")
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "La contraseña actual no es correcta")
    hashed_password = await run_in_threadpool(hash_password, data.new_password.get_secret_value())
    await db.users.set_password(user.id, hashed_password)
    log_event(request, "password_changed")
