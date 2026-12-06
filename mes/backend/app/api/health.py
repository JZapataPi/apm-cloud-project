import logging
from datetime import datetime, timezone

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.db import engine

router = APIRouter(prefix="/api", tags=["Sistema"])
logger = logging.getLogger("mes.health")


@router.get("/health", summary="Estado del servicio y de la base de datos (sin autenticación)")
def health() -> JSONResponse:
    """Usado por el healthcheck de Docker: 200 si la BD responde, 503 si no."""
    now = datetime.now(timezone.utc).isoformat()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001 - any DB failure means "unhealthy"
        logger.warning("Healthcheck: base de datos no disponible (%s).", exc.__class__.__name__)
        return JSONResponse(status_code=503, content={"status": "error", "db": "error", "time": now})
    return JSONResponse(content={"status": "ok", "db": "ok", "time": now})
