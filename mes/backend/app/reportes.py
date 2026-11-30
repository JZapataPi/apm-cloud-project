"""Reportes de producción para la gerencia y el jefe de producción.

- Producción por día y turno, con OEE y producto no conforme.
- Producción, ventas, costo de materiales y margen por referencia en un periodo.
- Horas de operación y paradas por máquina, para el mantenimiento preventivo.

Turnos: la jornada va de 7:00 a 19:00 en turnos escalonados de 7 h (Recetas y lotes, 7.4).
El envasado que empieza antes de las 12:00 (lote 2 del día anterior) se asigna al turno A,
7:00–14:00; el que empieza después (lote 1 del día), al turno B, 12:00–19:00.
"""
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Despacho, LoteMaterial, OrdenProduccion, Referencia
from .servicios import TERMINADOS, calcular_oee, costo_lote

TURNOS = {"A": "Turno A · 7:00–14:00", "B": "Turno B · 12:00–19:00"}


def turno(o: OrdenProduccion) -> str | None:
    if o.envasado_inicio is None:
        return None
    return "A" if o.envasado_inicio.time() < time(12, 0) else "B"


def _envasados(db: Session, desde: date, hasta: date) -> list[OrdenProduccion]:
    inicio, fin = datetime.combine(desde, time.min), datetime.combine(hasta + timedelta(days=1), time.min)
    return db.scalars(select(OrdenProduccion).where(
        OrdenProduccion.estado.in_(TERMINADOS), OrdenProduccion.envasado_inicio >= inicio,
        OrdenProduccion.envasado_inicio < fin).order_by(OrdenProduccion.envasado_inicio)).all()


def por_turno(db: Session, desde: date, hasta: date) -> list[dict]:
    grupos: dict[tuple, list] = {}
    for o in _envasados(db, desde, hasta):
        grupos.setdefault((o.envasado_inicio.date(), turno(o)), []).append(o)
    filas = []
    for (dia, t), ordenes in sorted(grupos.items()):
        llenadas = sum(o.unidades_llenadas for o in ordenes)
        buenas = sum(o.unidades_buenas for o in ordenes)
        oees = [x.oee for x in (calcular_oee(o) for o in ordenes) if x]
        filas.append({"fecha": dia, "turno": TURNOS[t], "lotes": [o.codigo for o in ordenes],
                      "llenadas": llenadas, "conformes": buenas,
                      "no_conforme": (llenadas - buenas) / llenadas if llenadas else None,
                      "oee": sum(oees) / len(oees) if oees else None})
    return filas


def por_referencia(db: Session, desde: date, hasta: date) -> list[dict]:
    """Producción, ventas y margen sobre materiales por referencia en el periodo."""
    filas = {}
    for ref in db.scalars(select(Referencia).order_by(Referencia.codigo)):
        filas[ref.codigo] = {"referencia": ref.codigo, "nombre": ref.nombre, "precio": ref.precio, "lotes": 0,
                             "conformes": 0, "costo_materiales": 0.0, "despachadas": 0, "ventas": 0.0,
                             "costo_despachado": 0.0}
    for o in _envasados(db, desde, hasta):
        f = filas[o.referencia.codigo]
        f["lotes"] += 1
        f["conformes"] += o.unidades_buenas
        costo = costo_lote(o)
        if costo:
            f["costo_materiales"] += costo["materiales"]
    inicio, fin = datetime.combine(desde, time.min), datetime.combine(hasta + timedelta(days=1), time.min)
    for d in db.scalars(select(Despacho).where(Despacho.ts >= inicio, Despacho.ts < fin)):
        ref = d.linea.referencia
        f = filas[ref.codigo]
        f["despachadas"] += d.cantidad
        f["ventas"] += d.cantidad * ref.precio
        lote = d.lote
        orden = lote.orden_id and db.get(OrdenProduccion, lote.orden_id)
        costo = costo_lote(orden) if orden else None
        if costo and costo["por_unidad"]:
            f["costo_despachado"] += d.cantidad * costo["por_unidad"]
    for f in filas.values():
        f["costo_unidad"] = f["costo_materiales"] / f["conformes"] if f["conformes"] else None
        f["margen_unidad"] = f["precio"] - f["costo_unidad"] if f["costo_unidad"] is not None else None
        f["margen_ventas"] = f["ventas"] - f["costo_despachado"] if f["despachadas"] else None
    return list(filas.values())


def por_maquina(db: Session, dias: int = 30) -> list[dict]:
    """Horas de envasado y paradas por máquina: base del mantenimiento preventivo."""
    desde = datetime.now() - timedelta(days=dias)
    filas: dict[str, dict] = {}
    for o in db.scalars(select(OrdenProduccion).where(OrdenProduccion.envasado_inicio.is_not(None))):
        maq = o.referencia.maquina
        f = filas.setdefault(maq, {"maquina": maq, "horas_total": 0.0, "horas_periodo": 0.0, "lotes": 0,
                                   "paradas": 0, "minutos_parada": 0.0})
        oee = calcular_oee(o)
        horas = oee.operando_min / 60 if oee else 0.0
        f["horas_total"] += horas
        if o.envasado_inicio >= desde:
            f["horas_periodo"] += horas
            f["lotes"] += 1
            f["paradas"] += sum(1 for p in o.paradas if p.minutos is not None)
            f["minutos_parada"] += o.minutos_parada
    for f in filas.values():
        f["mtbf_horas"] = f["horas_periodo"] / f["paradas"] if f["paradas"] else None
        f["mttr_min"] = f["minutos_parada"] / f["paradas"] if f["paradas"] else None
    return sorted(filas.values(), key=lambda f: f["maquina"])


def producto_terminado(db: Session) -> list[dict]:
    """Existencias de producto liberado por referencia."""
    filas = []
    for ref in db.scalars(select(Referencia).order_by(Referencia.codigo)):
        lotes = db.scalars(select(LoteMaterial).where(LoteMaterial.material_id == ref.material_id,
                                                      LoteMaterial.estado == "aprobado",
                                                      LoteMaterial.cantidad_disponible > 0)).all()
        filas.append({"referencia": ref.codigo, "unidades": sum(l.cantidad_disponible for l in lotes),
                      "lotes": len(lotes)})
    return filas
