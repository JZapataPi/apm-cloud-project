from datetime import datetime, timezone
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession, Pagination, QualityUser, SettingsDep
from app.models import Batch, QualityCheck
from app.schemas.common import Page
from app.schemas.quality import QualityCheckCreate, QualityCheckOut, QualityResult
from app.services.bom import to_decimal
from app.services.quality import reference_ranges, suggest_result

router = APIRouter(prefix="/api/quality", tags=["Calidad"])


@router.get("/reference", summary="Valores de referencia de calidad")
def reference(_user: CurrentUser) -> dict[str, Any]:
    return reference_ranges()


@router.get("/checks", response_model=Page[QualityCheckOut], summary="Listar controles de calidad")
def list_checks(
    db: DbSession,
    page: Pagination,
    _user: CurrentUser,
    batch_id: Annotated[str | None, Query(max_length=64)] = None,
    result: QualityResult | None = None,
) -> Page[QualityCheckOut]:
    stmt = select(QualityCheck)
    if batch_id:
        stmt = stmt.where(QualityCheck.batch_id == batch_id)
    if result:
        stmt = stmt.where(QualityCheck.result == result)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    checks = db.scalars(
        stmt.order_by(QualityCheck.checked_at.desc(), QualityCheck.id.desc())
        .offset(page.offset)
        .limit(page.page_size)
    ).all()
    return Page[QualityCheckOut](
        items=[QualityCheckOut.model_validate(c) for c in checks],
        total=total,
        page=page.page,
        page_size=page.page_size,
    )


@router.post(
    "/checks",
    response_model=QualityCheckOut,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar control de calidad (admin o calidad)",
)
def create_check(
    body: QualityCheckCreate, db: DbSession, settings: SettingsDep, user: QualityUser
) -> QualityCheckOut:
    """Si `result` se omite se sugiere: CONFORME si pH 4.4–4.6 y grasa 2.6–3.1 %,
    NO_CONFORME si algún valor medido está fuera de rango."""
    if db.get(Batch, body.batch_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Lote {body.batch_id} no encontrado.")
    result = body.result or suggest_result(body.ph, body.fat_pct)
    if result is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Indique el resultado o al menos una medición de pH o grasa.",
        )
    checked_at = body.checked_at or datetime.now(timezone.utc)
    if checked_at.tzinfo is None:
        # Naive timestamps are plant local time.
        checked_at = checked_at.replace(tzinfo=settings.tz)

    def dec(v: float | None):
        return to_decimal(v) if v is not None else None

    check = QualityCheck(
        batch_id=body.batch_id,
        checked_at=checked_at,
        ph=dec(body.ph),
        fat_pct=dec(body.fat_pct),
        temperature=dec(body.temperature),
        result=result,
        notes=body.notes,
        checked_by=user.email,
    )
    db.add(check)
    db.commit()
    return QualityCheckOut.model_validate(check)
