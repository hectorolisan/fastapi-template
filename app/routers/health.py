from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel

from app.core.config import DatabaseEngine, Settings, get_settings
from app.db import DatabaseDep

router = APIRouter(tags=["Health"])


class HealthResponse(BaseModel):
    """Estado de la API y de la base de datos activa."""

    status: Literal["ok", "error"]
    database: DatabaseEngine


@router.get(
    "/status",
    summary="Estado de la API",
    responses={503: {"model": HealthResponse, "description": "La base de datos no responde"}},
)
async def get_status(
    response: Response, db: DatabaseDep, settings: Annotated[Settings, Depends(get_settings)]
) -> HealthResponse:
    """Comprueba que la API funciona y que la base de datos activa responde."""
    if await db.ping():
        return HealthResponse(status="ok", database=settings.db_engine)
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(status="error", database=settings.db_engine)
