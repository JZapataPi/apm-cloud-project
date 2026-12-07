from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbSession, OperatorUser, Pagination, SettingsDep
from app.schemas.common import Page
from app.schemas.inventory import (
    Category,
    ConsumeBatchResult,
    ItemCreate,
    ItemOut,
    ItemUpdate,
    MovementCreate,
    MovementOut,
    MovementResult,
    MovementType,
    StockOut,
)
from app.services import inventory as service
from app.services.timewindows import parse_bound

router = APIRouter(prefix="/api/inventory", tags=["Inventario"])

_DATE_HELP = "AAAA-MM-DD (día local America/Bogota) o ISO 8601"


@router.get("/items", response_model=Page[ItemOut], summary="Listar ítems")
def list_items(
    db: DbSession,
    page: Pagination,
    _user: CurrentUser,
    category: Category | None = None,
    q: Annotated[str | None, Query(max_length=100, description="Busca en SKU y nombre")] = None,
    low_stock: Annotated[bool | None, Query(description="true = solo bajo mínimo")] = None,
) -> Page[ItemOut]:
    items, total = service.list_items(db, page, category=category, q=q, low_stock=low_stock)
    return Page[ItemOut](items=items, total=total, page=page.page, page_size=page.page_size)


@router.post(
    "/items", response_model=ItemOut, status_code=status.HTTP_201_CREATED, summary="Crear ítem"
)
def create_item(body: ItemCreate, db: DbSession, user: OperatorUser) -> ItemOut:
    """El SKU es único (409). Un stock inicial > 0 se registra como entrada 'Stock inicial'."""
    return service.item_out(service.create_item(db, body, user.email))


@router.get("/items/{item_id}", response_model=ItemOut, summary="Detalle de ítem")
def get_item(item_id: int, db: DbSession, _user: CurrentUser) -> ItemOut:
    return service.item_out(service.get_item(db, item_id))


@router.put("/items/{item_id}", response_model=ItemOut, summary="Editar ítem")
def update_item(item_id: int, body: ItemUpdate, db: DbSession, _user: OperatorUser) -> ItemOut:
    """El stock actual no se edita aquí: registre un movimiento (entrada, salida o ajuste)."""
    return service.item_out(service.update_item(db, item_id, body))


@router.get("/movements", response_model=Page[MovementOut], summary="Listar movimientos")
def list_movements(
    db: DbSession,
    page: Pagination,
    settings: SettingsDep,
    _user: CurrentUser,
    item_id: int | None = None,
    type: MovementType | None = None,
    ref: Annotated[str | None, Query(max_length=100)] = None,
    date_from: Annotated[str | None, Query(alias="from", description=_DATE_HELP)] = None,
    date_to: Annotated[str | None, Query(alias="to", description=_DATE_HELP)] = None,
) -> Page[MovementOut]:
    """Más recientes primero."""
    items, total = service.list_movements(
        db,
        page,
        item_id=item_id,
        movement_type=type,
        ref=ref,
        start=parse_bound(date_from, settings.tz, is_end=False),
        end=parse_bound(date_to, settings.tz, is_end=True),
    )
    return Page[MovementOut](items=items, total=total, page=page.page, page_size=page.page_size)


@router.post(
    "/movements",
    response_model=MovementResult,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar movimiento (entrada, salida o ajuste)",
)
def create_movement(body: MovementCreate, db: DbSession, user: OperatorUser) -> MovementResult:
    """IN/OUT: cantidad > 0. ADJUST: delta con signo distinto de cero. Una salida o ajuste
    que deje el stock por debajo de cero devuelve 400. El stock se actualiza en la misma
    transacción (fila del ítem bloqueada con SELECT ... FOR UPDATE)."""
    return service.create_movement(db, body, user.email)


@router.get("/stock", response_model=StockOut, summary="Vista de stock con alertas de mínimo")
def stock(db: DbSession, _user: CurrentUser) -> StockOut:
    return service.stock_overview(db)


@router.post(
    "/consume-batch/{batch_id}",
    response_model=ConsumeBatchResult,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar consumo teórico de un lote (BOM)",
)
def consume_batch(batch_id: str, db: DbSession, user: OperatorUser) -> ConsumeBatchResult:
    """Crea salidas por cada línea del BOM escaladas por unidades producidas / meta, con
    `ref` = id del lote. Rechaza con 409 si ya existen salidas con esa referencia y con 400
    si el lote sigue en curso o falta stock. Si existe el ítem PT-<receta>, las unidades
    empacadas del lote entran como producto terminado (movimiento IN con la misma ref)."""
    return service.consume_batch(db, batch_id, user.email)
