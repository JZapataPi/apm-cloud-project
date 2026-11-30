"""Procesa los mensajes de planta que llegan por MQTT o por la API REST.

Los dos caminos usan la misma función, de modo que el registro del lote no
depende de cómo llegó el dato. Cada mensaje puede traer un identificador único
(mensaje_id): si el nodo de borde lo reenvía después de una caída de internet,
se registra una sola vez.
"""
import json
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import EventoLote, OrdenProduccion
from .servicios import ErrorNegocio, aplicar_medicion, orden_en_proceso, registrar_evento

TIPOS = {"conteo_llenadas", "conteo_buenas", "empaques", "maquina", "medicion", "fase", "alarma"}


def tipo_envase(codigo_referencia: str) -> str:
    """YB-200 se envasa en bolsas; YV-150 y YV-300, en vasos."""
    return "bolsas" if codigo_referencia.startswith("YB") else "vasos"


def a_numero(valor) -> float:
    if isinstance(valor, bool):
        return float(valor)
    return float(str(valor).strip().replace(",", "."))


def a_booleano(valor) -> bool:
    if isinstance(valor, bool):
        return valor
    return str(valor).strip().lower() in ("1", "true", "on", "si", "sí", "encendida")


def _ultimo_estado_maquina(db: Session, orden: OrdenProduccion) -> EventoLote | None:
    return db.scalar(select(EventoLote).where(EventoLote.orden_id == orden.id, EventoLote.tipo == "maquina")
                     .order_by(EventoLote.ts.desc(), EventoLote.id.desc()))


def procesar(db: Session, tipo: str, datos: dict, origen: str, mensaje_id: str | None = None,
             orden: OrdenProduccion | None = None, ts: datetime | None = None) -> EventoLote | None:
    """Aplica un mensaje de planta a la orden en proceso y lo guarda en su registro de lote.

    Devuelve el evento creado, o None si el mensaje era un duplicado.
    """
    if tipo not in TIPOS:
        raise ErrorNegocio(f"Tipo de mensaje desconocido: {tipo}.")
    if mensaje_id and db.scalar(select(EventoLote).where(EventoLote.mensaje_id == mensaje_id)):
        return None
    orden = orden or orden_en_proceso(db)
    ts = ts or datetime.now()

    # Un conteo de la empacadora de bolsas no aplica a un lote de vasos, y viceversa:
    # se guarda en el registro, pero no cambia la orden.
    envase = datos.get("envase")
    aplica = orden is not None and not (envase and envase != tipo_envase(orden.referencia.codigo))

    if aplica:
        if tipo == "conteo_llenadas":
            orden.unidades_llenadas = int(a_numero(datos["valor"]))
        elif tipo == "conteo_buenas":
            orden.unidades_buenas = int(a_numero(datos["valor"]))
        elif tipo == "empaques":
            orden.empaques = int(a_numero(datos["valor"]))
        elif tipo == "maquina":
            encendida = a_booleano(datos["encendida"])
            previo = _ultimo_estado_maquina(db, orden)
            if encendida and orden.envasado_inicio is None:
                orden.envasado_inicio = ts
            elif encendida and previo is not None and not json.loads(previo.detalle).get("encendida", True):
                # La máquina vuelve a arrancar: el tiempo apagada cuenta como parada.
                orden.minutos_parada += max((ts - previo.ts).total_seconds() / 60.0, 0.0)
            datos = {"encendida": encendida}
        elif tipo == "medicion":
            aplicar_medicion(orden, datos["nombre"], a_numero(datos["valor"]))

    ev = registrar_evento(db, orden if aplica else None, origen, tipo, datos, mensaje_id)
    if ev is not None:
        ev.ts = ts
    return ev
