"""Backend de la plataforma Cremia MES/ERP (FastAPI).

Corre en su propio contenedor. El frontend (otro contenedor, nginx) le reenvía
/api, y el Node-RED del SCADA lo llama en /api/planta dentro de la red de Docker.
Documentación interactiva de la API: /api/docs.
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select, text
from starlette.middleware.sessions import SessionMiddleware

from . import planta, rutas, rutas_erp, scada, semilla
from .config import get_settings
from .db import Base, SessionLocal, engine
from .servicios import ErrorNegocio

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def ciclo_de_vida(_app: FastAPI):
    # Crea las tablas que falten y carga los datos iniciales si la base está vacía.
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if semilla.cargar(db):
            logging.getLogger("cremia").info("Base de datos inicializada con los datos de La Hacienda.")
    yield


cfg = get_settings()
app = FastAPI(title="Cremia MES/ERP", version="1.0.0", lifespan=ciclo_de_vida,
              docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None,
              description="MES y ERP ligero de la línea de yogur de La Hacienda (Cremia Automations).")
app.add_middleware(SessionMiddleware, secret_key=cfg.secret_key, session_cookie="cremia_sesion",
                   max_age=12 * 3600, same_site="strict", https_only=cfg.cookie_segura)
app.include_router(rutas.router)
app.include_router(rutas_erp.router)
app.include_router(scada.router)
app.include_router(planta.router)


@app.exception_handler(ErrorNegocio)
async def error_negocio(_request: Request, exc: ErrorNegocio):
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.get("/api/salud", tags=["Sesión"])
def salud():
    """Para la verificación de salud de Docker: responde si la base de datos contesta."""
    with SessionLocal() as db:
        db.execute(text("select 1"))
        db.scalar(select(1))
    return {"estado": "ok"}
