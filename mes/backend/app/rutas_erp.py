"""API web de rechazos, fases, recepción de leche, plan semanal, compras y reportes."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import planeacion, recepcion, reportes
from . import serializar as ser
from . import servicios as s
from .db import get_db
from .deps import requiere
from .models import OrdenCompra, OrdenProduccion, Proveedor, RecepcionLeche, Referencia
from .rutas import _obtener, _orden

router = APIRouter(prefix="/api")


# ---------------------------------------------------------------- Rechazos y fases del lote


class RechazoNuevo(BaseModel):
    causa: str
    cantidad: int = Field(gt=0)


@router.post("/ordenes/{codigo}/rechazos", tags=["Órdenes"])
def registrar_rechazo(codigo: str, r: RechazoNuevo, db: Session = Depends(get_db), u=Depends(requiere("lote_medir"))):
    o = _orden(db, codigo)
    s.registrar_rechazo(db, o, r.causa, r.cantidad, "usuario", u.usuario)
    db.commit()
    return ser.orden_detalle(o)


class FaseNueva(BaseModel):
    fase: str


@router.post("/ordenes/{codigo}/fases", tags=["Órdenes"])
def registrar_fase(codigo: str, f: FaseNueva, db: Session = Depends(get_db), u=Depends(requiere("ordenes_operar"))):
    o = _orden(db, codigo)
    s.registrar_fase(db, o, f.fase, "usuario", u.usuario)
    s.registrar_evento(db, o, "usuario", "fase", {"nombre": f.fase, "usuario": u.usuario})
    db.commit()
    return ser.orden_detalle(o)


# ---------------------------------------------------------------- Recepción de leche


@router.get("/leche/recepciones", tags=["Recepción de leche"])
def recepciones(db: Session = Depends(get_db), _u=Depends(requiere("ver"))):
    filas = db.scalars(select(RecepcionLeche).order_by(RecepcionLeche.fecha.desc()).limit(30))
    return {"limites": {k: {"min": lo, "max": hi, "unidad": un} for k, (lo, hi, un) in recepcion.LIMITES.items()},
            "tanques": recepcion.TANQUES, "recepciones": [recepcion.resumen(r) for r in filas]}


class CantinaEntrada(BaseModel):
    numero: int | None = None
    litros: float = 40.0
    acidez: float
    densidad: float
    grasa: float
    solidos_totales: float
    ph: float | None = None
    alcohol_negativo: bool = True
    antibioticos_negativo: bool = True


class RecepcionEntrada(BaseModel):
    proveedor_id: int
    tanque: str
    cantinas: list[CantinaEntrada]


@router.post("/leche/recepciones", tags=["Recepción de leche"])
def recibir_leche(r: RecepcionEntrada, db: Session = Depends(get_db), u=Depends(requiere("inventario_recibir"))):
    prov = _obtener(db, Proveedor, r.proveedor_id)
    rec = recepcion.recibir_leche(db, prov, r.tanque, [c.model_dump() for c in r.cantinas], u.usuario)
    db.commit()
    return recepcion.resumen(rec)


# ---------------------------------------------------------------- Plan semanal


@router.get("/plan/propuesta", tags=["Plan de producción"])
def propuesta(desde: date | None = None, dia_ciclo: int | None = None, lotes: int = 12,
              db: Session = Depends(get_db), _u=Depends(requiere("ver"))):
    desde = desde or date.today() + timedelta(days=1)
    dia = dia_ciclo or planeacion.siguiente_dia_ciclo(db)
    filas = planeacion.propuesta(db, desde, dia, lotes)
    unidades = {r.codigo: r.unidades_por_lote for r in db.scalars(select(Referencia))}
    for f in filas:
        f["unidades_plan"] = unidades[f["referencia"]]
    return {"desde": desde, "dia_ciclo": dia, "ciclo": planeacion.CICLO, "lotes": filas}


class PlanEntrada(BaseModel):
    desde: date
    dia_ciclo: int = Field(ge=1, le=5)
    lotes: int = Field(default=12, ge=1, le=24)
    litros_leche: float = 550


@router.post("/plan", tags=["Plan de producción"])
def crear_plan(p: PlanEntrada, db: Session = Depends(get_db), u=Depends(requiere("ordenes_programar"))):
    creadas = planeacion.crear_plan(db, p.desde, p.dia_ciclo, p.lotes, p.litros_leche, u.usuario)
    db.commit()
    return [ser.orden_resumen(o) for o in creadas]


# ---------------------------------------------------------------- Compras


@router.get("/compras/ordenes", tags=["Compras"])
def ordenes_compra(db: Session = Depends(get_db), _u=Depends(requiere("ver"))):
    return [planeacion.resumen_oc(oc) for oc in db.scalars(select(OrdenCompra).order_by(OrdenCompra.id.desc()))]


@router.post("/compras/ordenes/generar", tags=["Compras"])
def generar(db: Session = Depends(get_db), u=Depends(requiere("compras"))):
    ordenes = planeacion.generar_ordenes_compra(db, u.usuario)
    db.commit()
    return [planeacion.resumen_oc(oc) for oc in ordenes]


@router.post("/compras/ordenes/{oid}/recibir", tags=["Compras"])
def recibir(oid: int, db: Session = Depends(get_db), u=Depends(requiere("inventario_recibir"))):
    oc = _obtener(db, OrdenCompra, oid)
    planeacion.recibir_orden_compra(db, oc, u.usuario)
    db.commit()
    return planeacion.resumen_oc(oc)


class Anulacion(BaseModel):
    motivo: str


@router.post("/compras/ordenes/{oid}/anular", tags=["Compras"])
def anular(oid: int, a: Anulacion, db: Session = Depends(get_db), u=Depends(requiere("compras"))):
    oc = _obtener(db, OrdenCompra, oid)
    planeacion.anular_orden_compra(db, oc, u.usuario, a.motivo)
    db.commit()
    return planeacion.resumen_oc(oc)


# ---------------------------------------------------------------- Reportes


@router.get("/reportes/produccion", tags=["Reportes"])
def produccion(desde: date | None = None, hasta: date | None = None, db: Session = Depends(get_db),
               _u=Depends(requiere("ver"))):
    hasta = hasta or date.today()
    desde = desde or hasta.replace(day=1)
    if desde > hasta:
        raise s.ErrorNegocio("La fecha inicial es posterior a la final.")
    return {"desde": desde, "hasta": hasta, "turnos": reportes.por_turno(db, desde, hasta),
            "referencias": reportes.por_referencia(db, desde, hasta), "maquinas": reportes.por_maquina(db),
            "producto_terminado": reportes.producto_terminado(db),
            "en_proceso": [ser.orden_resumen(o) for o in db.scalars(
                select(OrdenProduccion).where(OrdenProduccion.estado == "en_proceso"))]}
