"""Cremia MES/ERP - Planta la Hacienda: FastAPI application."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app import __version__
from app.api import (
    alarms,
    auth,
    batches,
    dashboard,
    erp,
    health,
    inventory,
    production_orders,
    quality,
    recipes,
    reports,
    users,
)
from app.core.config import get_settings
from app.db import SessionLocal, init_schema, wait_for_db
from app.seed import run_seed
from app.services.errors import DomainError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("mes")

settings = get_settings()


def _startup() -> None:
    wait_for_db()
    init_schema()
    with SessionLocal() as db:
        run_seed(db)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Blocking DB work runs in a thread so the event loop stays responsive.
    await run_in_threadpool(_startup)
    logger.info("MES/ERP listo. Documentación en /docs")
    yield


DESCRIPTION = """
API del **MES/ERP ligero** de *Cremia Automations* para **Planta la Hacienda**.

- Lee la producción real desde la PostgreSQL compartida con el SCADA (Node-RED):
  `batches`, `oee_samples`, `alarms`, `tag_history`, `recipes`.
- Gestiona tablas propias: órdenes de producción, inventario, BOM, calidad, usuarios,
  compras (proveedores, órdenes de compra, recepción de leche) y ventas (clientes, pedidos).
- **No envía comandos** a la planta ni publica en MQTT: el control de línea es del SCADA.

Autenticación: JWT Bearer. Use `POST /api/auth/login` (JSON) o el botón *Authorize*
(formulario, `username` = correo). Fechas en ISO 8601 con zona (UTC); los filtros
`from`/`to` aceptan `AAAA-MM-DD` interpretado en hora local America/Bogota.

Listas paginadas: `?page=1&page_size=20` (máx. 100) → `{items, total, page, page_size}`.
Errores: `{"detail": "<mensaje en español>"}`.
"""

TAGS = [
    {"name": "Autenticación", "description": "Inicio de sesión JWT y usuario actual."},
    {"name": "Usuarios", "description": "Gestión de usuarios y roles (solo admin)."},
    {"name": "Panel", "description": "KPIs, estado de línea y series para el dashboard."},
    {"name": "Recetas", "description": "Productos/recetas del SCADA y su ficha (BOM)."},
    {"name": "Órdenes de producción", "description": "Planificación MES y vínculo con lotes reales."},
    {"name": "Lotes", "description": "Lotes del SCADA y trazabilidad."},
    {"name": "Inventario", "description": "Ítems, movimientos y stock (ERP ligero)."},
    {"name": "Compras", "description": "Proveedores, órdenes de compra y recepción de leche cruda."},
    {"name": "Ventas", "description": "Clientes, pedidos y despachos de producto terminado."},
    {"name": "Calidad", "description": "Controles de calidad por lote."},
    {"name": "Alarmas", "description": "Alarmas del SCADA (solo lectura)."},
    {"name": "Reportes", "description": "OEE, producción y cumplimiento; exportación CSV."},
    {"name": "Sistema", "description": "Salud del servicio."},
]

app = FastAPI(
    title="Cremia MES/ERP - Planta la Hacienda",
    version=__version__,
    description=DESCRIPTION,
    openapi_tags=TAGS,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Content-Disposition"],
)


@app.exception_handler(DomainError)
async def domain_error_handler(_request: Request, exc: DomainError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Error no controlado en %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Error interno del servidor. Intente de nuevo o contacte al administrador."},
    )


def _field_path(loc: tuple) -> str:
    parts = [str(p) for p in loc if p not in ("body", "query", "path", "header")]
    return ".".join(parts) or "solicitud"


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = exc.errors()
    fields = ", ".join(sorted({_field_path(tuple(e.get("loc", ()))) for e in errors}))
    return JSONResponse(
        status_code=422,
        content={
            "detail": f"Datos inválidos en: {fields}.",
            "errors": [
                {"field": _field_path(tuple(e.get("loc", ()))), "message": e.get("msg", ""), "type": e.get("type", "")}
                for e in errors
            ],
        },
    )


for module in (
    health,
    auth,
    users,
    dashboard,
    recipes,
    production_orders,
    batches,
    inventory,
    quality,
    alarms,
    reports,
):
    app.include_router(module.router)

for router in erp.routers:
    app.include_router(router)
