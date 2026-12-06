"""API que consume el frontend web. Usa la cookie de sesión y permisos por rol."""
import csv
import io
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import serializar as ser
from . import servicios as s
from .config import get_settings
from .db import get_db
from .deps import requiere, usuario_actual
from .models import (
    Auditoria,
    Cliente,
    Instrumento,
    LoteMaterial,
    Material,
    OrdenProduccion,
    Parada,
    Pedido,
    PedidoLinea,
    Proveedor,
    RecetaMaestra,
    Referencia,
    Usuario,
)
from .seguridad import PERMISOS, ROLES, puede, verificar_clave

router = APIRouter(prefix="/api")


def _obtener(db: Session, modelo, id_):
    obj = db.get(modelo, id_)
    if obj is None:
        raise HTTPException(404, "No encontrado")
    return obj


def _orden(db: Session, codigo: str) -> OrdenProduccion:
    o = db.scalar(select(OrdenProduccion).where(OrdenProduccion.codigo == codigo))
    if o is None:
        raise HTTPException(404, f"No existe el lote {codigo}")
    return o


# ---------------------------------------------------------------- Sesión


class Credenciales(BaseModel):
    usuario: str
    clave: str = ""  # no se usa con acceso libre (demostración)


@router.get("/auth/modo", tags=["Sesión"])
def modo(db: Session = Depends(get_db)):
    """Cómo se entra: con acceso libre (demostración) la pantalla de inicio lista los usuarios."""
    libre = get_settings().acceso_libre
    usuarios = [{"usuario": u.usuario, "nombre": u.nombre, "rol_nombre": ROLES.get(u.rol, u.rol)}
                for u in db.scalars(select(Usuario).where(Usuario.activo).order_by(Usuario.id))] if libre else []
    return {"acceso_libre": libre, "usuarios": usuarios}


@router.post("/auth/login", tags=["Sesión"])
def login(c: Credenciales, request: Request, db: Session = Depends(get_db)):
    u = db.scalar(select(Usuario).where(Usuario.usuario == c.usuario.strip().lower()))
    libre = get_settings().acceso_libre
    if u is None or not u.activo or (not libre and not verificar_clave(c.clave, u.hash_clave)):
        raise HTTPException(401, "Usuario o contraseña incorrectos")
    request.session.clear()
    request.session["uid"] = u.id
    return yo(u)


@router.post("/auth/logout", tags=["Sesión"])
def logout(request: Request):
    request.session.clear()
    return {"ok": True}


@router.get("/auth/yo", tags=["Sesión"])
def yo(u: Usuario = Depends(usuario_actual)):
    return {"usuario": u.usuario, "nombre": u.nombre, "rol": u.rol, "rol_nombre": ROLES.get(u.rol, u.rol),
            "permisos": sorted(p for p in PERMISOS if puede(u.rol, p))}


# ---------------------------------------------------------------- Tablero


@router.get("/tablero", tags=["Tablero"])
def tablero(db: Session = Depends(get_db), _u=Depends(requiere("ver"))):
    hoy = date.today()
    recientes = db.scalars(select(OrdenProduccion).where(OrdenProduccion.unidades_llenadas > 0)
                           .order_by(OrdenProduccion.fecha.desc(), OrdenProduccion.secuencia.desc()).limit(10)).all()
    ind = s.indicadores(db)
    valor = {f["clave"]: f["valor"] for f in ind["filas"]}
    por_vencer = db.scalars(select(LoteMaterial).where(
        LoteMaterial.cantidad_disponible > 0, LoteMaterial.estado == "aprobado",
        LoteMaterial.vencimiento <= hoy + timedelta(days=7)).order_by(LoteMaterial.vencimiento)).all()
    activa = s.orden_en_proceso(db)
    return {
        "hoy": hoy,
        "orden_en_proceso": ser.orden_resumen(activa) if activa else None,
        "programa_hoy": [ser.orden_resumen(o) for o in db.scalars(
            select(OrdenProduccion).where(OrdenProduccion.fecha == hoy).order_by(OrdenProduccion.secuencia))],
        "ultimos_lotes": [ser.orden_resumen(o) for o in recientes],
        "unidades_conformes": ind["unidades_conformes"],
        "no_conforme": valor["no_conforme"],
        "oee_promedio": valor["oee"],
        "indicadores": ind,
        "instrumentos_vencidos": [ser.instrumento(i) for i in db.scalars(
            select(Instrumento).where(Instrumento.vence <= hoy + timedelta(days=15)).order_by(Instrumento.vence))],
        "lotes_por_liberar": db.scalar(select(func.count(OrdenProduccion.id)).where(
            OrdenProduccion.estado.in_(["envasado", "retenido"]))),
        "pedidos_abiertos": db.scalar(select(func.count(Pedido.id)).where(Pedido.estado == "abierto")),
        "lotes_por_vencer": [ser.lote(l) for l in por_vencer],
        "faltantes": [f for f in s.requerimiento_materiales(db) if f["comprar"] > 0],
    }


