from datetime import datetime, timezone
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.api.deps import CurrentUser, DbSession, SettingsDep
from app.schemas.orders import OrderStatus
from app.services import reports as service
from app.services.csv_export import csv_response
from app.services.timewindows import resolve_range

router = APIRouter(prefix="/api/reports", tags=["Reportes"])

_DATE_HELP = "AAAA-MM-DD (día local America/Bogota) o ISO 8601. Por defecto: últimos 30 días."
DateFrom = Annotated[str | None, Query(alias="from", description=_DATE_HELP)]
DateTo = Annotated[str | None, Query(alias="to", description=_DATE_HELP)]
Export = Annotated[Literal["csv"] | None, Query(description="csv = descargar CSV (UTF-8)")]

_CSV_RESPONSE = {200: {"content": {"text/csv": {}}, "description": "JSON o CSV con ?export=csv"}}


class ReportOut(BaseModel):
    group: str | None
    start: datetime
    end: datetime
    rows: list[dict[str, Any]]


def _period_header(group: str) -> list[str]:
    if group == "recipe":
        return ["Código receta", "Receta"]
    return ["Semana (lunes)" if group == "week" else "Fecha"]


def _period_cells(group: str, row: dict[str, Any]) -> list[Any]:
    if group == "recipe":
        return [row["recipe"], row["recipe_name"]]
    return [row["period"]]


def _stamp(now: datetime, settings) -> str:
    return now.astimezone(settings.tz).strftime("%Y%m%d")


@router.get(
    "/oee",
    response_model=ReportOut,
    responses=_CSV_RESPONSE,
    summary="OEE por día, semana o receta",
)
def oee_report(
    db: DbSession,
    settings: SettingsDep,
    _user: CurrentUser,
    group: Literal["day", "week", "recipe"] = "day",
    date_from: DateFrom = None,
    date_to: DateTo = None,
    export: Export = None,
) -> Any:
    """Usa el último muestreo (OEE acumulado final) de cada lote iniciado en el rango.
    Día y semana se calculan en hora local America/Bogota."""
    now = datetime.now(timezone.utc)
    start, end = resolve_range(date_from, date_to, settings.tz, now)
    rows = service.oee_report(db, group, start, end, settings.tz_name)
    if export == "csv":
        headers = _period_header(group) + [
            "Lotes",
            "Disponibilidad %",
            "Rendimiento %",
            "Calidad %",
            "OEE %",
            "OEE mínimo %",
            "OEE máximo %",
            "Tasa (u/min)",
        ]
        data = [
            _period_cells(group, r)
            + [
                r["batches"],
                r["availability"],
                r["performance"],
                r["quality"],
                r["oee"],
                r["oee_min"],
                r["oee_max"],
                r["rate_u_min"],
            ]
            for r in rows
        ]
        return csv_response(f"reporte_oee_{group}_{_stamp(now, settings)}", headers, data, settings.tz)
    return ReportOut(group=group, start=start, end=end, rows=rows)


@router.get(
    "/production",
    response_model=ReportOut,
    responses=_CSV_RESPONSE,
    summary="Producción por día o receta",
)
def production_report(
    db: DbSession,
    settings: SettingsDep,
    _user: CurrentUser,
    group: Literal["day", "recipe"] = "day",
    date_from: DateFrom = None,
    date_to: DateTo = None,
    export: Export = None,
) -> Any:
    """Suma de meta, producido y empacado (y merma) de los lotes iniciados en el rango."""
    now = datetime.now(timezone.utc)
    start, end = resolve_range(date_from, date_to, settings.tz, now)
    rows = service.production_report(db, group, start, end, settings.tz_name)
    if export == "csv":
        headers = _period_header(group) + [
            "Lotes",
            "Meta (u)",
            "Producido (u)",
            "Empacado (u)",
            "Merma (u)",
            "Merma %",
        ]
        data = [
            _period_cells(group, r)
            + [
                r["batches"],
                r["target_units"],
                r["units_produced"],
                r["units_packaged"],
                r["waste_units"],
                r["waste_pct"],
            ]
            for r in rows
        ]
        return csv_response(
            f"reporte_produccion_{group}_{_stamp(now, settings)}", headers, data, settings.tz
        )
    return ReportOut(group=group, start=start, end=end, rows=rows)


@router.get(
    "/orders",
    response_model=ReportOut,
    responses=_CSV_RESPONSE,
    summary="Cumplimiento de órdenes de producción",
)
def orders_report(
    db: DbSession,
    settings: SettingsDep,
    _user: CurrentUser,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    status: OrderStatus | None = None,
    export: Export = None,
) -> Any:
    """Órdenes creadas en el rango con planificado vs. real (cumplimiento %, merma) y si se
    completaron a tiempo respecto a la fecha compromiso."""
    now = datetime.now(timezone.utc)
    start, end = resolve_range(date_from, date_to, settings.tz, now)
    rows = service.orders_report(db, start, end, settings.tz_name, status)
    if export == "csv":
        headers = [
            "Código",
            "Código receta",
            "Receta",
            "Estado",
            "Prioridad",
            "Meta (u)",
            "Lotes",
            "Producido (u)",
            "Empacado (u)",
            "Cumplimiento %",
            "Merma (u)",
            "Merma %",
            "Fecha compromiso",
            "Creada",
            "Iniciada",
            "Completada",
            "A tiempo",
        ]
        data = [
            [
                r["code"],
                r["recipe_code"],
                r["recipe_name"],
                r["status_label"],
                r["priority"],
                r["target_units"],
                r["batch_count"],
                r["produced"],
                r["packaged"],
                r["compliance_pct"],
                r["waste_units"],
                r["waste_pct"],
                r["due_date"],
                r["created_at"],
                r["started_at"],
                r["completed_at"],
                r["on_time"],
            ]
            for r in rows
        ]
        return csv_response(f"reporte_ordenes_{_stamp(now, settings)}", headers, data, settings.tz)
    return ReportOut(group=None, start=start, end=end, rows=rows)
