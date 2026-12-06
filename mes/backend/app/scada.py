"""Lectura de los datos que el SCADA (Node-RED) guarda en la base compartida.

El SCADA escribe en PostgreSQL las tablas `batches` (lotes del gemelo), `oee_samples`
(OEE cada 30 s), `alarms` y `tag_history` (señales del PLC y del robot); ver db/init.sql.
El MES solo las lee: así la pantalla «Planta en vivo» muestra lo mismo que el operador
ve en el SCADA. Con SQLite (desarrollo y pruebas) esas tablas no existen y la pantalla
lo indica.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from .db import get_db
from .deps import requiere

router = APIRouter(prefix="/api/scada", tags=["Planta en vivo (SCADA)"])

TABLAS = ("batches", "oee_samples", "alarms", "tag_history")
SEÑALES = {
    "on_maquina_bolsas": "Empacadora de bolsas encendida",
    "count_bolsas": "Bolsas producidas (contador del PLC)",
    "count_bolsas_final_banda": "Bolsas al final de la banda",
    "on_envasadora": "Llenadora de vasos encendida",
    "count_vasos": "Vasos producidos (contador del PLC)",
    "count_vasos_final_banda": "Vasos al final de la banda",
    "contador_cajas_finales": "Cajas completadas",
    "nEstado": "Estado del robot (0 reposo, 1 operando, 2 parado)",
    "nCiclos": "Ciclos del robot",
}
COMUNICACION_SEG = 60  # sin datos del gemelo en este tiempo = sin comunicación


def disponible(db: Session) -> bool:
    insp = inspect(db.get_bind())
    return all(insp.has_table(t) for t in TABLAS)


def _filas(db: Session, consulta: str, **params) -> list[dict]:
    return [dict(r._mapping) for r in db.execute(text(consulta), params)]


@router.get("/resumen")
def resumen(db: Session = Depends(get_db), _u=Depends(requiere("ver"))):
    if not disponible(db):
        return {"disponible": False,
                "motivo": "La base no tiene las tablas del SCADA (solo existen con el PostgreSQL compartido)."}
    lote = _filas(db, """SELECT id, recipe, route, started_at, ended_at, target_units, units_produced,
                                units_packaged, status
                         FROM batches ORDER BY started_at DESC NULLS LAST LIMIT 1""")
    lote = lote[0] if lote else None
    oee = _filas(db, """SELECT ts, availability, performance, quality, oee, rate_u_min
                        FROM oee_samples WHERE batch_id = :b ORDER BY ts""", b=lote["id"]) if lote else []
    alarmas_activas = _filas(db, """SELECT ts, code, severity, message, acked_at FROM alarms
                                    WHERE cleared_at IS NULL ORDER BY ts DESC LIMIT 30""")
    alarmas_recientes = _filas(db, """SELECT ts, code, severity, message, acked_at, cleared_at FROM alarms
                                      ORDER BY ts DESC LIMIT 15""")
    senales = _filas(db, """SELECT DISTINCT ON (tag) tag, value, ts FROM tag_history
                            WHERE tag = ANY(:t) ORDER BY tag, ts DESC""", t=list(SEÑALES))
    lotes = _filas(db, """SELECT id, recipe, route, started_at, ended_at, target_units, units_produced,
                                 units_packaged, status FROM batches
                          ORDER BY started_at DESC NULLS LAST LIMIT 10""")
    ultimo = max((s["ts"] for s in senales), default=None)
    ahora = datetime.now(timezone.utc)
    en_linea = bool(ultimo and (ahora - ultimo).total_seconds() < COMUNICACION_SEG)
    for s in senales:
        s["nombre"] = SEÑALES.get(s["tag"], s["tag"])
    return {
        "disponible": True,
        "en_linea": en_linea,
        "ultimo_dato": ultimo,
        "lote": lote,
        "oee": oee[-1] if oee else None,
        "oee_serie": oee[-240:],
        "alarmas_activas": alarmas_activas,
        "alarmas_recientes": alarmas_recientes,
        "senales": sorted(senales, key=lambda s: list(SEÑALES).index(s["tag"])),
        "lotes": lotes,
    }