# ---------------------------------------------------------------- Catálogos


@router.get("/catalogos", tags=["Catálogos"])
def catalogos(db: Session = Depends(get_db), _u=Depends(requiere("ver"))):
    return {
        "referencias": [{"id": r.id, "codigo": r.codigo, "nombre": r.nombre, "precio": r.precio,
                         "unidades_por_lote": r.unidades_por_lote, "velocidad_nominal": r.velocidad_nominal,
                         "maquina": r.maquina, "numero_receta_plc": r.numero_receta_plc}
                        for r in db.scalars(select(Referencia).order_by(Referencia.codigo))],
        "materiales": [{"id": m.id, "codigo": m.codigo, "nombre": m.nombre, "categoria": m.categoria,
                        "unidad": m.unidad, "costo_unitario": m.costo_unitario, "vida_util_dias": m.vida_util_dias}
                       for m in db.scalars(select(Material).order_by(Material.categoria, Material.nombre))],
        "proveedores": [{"id": p.id, "nombre": p.nombre, "tipo": p.tipo} for p in db.scalars(select(Proveedor))],
        "clientes": [{"id": c.id, "nombre": c.nombre, "ciudad": c.ciudad} for c in db.scalars(select(Cliente))],
        "causas_parada": [{"codigo": k, "nombre": v} for k, v in s.CAUSAS_PARADA.items()],
        "causas_rechazo": [{"codigo": k, "nombre": v} for k, v in s.CAUSAS_RECHAZO.items()],
        "fases": [{"codigo": k, "nombre": v} for k, v in s.FASES.items()],
    }


# ---------------------------------------------------------------- Recetas


@router.get("/recetas", tags=["Recetas"])
def listar_recetas(db: Session = Depends(get_db), _u=Depends(requiere("ver"))):
    q = select(RecetaMaestra).join(RecetaMaestra.referencia).order_by(Referencia.codigo, RecetaMaestra.version.desc())
    return [ser.receta(r) for r in db.scalars(q)]


@router.get("/recetas/{rid}", tags=["Recetas"])
def ver_receta(rid: int, db: Session = Depends(get_db), _u=Depends(requiere("ver"))):
    return ser.receta(_obtener(db, RecetaMaestra, rid))


class Motivo(BaseModel):
    motivo: str = ""


@router.post("/recetas/{rid}/nueva-version", tags=["Recetas"])
def nueva_version(rid: int, m: Motivo, db: Session = Depends(get_db), u=Depends(requiere("recetas_editar"))):
    copia = s.nueva_version(db, _obtener(db, RecetaMaestra, rid), u.usuario, m.motivo)
    db.commit()
    return ser.receta(copia)


class CambiosReceta(BaseModel):
    notas: str | None = None
    ingredientes: dict[int, float] = Field(default_factory=dict, description="id de ingrediente -> cantidad")
    parametros: dict[int, str] = Field(default_factory=dict, description="id de parámetro -> valor")


@router.put("/recetas/{rid}", tags=["Recetas"])
def editar_receta(rid: int, c: CambiosReceta, db: Session = Depends(get_db), u=Depends(requiere("recetas_editar"))):
    r = _obtener(db, RecetaMaestra, rid)
    if r.estado != "en_elaboracion":
        raise s.ErrorNegocio("Solo se edita una receta en elaboración; cree una versión nueva.")
    for i in r.ingredientes:
        if i.id in c.ingredientes and c.ingredientes[i.id] != i.cantidad:
            s.auditar(db, u.usuario, "receta", r.id, f"ingrediente {i.material.codigo}", i.cantidad, c.ingredientes[i.id])
            i.cantidad = c.ingredientes[i.id]
    for p in r.parametros:
        if p.id in c.parametros and c.parametros[p.id] != p.valor:
            s.auditar(db, u.usuario, "receta", r.id, f"parámetro {p.nombre}", p.valor, c.parametros[p.id])
            p.valor = c.parametros[p.id]
    if c.notas is not None:
        r.notas = c.notas
    db.commit()
    return ser.receta(r)


