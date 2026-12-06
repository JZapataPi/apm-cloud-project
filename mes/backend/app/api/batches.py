from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession, OperatorUser, Pagination, SettingsDep
from app.schemas.batches import BatchDetail, BatchOut, OeeSampleOut
from app.schemas.common import Page
from app.schemas.orders import OrderLinkIn
from app.services import batches as service
from app.services import orders as orders_service
from app.services.timewindows import parse_bound

router = APIRouter(prefix="/api/batches", tags=["Lotes"])

_DATE_HELP = "AAAA-MM-DD (día local America/Bogota) o ISO 8601"


@router.get("", response_model=Page[BatchOut], summary="Listar lotes del SCADA")
def list_batches(
    db: DbSession,
    page: Pagination,
    settings: SettingsDep,
    _user: CurrentUser,
    status: Literal["RUNNING", "DONE", "CLOSED"] | None = None,
    recipe: str | None = None,
    route: Literal["bags", "cups"] | None = None,
    date_from: Annotated[str | None, Query(alias="from", description=_DATE_HELP)] = None,
    date_to: Annotated[str | None, Query(alias="to", description=_DATE_HELP)] = None,
    q: Annotated[str | None, Query(max_length=64, description="Busca en el id del lote")] = None,
) -> Page[BatchOut]:
    """Más recientes primero (por `started_at`). Incluye nombre de receta, último OEE
    acumulado del lote y la orden vinculada (si existe)."""
    items, total = service.list_batches(
        db,
        page,
        status=status,
        recipe=recipe,
        route=route,
        start=parse_bound(date_from, settings.tz, is_end=False),
        end=parse_bound(date_to, settings.tz, is_end=True),
        q=q,
    )
    return Page[BatchOut](items=items, total=total, page=page.page, page_size=page.page_size)


@router.get("/{batch_id}", response_model=BatchDetail, summary="Detalle / trazabilidad del lote")
def get_batch(batch_id: str, db: DbSession, _user: CurrentUser) -> BatchDetail:
    """Lote + receta + orden vinculada + muestras de OEE (por ts) + alarmas que se solapan
    en el tiempo con el lote + controles de calidad + consumo teórico del BOM escalado por
    unidades producidas / meta."""
    return service.get_batch_detail(db, batch_id)


@router.get(
    "/{batch_id}/oee-samples",
    response_model=list[OeeSampleOut],
    summary="Muestras de OEE del lote",
)
def get_batch_oee_samples(batch_id: str, db: DbSession, _user: CurrentUser) -> list[OeeSampleOut]:
    """OEE acumulado del lote muestreado por el SCADA cada ~30 s, en orden cronológico."""
    service.get_batch_or_404(db, batch_id)
    return service.oee_samples(db, batch_id)


@router.post(
    "/{batch_id}/order",
    response_model=BatchDetail,
    summary="Asignar el lote a una orden de producción",
)
def assign_order(
    batch_id: str, body: OrderLinkIn, db: DbSession, _user: OperatorUser
) -> BatchDetail:
    """Alias de `POST /api/production-orders/{id}/batches` con las mismas validaciones."""
    orders_service.link_batch(db, body.order_id, batch_id)
    return service.get_batch_detail(db, batch_id)
