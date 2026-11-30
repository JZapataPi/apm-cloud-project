"""API de planta: la usa el Node-RED del SCADA, que es el puente con el PLC y el gemelo digital.

Node-RED consulta la orden activa y su receta de control para llevarla al PLC, y
envía los conteos, estados de máquina y mediciones que recibe por MQTT. Se
autentica con la cabecera X-API-Key.
"""
import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .deps import clave_planta
from .integracion import procesar
from .models import OrdenProduccion
from .serializar import orden_resumen
from .servicios import ErrorNegocio, orden_en_proceso

router = APIRouter(prefix="/api/planta", tags=["Planta (Node-RED)"], dependencies=[Depends(clave_planta)])


class EventoEntrada(BaseModel):
    tipo: str = Field(description="conteo_llenadas, conteo_buenas, empaques, maquina, medicion, fase o alarma")
    datos: dict = Field(default_factory=dict, examples=[{"valor": 1520}, {"nombre": "ph_corte", "valor": 4.52}])
    mensaje_id: str | None = Field(default=None, description="Identificador único; un reenvío no se registra dos veces")
    orden: str | None = Field(default=None, description="Código del lote; si falta, se usa la orden en proceso")
    ts: datetime | None = None


@router.get("/orden-activa")
def orden_activa(db: Session = Depends(get_db)):
    """Orden en proceso con su receta de control. Si no hay, devuelve codigo = null."""
    o = orden_en_proceso(db)
    if o is None:
        return {"codigo": None}
    return {**orden_resumen(o), "receta_control": json.loads(o.receta_control)}


@router.post("/eventos")
def recibir_evento(ev: EventoEntrada, db: Session = Depends(get_db)):
    """Registra un dato de planta en el lote en proceso (o en el lote indicado)."""
    orden = None
    if ev.orden:
        orden = db.scalar(select(OrdenProduccion).where(OrdenProduccion.codigo == ev.orden))
        if orden is None:
            raise HTTPException(404, f"No existe el lote {ev.orden}")
    try:
        creado = procesar(db, ev.tipo, ev.datos, "nodered", ev.mensaje_id, orden, ev.ts)
    except (ErrorNegocio, KeyError, ValueError) as e:
        raise HTTPException(422, str(e)) from e
    db.commit()
    return {"registrado": creado is not None, "duplicado": creado is None}