class AccionReceta(BaseModel):
    motivo: str = ""
    clave: str = Field(default="", description="Firma electrónica: contraseña del usuario que aprueba")


PERMISO_RECETA = {"enviar_revision": "recetas_editar", "devolver": "recetas_aprobar", "aprobar": "recetas_aprobar",
                  "liberar": "recetas_liberar"}


@router.post("/recetas/{rid}/{accion}", tags=["Recetas"])
def accion_receta(rid: int, accion: str, a: AccionReceta, db: Session = Depends(get_db),
                  u=Depends(usuario_actual)):
    if accion not in PERMISO_RECETA:
        raise HTTPException(404, "Acción desconocida")
    if not puede(u.rol, PERMISO_RECETA[accion]):
        raise HTTPException(403, "Su rol no tiene permiso para esta acción")
    if accion == "aprobar" and not get_settings().acceso_libre and not verificar_clave(a.clave, u.hash_clave):
        raise HTTPException(422, "Firma electrónica inválida: la contraseña no coincide.")
    r = _obtener(db, RecetaMaestra, rid)
    s.cambiar_estado_receta(db, r, accion, u.usuario, a.motivo)
    db.commit()
    return ser.receta(r)


# ---------------------------------------------------------------- Órdenes y registro de lote


@router.get("/ordenes", tags=["Órdenes"])
def listar_ordenes(estado: str | None = None, db: Session = Depends(get_db), _u=Depends(requiere("ver"))):
    q = select(OrdenProduccion).order_by(OrdenProduccion.fecha.desc(), OrdenProduccion.secuencia.desc())
    if estado:
        q = q.where(OrdenProduccion.estado == estado)
    return [ser.orden_resumen(o) for o in db.scalars(q.limit(200))]


class NuevaOrden(BaseModel):
    referencia: str
    fecha: date
    secuencia: int = Field(ge=1, le=2)
    litros_leche: float = 550


@router.post("/ordenes", tags=["Órdenes"])
def crear_orden(n: NuevaOrden, db: Session = Depends(get_db), u=Depends(requiere("ordenes_programar"))):
    ref = db.scalar(select(Referencia).where(Referencia.codigo == n.referencia))
    if ref is None:
        raise HTTPException(404, "Referencia desconocida")
    o = s.crear_orden(db, ref, n.fecha, n.secuencia, n.litros_leche, u.usuario)
    db.commit()
    return ser.orden_detalle(o)


@router.get("/ordenes/{codigo}", tags=["Órdenes"])
def ver_orden(codigo: str, db: Session = Depends(get_db), _u=Depends(requiere("ver"))):
    o = _orden(db, codigo)
    return {**ser.orden_detalle(o), "faltantes": s.faltantes(db, o) if not o.consumos else [],
            "criterios": [{"criterio": c, "cumple": ok, "detalle": d} for c, ok, d in s.criterios_liberacion(o)],
            "genealogia": s.genealogia(db, o)}


ACCIONES_ORDEN = {"liberar_orden": "ordenes_programar", "iniciar": "ordenes_operar",
                  "terminar_envasado": "ordenes_operar"}


@router.post("/ordenes/{codigo}/acciones/{accion}", tags=["Órdenes"])
def accion_orden(codigo: str, accion: str, db: Session = Depends(get_db), u=Depends(usuario_actual)):
    o = _orden(db, codigo)
    if accion == "consumir":
        if not puede(u.rol, "ordenes_operar"):
            raise HTTPException(403, "Su rol no puede registrar consumos")
        s.consumir_insumos(db, o, u.usuario)
    elif accion in ACCIONES_ORDEN:
        if not puede(u.rol, ACCIONES_ORDEN[accion]):
            raise HTTPException(403, "Su rol no tiene permiso para esta acción")
        if accion == "iniciar" and s.orden_en_proceso(db) is not None:
            raise s.ErrorNegocio("Ya hay un lote en proceso; termine su envasado antes de iniciar otro.")
        s.cambiar_estado(db, o, accion, u.usuario)
    else:
        raise HTTPException(404, "Acción desconocida")
    db.commit()
    return ser.orden_detalle(o)


