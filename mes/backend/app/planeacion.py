"""Plan semanal de producción y compras (ERP).

El plan sigue el ciclo de programación de 10 lotes del documento «Recetas y lotes»
(sección 7.5): cinco días de producción que se repiten. Como la planta trabaja de lunes
a sábado, el plan de una semana toma los 12 lotes siguientes del ciclo.
"""
import math
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Material, OrdenCompra, OrdenCompraLinea, OrdenProduccion, Proveedor, Referencia
from .servicios import ErrorNegocio, auditar, crear_orden, recibir_lote, requerimiento_materiales

# Día del ciclo -> (referencia del lote 1, referencia del lote 2)
CICLO = [("YB-200", "YB-200"), ("YV-150", "YB-200"), ("YB-200", "YV-300"), ("YV-150", "YB-200"),
         ("YV-300", "YV-150")]
DOMINGO = 6


def siguiente_dia_ciclo(db: Session) -> int:
    """Día del ciclo (1 a 5) que sigue a lo último programado, deducido de los días completos más recientes."""
    dias: dict[date, dict[int, str]] = {}
    for o in db.scalars(select(OrdenProduccion).order_by(OrdenProduccion.fecha.desc()).limit(20)):
        dias.setdefault(o.fecha, {})[o.secuencia] = o.referencia.codigo
    pares = [(d[1], d[2]) for _, d in sorted(dias.items()) if 1 in d and 2 in d]
    for k in range(min(len(pares), 5), 0, -1):
        ultimos = pares[-k:]
        candidatos = [i for i in range(5) if all(CICLO[(i + j) % 5] == p for j, p in enumerate(ultimos))]
        if len(candidatos) == 1:
            return (candidatos[0] + k) % 5 + 1
    return 1


def propuesta(db: Session, desde: date, dia_ciclo: int, lotes: int = 12) -> list[dict]:
    if not 1 <= dia_ciclo <= 5:
        raise ErrorNegocio("El día del ciclo va de 1 a 5.")
    if not 1 <= lotes <= 24:
        raise ErrorNegocio("El plan tiene entre 1 y 24 lotes.")
    filas, fecha, dia = [], desde, dia_ciclo - 1
    while len(filas) < lotes:
        if fecha.weekday() != DOMINGO:
            for secuencia in (1, 2):
                if len(filas) == lotes:
                    break
                existente = db.scalar(select(OrdenProduccion).where(OrdenProduccion.fecha == fecha,
                                                                    OrdenProduccion.secuencia == secuencia))
                filas.append({"fecha": fecha, "secuencia": secuencia, "referencia": CICLO[dia][secuencia - 1],
                              "dia_ciclo": dia + 1, "existente": existente.codigo if existente else None})
            dia = (dia + 1) % 5
        fecha += timedelta(days=1)
    return filas


def crear_plan(db: Session, desde: date, dia_ciclo: int, lotes: int, litros: float, usuario: str) -> list:
    """Crea las órdenes del plan que no existan todavía; las existentes se respetan."""
    creadas = []
    for f in propuesta(db, desde, dia_ciclo, lotes):
        if f["existente"]:
            continue
        ref = db.scalar(select(Referencia).where(Referencia.codigo == f["referencia"]))
        creadas.append(crear_orden(db, ref, f["fecha"], f["secuencia"], litros, usuario))
    if not creadas:
        raise ErrorNegocio("Todos los lotes de ese plan ya están programados.")
    auditar(db, usuario, "plan", f"{desde}", "crear_plan", despues=f"{len(creadas)} órdenes desde el día {dia_ciclo} del ciclo")
    return creadas


# ---------------------------------------------------------------- Compras

# Categoría del material -> tipo de proveedor. La leche no se compra por orden de compra:
# llega cada mañana y se recibe por cantina.
TIPO_PROVEEDOR = {"insumo": "insumos", "envase": "envase"}


def generar_ordenes_compra(db: Session, usuario: str, entrega: date | None = None) -> list[OrdenCompra]:
    """Una orden de compra por proveedor con lo que falta para las órdenes programadas."""
    entrega = entrega or date.today() + timedelta(days=2)
    por_proveedor: dict[int, list] = {}
    for fila in requerimiento_materiales(db):
        if fila["comprar"] <= 0:
            continue
        m = db.scalar(select(Material).where(Material.codigo == fila["codigo"]))
        tipo = TIPO_PROVEEDOR.get(m.categoria)
        if tipo is None:
            continue
        prov = db.scalar(select(Proveedor).where(Proveedor.tipo == tipo).order_by(Proveedor.id))
        if prov is None:
            raise ErrorNegocio(f"No hay proveedor de {tipo} registrado.")
        # Unidades enteras; kilos redondeados hacia arriba a 0,1.
        cantidad = math.ceil(fila["comprar"]) if m.unidad == "und" else math.ceil(fila["comprar"] * 10) / 10
        por_proveedor.setdefault(prov.id, []).append((m, cantidad))
    if not por_proveedor:
        raise ErrorNegocio("El inventario y las compras abiertas cubren todo lo programado.")
    n = db.scalar(select(func.count(OrdenCompra.id))) or 0
    ordenes = []
    for prov_id, lineas in por_proveedor.items():
        n += 1
        oc = OrdenCompra(codigo=f"OC-{n:04d}", proveedor_id=prov_id, fecha=date.today(), fecha_entrega=entrega,
                         creada_por=usuario)
        oc.lineas = [OrdenCompraLinea(material=m, cantidad=c, costo_unitario=m.costo_unitario) for m, c in lineas]
        db.add(oc)
        ordenes.append(oc)
        auditar(db, usuario, "orden_compra", oc.codigo, "crear", despues=f"{len(lineas)} líneas")
    db.flush()
    return ordenes


def recibir_orden_compra(db: Session, oc: OrdenCompra, usuario: str) -> None:
    if oc.estado != "abierta":
        raise ErrorNegocio(f"La orden de compra está {oc.estado}.")
    for linea in oc.lineas:
        venc = date.today() + timedelta(days=linea.material.vida_util_dias)
        linea.lote = recibir_lote(db, linea.material, linea.cantidad, venc, oc.proveedor_id, usuario,
                                  codigo=f"{linea.material.codigo}-{oc.codigo}")
    oc.estado = "recibida"
    auditar(db, usuario, "orden_compra", oc.codigo, "recibir", "abierta", "recibida")


def anular_orden_compra(db: Session, oc: OrdenCompra, usuario: str, motivo: str) -> None:
    if oc.estado != "abierta":
        raise ErrorNegocio("Solo se anula una orden de compra abierta.")
    if not motivo.strip():
        raise ErrorNegocio("Anular una orden de compra exige el motivo.")
    oc.estado = "anulada"
    auditar(db, usuario, "orden_compra", oc.codigo, "anular", "abierta", "anulada", motivo)


def resumen_oc(oc: OrdenCompra) -> dict:
    return {
        "id": oc.id, "codigo": oc.codigo, "proveedor": oc.proveedor.nombre, "fecha": oc.fecha,
        "fecha_entrega": oc.fecha_entrega, "estado": oc.estado, "creada_por": oc.creada_por,
        "valor": sum(l.cantidad * l.costo_unitario for l in oc.lineas),
        "lineas": [{"material": l.material.codigo, "nombre": l.material.nombre, "unidad": l.material.unidad,
                    "cantidad": l.cantidad, "costo_unitario": l.costo_unitario,
                    "lote": l.lote.codigo if l.lote else None} for l in oc.lineas],
    }
