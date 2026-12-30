from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, status

from app.core.security import CurrentUser, get_current_active_user
from app.db import DatabaseDep
from app.models.item import User
from app.schemas.item import (
    ID_PATTERN,
    MAX_LIMIT,
    MAX_SKIP,
    ItemCreate,
    ItemResponse,
    ItemSearch,
    ItemUpdate,
)

Responses = dict[int | str, dict[str, Any]]

NOT_FOUND: Responses = {404: {"description": "El artículo no existe"}}
NOT_OWNER: Responses = {403: {"description": "El artículo pertenece a otro usuario"}}
BAD_JSON: Responses = {400: {"description": "El cuerpo no es un JSON válido"}}

router = APIRouter(
    prefix="/items",
    tags=["Items"],
    dependencies=[Depends(get_current_active_user)],
    responses={401: {"description": "Falta el token o no es válido"}},
)

ItemId = Annotated[str, Path(pattern=ID_PATTERN, description="ID del artículo", examples=["item-001"])]


async def _get_item(db: DatabaseDep, item_id: str) -> ItemResponse:
    item = await db.items.get_by_id(item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Artículo no encontrado")
    return item


async def _check_owner(db: DatabaseDep, item_id: str, user: User) -> None:
    if (await _get_item(db, item_id)).owner_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "El artículo pertenece a otro usuario")


@router.get("", summary="Listar artículos")
async def list_items(
    db: DatabaseDep,
    skip: Annotated[int, Query(ge=0, le=MAX_SKIP, description="Artículos que se saltan")] = 0,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT, description="Máximo de artículos devueltos")] = 10,
) -> list[ItemResponse]:
    """Devuelve una página de artículos ordenados por ID."""
    return await db.items.get_all(skip, limit)


# FastAPI leaves the body of QUERY requests out of the OpenAPI schema
SEARCH_BODY = {
    "requestBody": {
        "required": True,
        "content": {
            "application/json": {
                "schema": {"$ref": "#/components/schemas/ItemSearch"},
                "example": {"name": "teclado", "max_price": 100},
            }
        },
    }
}


@router.api_route(
    "/search", methods=["QUERY"], summary="Buscar artículos", responses=BAD_JSON, openapi_extra=SEARCH_BODY
)
async def search_items(filters: ItemSearch, db: DatabaseDep) -> list[ItemResponse]:
    """Busca artículos con filtros en el cuerpo JSON, sin efectos secundarios."""
    return await db.items.search(filters)


@router.get("/{item_id}", summary="Obtener un artículo", responses=NOT_FOUND)
async def get_item(item_id: ItemId, db: DatabaseDep) -> ItemResponse:
    """Devuelve un artículo por su ID."""
    return await _get_item(db, item_id)


@router.head("/{item_id}", summary="Comprobar si existe un artículo", responses=NOT_FOUND)
async def head_item(item_id: ItemId, db: DatabaseDep) -> Response:
    """Indica en la cabecera `X-Item-Exists` si el artículo existe, sin cuerpo."""
    exists = await db.items.get_by_id(item_id) is not None
    return Response(
        status_code=status.HTTP_200_OK if exists else status.HTTP_404_NOT_FOUND,
        headers={"X-Item-Exists": str(exists).lower()},
    )


@router.post("", summary="Crear un artículo", status_code=status.HTTP_201_CREATED, responses=BAD_JSON)
async def create_item(item: ItemCreate, db: DatabaseDep, user: CurrentUser) -> ItemResponse:
    """Crea un artículo que pertenece al usuario autenticado."""
    return await db.items.create(item, user.id)


@router.put("/{item_id}", summary="Reemplazar un artículo", responses={**BAD_JSON, **NOT_OWNER, **NOT_FOUND})
async def update_item(item_id: ItemId, item: ItemUpdate, db: DatabaseDep, user: CurrentUser) -> ItemResponse:
    """Reemplaza todos los campos editables de un artículo propio."""
    await _check_owner(db, item_id, user)
    updated = await db.items.update(item_id, item)
    if updated is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Artículo no encontrado")
    return updated


@router.delete(
    "/{item_id}",
    summary="Eliminar un artículo",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={**NOT_OWNER, **NOT_FOUND},
)
async def delete_item(item_id: ItemId, db: DatabaseDep, user: CurrentUser) -> None:
    """Elimina un artículo propio."""
    await _check_owner(db, item_id, user)
    if not await db.items.delete(item_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Artículo no encontrado")
