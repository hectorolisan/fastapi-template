from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, SecretStr, StringConstraints

from app.core.security import check_new_password


def check_password(password: SecretStr) -> SecretStr:
    """Aplica la política de contraseñas nuevas."""
    check_new_password(password.get_secret_value())
    return password


class Token(BaseModel):
    """Token de acceso OAuth2."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"


NewPassword = Annotated[SecretStr, AfterValidator(check_password)]


class UserCreate(BaseModel):
    """Datos para registrar un usuario."""

    model_config = ConfigDict(extra="forbid")

    # stored in lowercase, so nobody can register "Admin" to pass for "admin"
    username: Annotated[
        str, StringConstraints(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_-]+$", to_lower=True)
    ] = Field(examples=["nuevo-usuario"])
    email: Annotated[EmailStr, AfterValidator(str.lower)]
    password: NewPassword


class PasswordChange(BaseModel):
    """Datos para cambiar la contraseña."""

    model_config = ConfigDict(extra="forbid")

    current_password: SecretStr
    new_password: NewPassword


class UserResponse(BaseModel):
    """Datos públicos de un usuario."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    username: str
    email: EmailStr
    is_active: bool
