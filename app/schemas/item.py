from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

# id is a UUID string, valid in both engines, so MongoDB ObjectId is not used
ID_PATTERN = r"^[A-Za-z0-9-]{1,36}$"
# MongoDB rejects null characters in $regex
NO_NULLS = r"^[^\x00]*$"
MAX_SKIP = 1_000_000
MAX_LIMIT = 100

Amount = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class ItemBase(BaseModel):
    """Campos editables de un artículo."""

    # extra fields are rejected, so MongoDB operators such as $ne never reach a query
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=3, max_length=50, pattern=NO_NULLS, examples=["Ratón inalámbrico"])
    description: str | None = Field(
        default=None, max_length=500, pattern=NO_NULLS, examples=["Sensor óptico de 8000 DPI"]
    )
    price: float = Field(gt=0, allow_inf_nan=False, examples=[49.99])
    tax: Amount | None = Field(default=None, examples=[21.0])


class ItemCreate(ItemBase):
    """Datos para crear un artículo."""


class ItemUpdate(ItemBase):
    """Datos para reemplazar un artículo. Los campos opcionales omitidos quedan en `null`."""


class ItemResponse(BaseModel):
    """Artículo guardado."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str | None
    price: float
    tax: float | None
    owner_id: str


class ItemSearch(BaseModel):
    """Filtros de búsqueda. Se combinan con AND."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(
        default=None, min_length=1, max_length=50, pattern=NO_NULLS, description="Texto contenido en el nombre"
    )
    min_price: Amount | None = None
    max_price: Amount | None = None
    owner_id: str | None = Field(default=None, pattern=ID_PATTERN)
    skip: int = Field(default=0, ge=0, le=MAX_SKIP)
    limit: int = Field(default=10, ge=1, le=MAX_LIMIT)

    @model_validator(mode="after")
    def check_price_range(self) -> Self:
        """Comprueba que el rango de precios no esté invertido."""
        if self.min_price is not None and self.max_price is not None and self.min_price > self.max_price:
            raise ValueError("min_price no puede ser mayor que max_price")
        return self
