from typing import Annotated, Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from fastapi.security import OAuth2PasswordRequestForm

from app.core.config import Settings, get_settings
from app.core.rate_limit import login_limiter, register_limiter
from app.core.security import create_access_token, hash_password, verify_password
from app.db import DatabaseDep
from app.db.base import DuplicateError
from app.models.item import User
from app.schemas.auth import Token, UserCreate, UserResponse

TOO_MANY: dict[int | str, dict[str, Any]] = {429: {"description": "Demasiadas peticiones desde la misma IP"}}

router = APIRouter(prefix="/auth", tags=["Auth"], responses=TOO_MANY)


@router.post(
    "/token",
    summary="Obtener un token",
    dependencies=[Depends(login_limiter)],
    responses={401: {"description": "Usuario o contraseña incorrectos"}},
)
async def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    settings: Annotated[Settings, Depends(get_settings)],
    db: DatabaseDep,
) -> Token:
    """Genera un JWT a partir del usuario y la contraseña (OAuth2 Form Data)."""
    user = await db.users.get_by_username(form.username)
    # bcrypt is slow on purpose: in a thread it does not block other requests
    valid = await run_in_threadpool(verify_password, form.password, user)
    if user is None or not valid or not user.is_active:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Usuario o contraseña incorrectos",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return Token(access_token=create_access_token(user.id, settings))


@router.post(
    "/register",
    summary="Registrar un usuario",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(register_limiter)],
    responses={409: {"description": "El nombre de usuario ya existe"}},
)
async def register(data: UserCreate, db: DatabaseDep) -> UserResponse:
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
        raise HTTPException(status.HTTP_409_CONFLICT, "El nombre de usuario ya existe") from e
    return UserResponse.model_validate(user)
