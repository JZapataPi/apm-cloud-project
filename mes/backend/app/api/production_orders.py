from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, DbSession, OperatorUser, Pagination, SettingsDep
from app.schemas.common import Page
from app.schemas.orders import (
    BatchLinkIn,
    OrderCreate,
    OrderDetail,
    OrderOut,
    OrderStatus,
    OrderStatusUpdate,
    OrderUpdate,
)
from app.services import orders as service

router = APIRouter(prefix="/api/production-orders", tags=["Órdenes de producción"])


@router.get("", response_model=Page[OrderOut], summary="Listar órdenes de producción")
def list_orders(
    db: DbSession,
    page: Pagination,
    _user: CurrentUser,
    status_: Annotated[OrderStatus | None, Query(alias="status")] = None,
    recipe_code: str | None = None,
    q: Annotated[str | None, Query(max_length=100, description="Busca en código y notas")] = None,
    due_from: date | None = None,
    due_to: date | None = None,
) -> Page[OrderOut]:
    """Ordenadas por prioridad (desc) y fecha compromiso. Cada orden incluye sus métricas
    planificado vs. real (producido, empacado, cumplimiento %, merma)."""
    items, total = service.list_orders(
        db,
        page,
        status=status_,
        recipe_code=recipe_code,
        q=q,
        due_from=due_from,
        due_to=due_to,
    )
    return Page[OrderOut](items=items, total=total, page=page.page, page_size=page.page_size)


@router.post(
    "",
    response_model=OrderDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Crear orden (estado DRAFT)",
)
def create_order(
    body: OrderCreate, db: DbSession, settings: SettingsDep, user: OperatorUser
) -> OrderDetail:
    """Si no se envía `code` se genera `OP-AAAAMMDD-NNN` con la fecha local (America/Bogota)."""
    local_today = datetime.now(settings.tz).date()
    order_id = service.create_order(db, body, user.email, local_today)
    return service.get_order_detail(db, order_id)


@router.get("/{order_id}", response_model=OrderDetail, summary="Detalle de la orden")
def get_order(order_id: int, db: DbSession, _user: CurrentUser) -> OrderDetail:
    return service.get_order_detail(db, order_id)


@router.put("/{order_id}", response_model=OrderDetail, summary="Editar orden")
def update_order(
    order_id: int, body: OrderUpdate, db: DbSession, _user: OperatorUser
) -> OrderDetail:
    """La receta solo puede cambiarse en DRAFT; en COMPLETED/CANCELLED solo las notas."""
    service.update_order(db, order_id, body)
    return service.get_order_detail(db, order_id)


@router.delete(
    "/{order_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Eliminar orden (solo DRAFT o CANCELLED)",
)
def delete_order(order_id: int, db: DbSession, _user: OperatorUser) -> Response:
    service.delete_order(db, order_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/{order_id}/status", response_model=OrderDetail, summary="Cambiar estado")
def change_status(
    order_id: int, body: OrderStatusUpdate, db: DbSession, _user: OperatorUser
) -> OrderDetail:
    """Transiciones: DRAFT → RELEASED | CANCELLED; RELEASED → IN_PROGRESS | CANCELLED;
    IN_PROGRESS → COMPLETED | CANCELLED. Cualquier otra devuelve 400."""
    service.change_status(db, order_id, body.status)
    return service.get_order_detail(db, order_id)


@router.post(
    "/{order_id}/batches",
    response_model=OrderDetail,
    summary="Vincular un lote real del SCADA a la orden",
)
def link_batch(
    order_id: int, body: BatchLinkIn, db: DbSession, _user: OperatorUser
) -> OrderDetail:
    """El lote debe existir y tener la misma receta (400); la orden debe estar RELEASED o
    IN_PROGRESS (400); un lote solo puede pertenecer a una orden (409). Vincular a una orden
    RELEASED la pasa a IN_PROGRESS."""
    service.link_batch(db, order_id, body.batch_id)
    return service.get_order_detail(db, order_id)


@router.delete(
    "/{order_id}/batches/{batch_id}",
    response_model=OrderDetail,
    summary="Desvincular un lote de la orden",
)
def unlink_batch(order_id: int, batch_id: str, db: DbSession, _user: OperatorUser) -> OrderDetail:
    service.unlink_batch(db, order_id, batch_id)
    return service.get_order_detail(db, order_id)