class Medicion(BaseModel):
    nombre: str
    valor: float


@router.post("/ordenes/{codigo}/mediciones", tags=["Órdenes"])
def registrar_medicion(codigo: str, m: Medicion, db: Session = Depends(get_db), u=Depends(requiere("lote_medir"))):
    o = _orden(db, codigo)
    antes = getattr(o, s.CAMPOS_MEDICION.get(m.nombre, "id"), None)
    s.aplicar_medicion(o, m.nombre, m.valor)
    s.registrar_evento(db, o, "usuario", "medicion", {"nombre": m.nombre, "valor": m.valor, "usuario": u.usuario})
    s.auditar(db, u.usuario, "orden", o.codigo, f"medición {m.nombre}", antes, m.valor)
    db.commit()
    return ser.orden_detalle(o)


class ParadaNueva(BaseModel):
    minutos: float = Field(gt=0)
    causa: str
    comentario: str = ""


@router.post("/ordenes/{codigo}/paradas", tags=["Órdenes"])
def registrar_parada(codigo: str, p: ParadaNueva, db: Session = Depends(get_db), u=Depends(requiere("ordenes_operar"))):
    o = _orden(db, codigo)
    if o.estado not in ("en_proceso", "envasado"):
        raise s.ErrorNegocio("Solo se registran paradas de un lote en proceso o recién envasado.")
    s.registrar_parada(db, o, p.minutos, p.causa, p.comentario, u.usuario)
    db.commit()
    return ser.orden_detalle(o)


class Clasificacion(BaseModel):
    causa: str
    comentario: str = ""


@router.put("/paradas/{pid}", tags=["Órdenes"])
def clasificar_parada(pid: int, c: Clasificacion, db: Session = Depends(get_db), u=Depends(requiere("ordenes_operar"))):
    p = _obtener(db, Parada, pid)
    s.clasificar_parada(db, p, c.causa, c.comentario, u.usuario)
    db.commit()
    return ser.orden_detalle(p.orden)


class Decision(BaseModel):
    motivo: str = ""


@router.post("/ordenes/{codigo}/liberar-lote", tags=["Calidad"])
def liberar(codigo: str, db: Session = Depends(get_db), u=Depends(requiere("lote_liberar"))):
    o = _orden(db, codigo)
    s.liberar_lote(db, o, u.usuario)
    db.commit()
    return ser.orden_detalle(o)


@router.post("/ordenes/{codigo}/retener", tags=["Calidad"])
def retener(codigo: str, d: Decision, db: Session = Depends(get_db), u=Depends(requiere("lote_liberar"))):
    o = _orden(db, codigo)
    s.retener_lote(db, o, u.usuario, d.motivo)
    db.commit()
    return ser.orden_detalle(o)


# ---------------------------------------------------------------- Inventario y compras


@router.get("/inventario", tags=["Inventario"])
def inventario(categoria: str | None = None, todos: bool = False, db: Session = Depends(get_db),
               _u=Depends(requiere("ver"))):
    q = select(LoteMaterial).join(LoteMaterial.material).order_by(Material.categoria, Material.nombre,
                                                                    LoteMaterial.vencimiento)
    if not todos:
        q = q.where(LoteMaterial.cantidad_disponible > 0)
    if categoria:
        q = q.where(Material.categoria == categoria)
    return [ser.lote(l) for l in db.scalars(q)]


class Recepcion(BaseModel):
    material: str
    cantidad: float = Field(gt=0)
    vencimiento: date | None = None
    proveedor_id: int | None = None


@router.post("/inventario/recepciones", tags=["Inventario"])
def recibir(r: Recepcion, db: Session = Depends(get_db), u=Depends(requiere("inventario_recibir"))):
    m = db.scalar(select(Material).where(Material.codigo == r.material))
    if m is None or m.categoria == "producto":
        raise HTTPException(404, "Material desconocido")
    venc = r.vencimiento or date.today() + timedelta(days=m.vida_util_dias)
    lote = s.recibir_lote(db, m, r.cantidad, venc, r.proveedor_id, u.usuario)
    db.commit()
    return ser.lote(lote)


@router.get("/compras/requerimiento", tags=["Inventario"])
def requerimiento(db: Session = Depends(get_db), _u=Depends(requiere("ver"))):
    return s.requerimiento_materiales(db)


# ---------------------------------------------------------------- Pedidos y despacho


@router.get("/pedidos", tags=["Pedidos"])
def listar_pedidos(db: Session = Depends(get_db), _u=Depends(requiere("ver"))):
    return [ser.pedido(p) for p in db.scalars(select(Pedido).order_by(Pedido.fecha.desc(), Pedido.id.desc()))]


class LineaNueva(BaseModel):
    referencia: str
    cantidad: int = Field(gt=0)


class PedidoNuevo(BaseModel):
    cliente_id: int
    fecha_entrega: date
    lineas: list[LineaNueva] = Field(min_length=1)


@router.post("/pedidos", tags=["Pedidos"])
def crear_pedido(p: PedidoNuevo, db: Session = Depends(get_db), u=Depends(requiere("pedidos"))):
    _obtener(db, Cliente, p.cliente_id)
    n = (db.scalar(select(func.count(Pedido.id))) or 0) + 1
    pedido = Pedido(codigo=f"PED-{n:04d}", cliente_id=p.cliente_id, fecha=date.today(), fecha_entrega=p.fecha_entrega)
    for li in p.lineas:
        ref = db.scalar(select(Referencia).where(Referencia.codigo == li.referencia))
        if ref is None:
            raise HTTPException(404, f"Referencia desconocida: {li.referencia}")
        pedido.lineas.append(PedidoLinea(referencia=ref, cantidad=li.cantidad))
    db.add(pedido)
    db.flush()
    s.auditar(db, u.usuario, "pedido", pedido.codigo, "crear")
    db.commit()
    return ser.pedido(pedido)


@router.post("/pedidos/{pid}/despachar", tags=["Pedidos"])
def despachar(pid: int, db: Session = Depends(get_db), u=Depends(requiere("pedidos"))):
    p = _obtener(db, Pedido, pid)
    s.despachar_pedido(db, p, u.usuario)
    db.commit()
    return ser.pedido(p)


@router.get("/pedidos/exportar.csv", tags=["Pedidos"])
def exportar(db: Session = Depends(get_db), _u=Depends(requiere("pedidos"))):
    """Pedidos despachados para el facturador electrónico de la planta (la plataforma no factura)."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["pedido", "fecha", "cliente", "nit", "referencia", "cantidad", "precio_unitario", "valor", "lotes"])
    for p in db.scalars(select(Pedido).where(Pedido.estado == "despachado")):
        for li in p.lineas:
            lotes = ",".join(d.lote.codigo for d in li.despachos)
            w.writerow([p.codigo, p.fecha, p.cliente.nombre, p.cliente.nit, li.referencia.codigo, li.despachada,
                        li.referencia.precio, li.despachada * li.referencia.precio, lotes])
    nombre = f"pedidos_despachados_{datetime.now():%Y%m%d}.csv"
    return StreamingResponse(iter(["﻿" + buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f"attachment; filename={nombre}"})


# ---------------------------------------------------------------- Auditoría


# ---------------------------------------------------------------- Instrumentos


@router.get("/instrumentos", tags=["Calidad"])
def instrumentos(db: Session = Depends(get_db), _u=Depends(requiere("ver"))):
    return [ser.instrumento(i) for i in db.scalars(select(Instrumento).order_by(Instrumento.vence))]


class Verificacion(BaseModel):
    fecha: date = Field(default_factory=date.today)


@router.post("/instrumentos/{iid}/verificacion", tags=["Calidad"])
def verificar(iid: int, v: Verificacion, db: Session = Depends(get_db), u=Depends(requiere("instrumentos_calibrar"))):
    i = _obtener(db, Instrumento, iid)
    s.verificar_instrumento(db, i, v.fecha, u.usuario)
    db.commit()
    return ser.instrumento(i)


@router.get("/auditoria", tags=["Auditoría"])
def auditoria(db: Session = Depends(get_db), _u=Depends(requiere("auditoria"))):
    return [{"ts": a.ts, "usuario": a.usuario, "entidad": a.entidad, "entidad_id": a.entidad_id,
             "accion": a.accion, "antes": a.antes, "despues": a.despues, "motivo": a.motivo}
            for a in db.scalars(select(Auditoria).order_by(Auditoria.id.desc()).limit(300))]
