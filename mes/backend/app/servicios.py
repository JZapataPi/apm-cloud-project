"""Reglas de negocio del MES y del ERP ligero.

Las funciones reciben una sesión de SQLAlchemy y no hacen commit: el que llama
decide cuándo confirmar, de modo que una operación y su auditoría quedan en la
misma transacción.
"""
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, object_session

from .models import (
    Auditoria,
    Consumo,
    Despacho,
    EventoLote,
    FaseLote,
    Instrumento,
    LoteMaterial,
    Material,
    OrdenCompra,
    OrdenCompraLinea,
    OrdenProduccion,
    Parada,
    Pedido,
    Rechazo,
    RecepcionLeche,
    RecetaIngrediente,
    RecetaMaestra,
    RecetaParametro,
    Referencia,
)

LITROS_MIN, LITROS_MAX = 480.0, 550.0
VIDA_UTIL_YOGUR_DIAS = 21

# Límites de liberación (documento de recetas y lotes, secciones 5.1, 8.1, 8.2 y 8.3)
TEMP_PASTEURIZACION_MIN = 85.0
SOSTENIMIENTO_MIN, SOSTENIMIENTO_MAX = 5.0, 10.0
PH_MIN, PH_MAX = 4.4, 4.6
ACIDEZ_MIN, ACIDEZ_MAX = 80.0, 90.0
TEMP_ENVASADO_MAX = 20.0
TEMP_ENFRIAMIENTO_4H_MAX = 15.0  # solo lote 2, que se enfría en el tanque durante la noche

# Causas de parada del envasado (pérdidas de disponibilidad del OEE).
CAUSAS_PARADA = {
    "sin_clasificar": "Sin clasificar",
    "falla_mecanica": "Falla mecánica o eléctrica",
    "falta_material": "Falta de envase o producto",
    "ajuste": "Ajuste de peso o sellado",
    "cambio_formato": "Cambio de referencia o formato",
    "limpieza": "Limpieza",
    "falta_personal": "Falta de personal",
    "otra": "Otra",
}

# Causas de rechazo de unidades (Recetas y lotes, 8.2 y 8.4).
CAUSAS_RECHAZO = {
    "peso_bajo": "Peso bajo (CK-401 / CK-402)",
    "peso_alto": "Peso alto (CK-401 / CK-402)",
    "sellado": "Sellado defectuoso o fuga",
    "tapa": "Tapa ausente o mal sellada (ZS-403)",
    "codigo": "Código o vencimiento ilegible",
    "otra": "Otra",
}

# Estados de fase del lote entre la liberación de la orden y el envasado (ISA-88; Recetas y lotes, 7.2).
FASES = {
    "leche_aprobada": "Leche aprobada",
    "base_preparada": "Base preparada",
    "pasteurizado": "Pasteurizado",
    "fermentado_conforme": "Fermentado conforme",
    "acondicionado": "Acondicionado",
}

# Operarios de la línea en el estado propuesto (herramientas/parametros.yaml).
OPERARIOS = 5

# Metas de los indicadores de gestión (documento de necesidades de información, sección 6,
# y herramientas/parametros.yaml: oee_meta).
METAS = {
    "oee": 0.82, "disponibilidad": 0.92, "rendimiento": 0.90, "calidad": 0.985,
    "no_conforme": 0.015, "cumplimiento_plan": 0.95, "liberados_primera": 0.98, "lotes_dia": 2,
    "tiempo_ciclo": 563, "unidades_operario": 1301,
}


class ErrorNegocio(Exception):
    """Regla de negocio incumplida; el mensaje se muestra al usuario."""


def auditar(db: Session, usuario: str, entidad: str, entidad_id, accion: str, antes="", despues="", motivo=""):
    db.add(Auditoria(usuario=usuario, entidad=entidad, entidad_id=str(entidad_id), accion=accion,
                     antes=str(antes), despues=str(despues), motivo=motivo))


# ---------------------------------------------------------------- Recetas


def receta_liberada(db: Session, referencia_id: int) -> RecetaMaestra | None:
    return db.scalar(select(RecetaMaestra).where(
        RecetaMaestra.referencia_id == referencia_id, RecetaMaestra.estado == "liberada"))


def nueva_version(db: Session, receta: RecetaMaestra, usuario: str, motivo: str) -> RecetaMaestra:
    """Copia una receta en una versión nueva, en elaboración. Todo cambio de fórmula exige el motivo."""
    if not motivo.strip():
        raise ErrorNegocio("Escriba el motivo del cambio de receta.")
    ultima = db.scalar(select(func.max(RecetaMaestra.version)).where(
        RecetaMaestra.referencia_id == receta.referencia_id)) or 0
    copia = RecetaMaestra(referencia_id=receta.referencia_id, version=ultima + 1, estado="en_elaboracion",
                          litros_base=receta.litros_base, notas=f"Versión {receta.version} modificada: {motivo}",
                          creada_por=usuario)
    copia.ingredientes = [RecetaIngrediente(material_id=i.material_id, cantidad=i.cantidad) for i in receta.ingredientes]
    copia.parametros = [RecetaParametro(orden=p.orden, fase=p.fase, nombre=p.nombre, valor=p.valor, unidad=p.unidad)
                        for p in receta.parametros]
    db.add(copia)
    db.flush()
    auditar(db, usuario, "receta", copia.id, "crear_version", despues=copia.nombre, motivo=motivo)
    return copia


# Ciclo de vida de la receta maestra: acción -> (estado de origen, estado de destino).
CICLO_RECETA = {
    "enviar_revision": ("en_elaboracion", "en_revision"),
    "devolver": ("en_revision", "en_elaboracion"),
    "aprobar": ("en_revision", "aprobada"),
    "liberar": ("aprobada", "liberada"),
}


def cambiar_estado_receta(db: Session, receta: RecetaMaestra, accion: str, usuario: str, motivo: str = "") -> None:
    """Mueve la receta en su ciclo de vida. Al liberarla, la versión liberada anterior pasa a obsoleta;
    los lotes en curso terminan con la versión con la que empezaron."""
    origen, destino = CICLO_RECETA[accion]
    if receta.estado != origen:
        raise ErrorNegocio(f"La receta está «{receta.estado.replace('_', ' ')}»; para esta acción debe estar «{origen.replace('_', ' ')}».")
    if accion == "devolver" and not motivo.strip():
        raise ErrorNegocio("Al devolver la receta, escriba las observaciones.")
    if accion == "liberar":
        anterior = receta_liberada(db, receta.referencia_id)
        if anterior:
            anterior.estado = "obsoleta"
            auditar(db, usuario, "receta", anterior.id, "obsoleta", "liberada", "obsoleta")
    if accion == "aprobar":
        receta.aprobada_por = usuario
        receta.fecha_aprobacion = datetime.now()
    receta.estado = destino
    auditar(db, usuario, "receta", receta.id, accion, origen, destino, motivo)


# ---------------------------------------------------------------- Órdenes


def codigo_lote(referencia: Referencia, fecha: date, secuencia: int) -> str:
    """REF-AAAAMMDD-N, por ejemplo YV150-20270920-2."""
    return f"{referencia.codigo.replace('-', '')}-{fecha:%Y%m%d}-{secuencia}"


def receta_control(receta: RecetaMaestra, litros: float) -> dict:
    """Escala la receta maestra al volumen real de leche del lote."""
    factor = litros / receta.litros_base
    ref = receta.referencia
    return {
        "receta_maestra": receta.nombre,
        "referencia": ref.codigo,
        "numero_receta_plc": ref.numero_receta_plc,
        "litros_leche": litros,
        "factor_escala": round(factor, 4),
        "unidades_plan": round(ref.unidades_por_lote * factor),
        "maquina": ref.maquina,
        "ingredientes": [
            {"material": i.material.codigo, "nombre": i.material.nombre,
             "cantidad": round(i.cantidad * factor, 3), "unidad": i.material.unidad}
            for i in receta.ingredientes
        ],
        "parametros": [
            {"fase": p.fase, "nombre": p.nombre, "valor": p.valor, "unidad": p.unidad} for p in receta.parametros
        ],
    }


def crear_orden(db: Session, referencia: Referencia, fecha: date, secuencia: int, litros: float,
                usuario: str) -> OrdenProduccion:
    if not LITROS_MIN <= litros <= LITROS_MAX:
        raise ErrorNegocio(f"Un lote lleva entre {LITROS_MIN:.0f} y {LITROS_MAX:.0f} L de leche.")
    if secuencia not in (1, 2):
        raise ErrorNegocio("La secuencia del día es 1 (lote diurno) o 2 (lote nocturno).")
    codigo = codigo_lote(referencia, fecha, secuencia)
    if db.scalar(select(OrdenProduccion).where(OrdenProduccion.codigo == codigo)):
        raise ErrorNegocio(f"Ya existe el lote {codigo}.")
    ocupado = db.scalar(select(OrdenProduccion).where(OrdenProduccion.fecha == fecha,
                                                      OrdenProduccion.secuencia == secuencia))
    if ocupado:
        raise ErrorNegocio(f"El lote {secuencia} del {fecha:%d/%m/%Y} ya está programado ({ocupado.codigo}).")
    receta = receta_liberada(db, referencia.id)
    if receta is None:
        raise ErrorNegocio(f"{referencia.codigo} no tiene una receta maestra liberada.")
    rc = receta_control(receta, litros)
    orden = OrdenProduccion(codigo=codigo, referencia=referencia, receta=receta, fecha=fecha, secuencia=secuencia,
                            litros_leche=litros, receta_control=json.dumps(rc, ensure_ascii=False),
                            unidades_plan=rc["unidades_plan"], creada_por=usuario)
    db.add(orden)
    db.flush()
    auditar(db, usuario, "orden", codigo, "crear", despues=f"{litros} L, {receta.nombre}")
    return orden


TRANSICIONES = {
    "liberar_orden": ("programada", "liberada"),
    "iniciar": ("liberada", "en_proceso"),
    "terminar_envasado": ("en_proceso", "envasado"),
}


def cambiar_estado(db: Session, orden: OrdenProduccion, accion: str, usuario: str, motivo: str = "") -> None:
    origen, destino = TRANSICIONES[accion]
    if orden.estado != origen:
        raise ErrorNegocio(f"La orden está en estado «{orden.estado}»; para {accion.replace('_', ' ')} debe estar «{origen}».")
    if accion == "liberar_orden":
        falta = faltantes(db, orden)
        if falta:
            nombres = ", ".join(f["nombre"] for f in falta)
            raise ErrorNegocio(f"No hay inventario aprobado suficiente para liberar la orden: {nombres}.")
    orden.estado = destino
    if accion == "terminar_envasado" and orden.envasado_fin is None:
        orden.envasado_fin = datetime.now()
        abierta = parada_abierta(orden)
        if abierta is not None:
            # La máquina se apagó al acabar el lote: ese apagado marca el fin del envasado, no es una parada.
            orden.envasado_fin = abierta.inicio
            orden.paradas.remove(abierta)
    registrar_evento(db, orden, "usuario", accion, {"usuario": usuario})
    auditar(db, usuario, "orden", orden.codigo, accion, origen, destino, motivo)


def faltantes(db: Session, orden: OrdenProduccion) -> list[dict]:
    """Insumos de la receta de control que no alcanzan con el inventario aprobado."""
    rc = json.loads(orden.receta_control)
    resultado = []
    for ing in rc["ingredientes"]:
        disponible = db.scalar(
            select(func.coalesce(func.sum(LoteMaterial.cantidad_disponible), 0.0))
            .join(LoteMaterial.material)
            .where(LoteMaterial.estado == "aprobado", LoteMaterial.material.has(codigo=ing["material"]))
        )
        if disponible + 1e-9 < ing["cantidad"]:
            resultado.append({**ing, "disponible": round(disponible, 3)})
    return resultado


def consumir_insumos(db: Session, orden: OrdenProduccion, usuario: str) -> list[Consumo]:
    """Descuenta los insumos de la receta de control por FEFO (primero en vencer, primero en salir)."""
    if orden.consumos:
        raise ErrorNegocio("Los insumos de este lote ya se registraron.")
    falta = faltantes(db, orden)
    if falta:
        nombres = ", ".join(f"{f['nombre']} (faltan {f['cantidad'] - f['disponible']:.3f} {f['unidad']})" for f in falta)
        raise ErrorNegocio(f"No hay inventario suficiente: {nombres}.")
    consumos = []
    for ing in json.loads(orden.receta_control)["ingredientes"]:
        pendiente = ing["cantidad"]
        lotes = db.scalars(
            select(LoteMaterial).join(LoteMaterial.material)
            .where(LoteMaterial.estado == "aprobado", LoteMaterial.cantidad_disponible > 0,
                   LoteMaterial.material.has(codigo=ing["material"]))
            .order_by(LoteMaterial.vencimiento.is_(None), LoteMaterial.vencimiento, LoteMaterial.id)
        ).all()
        if ing["material"] == "LECHE":
            # El lote 1 se carga desde TK-101 y el lote 2 desde TK-102; dentro de cada tanque, FEFO.
            tanque = "TK-101" if orden.secuencia == 1 else "TK-102"
            de_tanque = {r.lote_material_id: r.tanque for r in db.scalars(select(RecepcionLeche).where(
                RecepcionLeche.lote_material_id.in_([l.id for l in lotes])))}
            lotes.sort(key=lambda l: de_tanque.get(l.id) != tanque)
        for lote in lotes:
            if pendiente <= 1e-9:
                break
            usado = min(lote.cantidad_disponible, pendiente)
            lote.cantidad_disponible = round(lote.cantidad_disponible - usado, 6)
            if lote.cantidad_disponible <= 1e-9:
                lote.estado = "agotado"
            pendiente -= usado
            c = Consumo(orden=orden, lote=lote, cantidad=round(usado, 6))
            db.add(c)
            consumos.append(c)
    registrar_evento(db, orden, "usuario", "consumo_insumos", {"lotes": len(consumos)})
    auditar(db, usuario, "orden", orden.codigo, "consumir_insumos", despues=f"{len(consumos)} lotes")
    return consumos


# ---------------------------------------------------------------- Registro de lote


def registrar_evento(db: Session, orden: OrdenProduccion | None, origen: str, tipo: str, detalle: dict | None = None,
                     mensaje_id: str | None = None) -> EventoLote | None:
    """Agrega un evento al registro del lote. Si el mensaje ya llegó antes, no lo repite."""
    if mensaje_id and db.scalar(select(EventoLote).where(EventoLote.mensaje_id == mensaje_id)):
        return None
    ev = EventoLote(orden=orden, origen=origen, tipo=tipo, mensaje_id=mensaje_id,
                    detalle=json.dumps(detalle or {}, ensure_ascii=False))
    db.add(ev)
    return ev


def orden_en_proceso(db: Session) -> OrdenProduccion | None:
    """Orden que está en el piso de planta: la última que se inició y no ha terminado el envasado."""
    return db.scalar(select(OrdenProduccion).where(OrdenProduccion.estado == "en_proceso")
                     .order_by(OrdenProduccion.fecha.desc(), OrdenProduccion.secuencia.desc()))


CAMPOS_MEDICION = {
    "temp_pasteurizacion_min": "temp_pasteurizacion_min",
    "sostenimiento_min": "sostenimiento_min",
    "ph_corte": "ph_corte",
    "acidez_th": "acidez_th",
    "temp_envasado": "temp_envasado",
    "temp_enfriamiento_4h": "temp_enfriamiento_4h",
}


def aplicar_medicion(orden: OrdenProduccion, nombre: str, valor: float) -> None:
    if nombre not in CAMPOS_MEDICION:
        raise ErrorNegocio(f"Medición desconocida: {nombre}.")
    setattr(orden, CAMPOS_MEDICION[nombre], float(valor))


# ---------------------------------------------------------------- Paradas


def parada_abierta(orden: OrdenProduccion) -> Parada | None:
    return next((p for p in orden.paradas if p.fin is None), None)


def abrir_parada(db: Session, orden: OrdenProduccion, ts: datetime) -> Parada | None:
    """La máquina se detuvo durante el envasado: queda una parada abierta, sin causa."""
    if orden.envasado_inicio is None or parada_abierta(orden) is not None:
        return None
    p = Parada(orden=orden, maquina=orden.referencia.maquina, inicio=ts)
    db.add(p)
    return p


def cerrar_parada(orden: OrdenProduccion, ts: datetime) -> Parada | None:
    """La máquina volvió a arrancar: el tiempo detenido se descuenta de la disponibilidad."""
    p = parada_abierta(orden)
    if p is None:
        return None
    p.fin = max(ts, p.inicio)
    orden.minutos_parada += p.minutos
    return p


def registrar_parada(db: Session, orden: OrdenProduccion, minutos: float, causa: str, comentario: str,
                     usuario: str, inicio: datetime | None = None) -> Parada:
    """Parada anotada por el operario (por ejemplo, cuando la señal de la máquina no llegó)."""
    if causa not in CAUSAS_PARADA:
        raise ErrorNegocio(f"Causa de parada desconocida: {causa}.")
    if not 0 < minutos <= 24 * 60:
        raise ErrorNegocio("La duración de la parada debe estar entre 0 y 1.440 min.")
    inicio = inicio or datetime.now() - timedelta(minutes=minutos)
    p = Parada(orden=orden, maquina=orden.referencia.maquina, inicio=inicio, fin=inicio + timedelta(minutes=minutos),
               causa=causa, comentario=comentario, origen="usuario", clasificada_por=usuario)
    db.add(p)
    orden.minutos_parada += minutos
    auditar(db, usuario, "orden", orden.codigo, "registrar_parada", "", f"{minutos:g} min · {CAUSAS_PARADA[causa]}")
    return p


def clasificar_parada(db: Session, parada: Parada, causa: str, comentario: str, usuario: str) -> None:
    if causa not in CAUSAS_PARADA:
        raise ErrorNegocio(f"Causa de parada desconocida: {causa}.")
    antes = parada.causa
    parada.causa, parada.comentario, parada.clasificada_por = causa, comentario, usuario
    auditar(db, usuario, "parada", parada.id, "clasificar", antes, causa, comentario)


# ---------------------------------------------------------------- Rechazos


def registrar_rechazo(db: Session, orden: OrdenProduccion, causa: str, cantidad: int, origen: str,
                      usuario: str = "", ts: datetime | None = None) -> Rechazo:
    if causa not in CAUSAS_RECHAZO:
        raise ErrorNegocio(f"Causa de rechazo desconocida: {causa}.")
    if cantidad <= 0:
        raise ErrorNegocio("La cantidad rechazada debe ser mayor que cero.")
    no_conformes = max(orden.unidades_llenadas - orden.unidades_buenas, 0)
    clasificadas = sum(r.cantidad for r in orden.rechazos)
    if origen == "usuario" and clasificadas + cantidad > no_conformes:
        raise ErrorNegocio(f"El lote tiene {no_conformes} unidades no conformes y ya hay {clasificadas} clasificadas.")
    r = Rechazo(orden=orden, causa=causa, cantidad=cantidad, origen=origen, usuario=usuario, ts=ts or datetime.now())
    db.add(r)
    if origen == "usuario":
        auditar(db, usuario, "orden", orden.codigo, "registrar_rechazo", "", f"{cantidad} · {CAUSAS_RECHAZO[causa]}")
    return r


def resumen_rechazos(orden: OrdenProduccion) -> list[dict]:
    """Unidades no conformes del lote por causa; lo que falta por clasificar aparece como «sin clasificar»."""
    por_causa: dict[str, int] = {}
    for r in orden.rechazos:
        por_causa[r.causa] = por_causa.get(r.causa, 0) + r.cantidad
    pendiente = max(orden.unidades_llenadas - orden.unidades_buenas, 0) - sum(por_causa.values())
    filas = [{"causa": c, "nombre": CAUSAS_RECHAZO[c], "cantidad": n} for c, n in por_causa.items()]
    if pendiente > 0:
        filas.append({"causa": "sin_clasificar", "nombre": "Sin clasificar", "cantidad": pendiente})
    return sorted(filas, key=lambda f: -f["cantidad"])


# ---------------------------------------------------------------- Fases ISA-88


def registrar_fase(db: Session, orden: OrdenProduccion, fase: str, origen: str, usuario: str = "",
                   ts: datetime | None = None) -> FaseLote:
    """El lote alcanza un estado de fase. Las fases van en orden y no se repiten."""
    if fase not in FASES:
        raise ErrorNegocio(f"Fase desconocida: {fase}.")
    if orden.estado != "en_proceso":
        raise ErrorNegocio("Solo un lote en proceso cambia de fase.")
    claves = list(FASES)
    registradas = [f.fase for f in orden.fases]
    if fase in registradas and origen == "planta":
        # El nodo de borde puede reenviar la misma fase al reconectarse: no es un error.
        return next(f for f in orden.fases if f.fase == fase)
    if fase in registradas:
        raise ErrorNegocio(f"El lote ya registró la fase «{FASES[fase]}».")
    if registradas and claves.index(fase) < max(claves.index(f) for f in registradas):
        raise ErrorNegocio(f"La fase «{FASES[fase]}» es anterior a la fase actual del lote.")
    f = FaseLote(orden=orden, fase=fase, ts=ts or datetime.now(), origen=origen)
    db.add(f)
    if origen == "usuario":
        auditar(db, usuario, "orden", orden.codigo, "registrar_fase", "", FASES[fase])
    return f


def fase_actual(orden: OrdenProduccion) -> str | None:
    """Fase en la que está el lote ahora, para el tablero."""
    if orden.estado != "en_proceso":
        return None
    if orden.envasado_inicio is not None:
        return "Envasando"
    return FASES[orden.fases[-1].fase] if orden.fases else "Orden iniciada"


def tiempos_fase(orden: OrdenProduccion) -> dict:
    """Duración de cada fase hasta la siguiente, y tiempo de ciclo del lote hasta el fin del envasado."""
    marcas = [(FASES[f.fase], f.ts) for f in orden.fases]
    if orden.envasado_inicio:
        marcas.append(("Envasado", orden.envasado_inicio))
    filas = []
    for i, (nombre, inicio) in enumerate(marcas):
        fin = marcas[i + 1][1] if i + 1 < len(marcas) else (orden.envasado_fin if nombre == "Envasado" else None)
        filas.append({"fase": nombre, "inicio": inicio, "fin": fin,
                      "minutos": None if fin is None else round((fin - inicio).total_seconds() / 60.0, 1)})
    ciclo = None
    if orden.fases and orden.envasado_fin:
        ciclo = round((orden.envasado_fin - orden.fases[0].ts).total_seconds() / 60.0, 1)
    return {"fases": filas, "ciclo_min": ciclo}


@dataclass
class OEE:
    planeado_min: float
    operando_min: float
    disponibilidad: float
    rendimiento: float
    calidad: float

    @property
    def oee(self) -> float:
        return self.disponibilidad * self.rendimiento * self.calidad


def calcular_oee(orden: OrdenProduccion, ahora: datetime | None = None) -> OEE | None:
    """OEE del envasado del lote: disponibilidad × rendimiento × calidad."""
    if orden.envasado_inicio is None or orden.unidades_llenadas <= 0:
        return None
    fin = orden.envasado_fin or ahora or datetime.now()
    planeado = max((fin - orden.envasado_inicio).total_seconds() / 60.0, 0.0)
    if planeado <= 0:
        return None
    operando = max(planeado - orden.minutos_parada, 0.0)
    disponibilidad = operando / planeado
    teorico = orden.referencia.velocidad_nominal * operando
    rendimiento = min(orden.unidades_llenadas / teorico, 1.0) if teorico > 0 else 0.0
    calidad = min(orden.unidades_buenas / orden.unidades_llenadas, 1.0)
    return OEE(round(planeado, 1), round(operando, 1), disponibilidad, rendimiento, calidad)


def no_conforme(orden: OrdenProduccion) -> float | None:
    if orden.unidades_llenadas <= 0:
        return None
    return max(orden.unidades_llenadas - orden.unidades_buenas, 0) / orden.unidades_llenadas


# ---------------------------------------------------------------- Calidad y liberación


def _dec(valor: float) -> str:
    """Número con coma decimal, como se escribe en Colombia."""
    return f"{valor:g}".replace(".", ",")


def criterios_liberacion(orden: OrdenProduccion) -> list[tuple[str, bool, str]]:
    """Lista (criterio, cumple, detalle) de la liberación por registro de proceso."""

    def rango(valor, lo, hi, unidad):
        if valor is None:
            return False, "sin dato"
        return lo <= valor <= hi, f"{_dec(valor)} {unidad}".strip()

    def minimo(valor, lo, unidad):
        if valor is None:
            return False, "sin dato"
        return valor >= lo, f"{_dec(valor)} {unidad}"

    def maximo(valor, hi, unidad):
        if valor is None:
            return False, "sin dato"
        return valor <= hi, f"{_dec(valor)} {unidad}"

    c = [
        ("Pasteurización: 85 °C o más durante el sostenimiento", *minimo(orden.temp_pasteurizacion_min, TEMP_PASTEURIZACION_MIN, "°C")),
        ("Sostenimiento de la pasteurización entre 5 y 10 min", *rango(orden.sostenimiento_min, SOSTENIMIENTO_MIN, SOSTENIMIENTO_MAX, "min")),
        ("pH de corte entre 4,4 y 4,6", *rango(orden.ph_corte, PH_MIN, PH_MAX, "")),
        ("Acidez de confirmación entre 80 y 90 °Th", *rango(orden.acidez_th, ACIDEZ_MIN, ACIDEZ_MAX, "°Th")),
        ("Envasado a 20 °C o menos", *maximo(orden.temp_envasado, TEMP_ENVASADO_MAX, "°C")),
    ]
    if orden.secuencia == 2:
        c.append(("Enfriamiento del lote 2: 15 °C o menos a las 4 h",
                  *maximo(orden.temp_enfriamiento_4h, TEMP_ENFRIAMIENTO_4H_MAX, "°C")))
    c += [
        ("Envasado terminado con unidades conformes", orden.unidades_buenas > 0 and orden.estado in ("envasado", "retenido"),
         f"{orden.unidades_buenas} conformes"),
        ("Insumos registrados (genealogía completa)", bool(orden.consumos), f"{len(orden.consumos)} lotes de insumo"),
        ("Instrumentos críticos con calibración vigente", *_calibracion(orden)),
    ]
    return c


def verificar_instrumento(db: Session, instrumento: Instrumento, fecha: date, usuario: str) -> None:
    """Registra la verificación o calibración; la vigencia sale de la frecuencia del plan de calibración."""
    if fecha > date.today():
        raise ErrorNegocio("La fecha de verificación no puede ser futura.")
    antes = f"{instrumento.ultima_calibracion} (vence {instrumento.vence})"
    instrumento.ultima_calibracion = fecha
    instrumento.vence = fecha + timedelta(days=instrumento.frecuencia_dias)
    auditar(db, usuario, "instrumento", instrumento.tag, "verificar", antes, f"{fecha} (vence {instrumento.vence})")


def _calibracion(orden: OrdenProduccion) -> tuple[bool, str]:
    db = object_session(orden)
    criticos = db.scalars(select(Instrumento).where(
        Instrumento.critico,
        (Instrumento.maquina.is_(None)) | (Instrumento.maquina == orden.referencia.maquina))).all() if db else []
    if not criticos:
        return False, "sin instrumentos registrados"
    vencidos = [i.tag for i in criticos if i.vence < orden.fecha]
    if vencidos:
        return False, "vencida: " + ", ".join(vencidos)
    return True, f"{len(criticos)} instrumentos al día"



def liberar_lote(db: Session, orden: OrdenProduccion, usuario: str) -> LoteMaterial:
    """Calidad libera el lote: crea el lote de producto terminado disponible para despacho."""
    if orden.estado not in ("envasado", "retenido"):
        raise ErrorNegocio("Solo se libera un lote envasado o retenido.")
    incumple = [c for c, ok, _ in criterios_liberacion(orden) if not ok]
    if incumple:
        raise ErrorNegocio("No se puede liberar: " + "; ".join(incumple) + ".")
    antes = orden.estado
    orden.estado = "liberado"
    orden.liberada_por = usuario
    pt = db.scalar(select(LoteMaterial).where(LoteMaterial.orden_id == orden.id))
    if pt is None:
        pt = LoteMaterial(codigo=orden.codigo, material_id=orden.referencia.material_id, orden_id=orden.id,
                          cantidad_inicial=orden.unidades_buenas, cantidad_disponible=orden.unidades_buenas,
                          vencimiento=orden.fecha + timedelta(days=VIDA_UTIL_YOGUR_DIAS), estado="aprobado")
        db.add(pt)
    else:
        pt.estado = "aprobado"
    registrar_evento(db, orden, "usuario", "liberacion", {"usuario": usuario})
    auditar(db, usuario, "orden", orden.codigo, "liberar", antes, "liberado")
    return pt


def retener_lote(db: Session, orden: OrdenProduccion, usuario: str, motivo: str) -> None:
    if not motivo.strip():
        raise ErrorNegocio("Retener un lote exige escribir el motivo.")
    if orden.estado not in ("envasado", "liberado"):
        raise ErrorNegocio("Solo se retiene un lote envasado o liberado.")
    antes = orden.estado
    orden.estado = "retenido"
    orden.motivo_retencion = motivo
    pt = db.scalar(select(LoteMaterial).where(LoteMaterial.orden_id == orden.id))
    if pt:
        pt.estado = "retenido"
    registrar_evento(db, orden, "usuario", "retencion", {"usuario": usuario, "motivo": motivo})
    auditar(db, usuario, "orden", orden.codigo, "retener", antes, "retenido", motivo)


def genealogia(db: Session, orden: OrdenProduccion) -> dict:
    """Hacia atrás: lotes de leche e insumos. Hacia adelante: pedidos despachados con el lote."""
    recepciones = {r.lote_material_id: r for r in db.scalars(select(RecepcionLeche).where(
        RecepcionLeche.lote_material_id.in_([c.lote_material_id for c in orden.consumos])))}
    atras = []
    for c in orden.consumos:
        rec = recepciones.get(c.lote_material_id)
        origen = f"{rec.tanque} · {sum(1 for x in rec.cantinas if x.aceptada)} cantinas ({rec.codigo})" if rec else ""
        atras.append({"material": c.lote.material.nombre, "lote": c.lote.codigo,
                      "proveedor": c.lote.proveedor.nombre if c.lote.proveedor else "—",
                      "cantidad": c.cantidad, "unidad": c.lote.material.unidad, "origen": origen})
    adelante = []
    pt = db.scalar(select(LoteMaterial).where(LoteMaterial.orden_id == orden.id))
    if pt:
        for d in db.scalars(select(Despacho).where(Despacho.lote_material_id == pt.id)):
            adelante.append({"pedido": d.linea.pedido.codigo, "cliente": d.linea.pedido.cliente.nombre,
                             "cantidad": d.cantidad, "fecha": d.ts})
    return {"atras": atras, "adelante": adelante}


# ---------------------------------------------------------------- ERP ligero


def recibir_lote(db: Session, material, cantidad: float, vencimiento: date | None, proveedor_id: int | None,
                 usuario: str, codigo: str | None = None, estado: str = "aprobado") -> LoteMaterial:
    if cantidad <= 0:
        raise ErrorNegocio("La cantidad recibida debe ser mayor que cero.")
    n = db.scalar(select(func.count(LoteMaterial.id))) or 0
    codigo = codigo or f"{material.codigo}-{datetime.now():%Y%m%d}-{n + 1:04d}"
    lote = LoteMaterial(codigo=codigo, material_id=material.id, proveedor_id=proveedor_id, cantidad_inicial=cantidad,
                        cantidad_disponible=cantidad, vencimiento=vencimiento, estado=estado)
    db.add(lote)
    db.flush()
    auditar(db, usuario, "lote", codigo, "recibir", despues=f"{cantidad} {material.unidad}")
    return lote


def despachar_pedido(db: Session, pedido: Pedido, usuario: str) -> list[Despacho]:
    """Despacha cada línea con lotes liberados por FEFO. Exige stock completo antes de mover nada."""
    if pedido.estado != "abierto":
        raise ErrorNegocio("El pedido ya fue despachado.")
    for linea in pedido.lineas:
        pendiente = linea.cantidad - linea.despachada
        disponible = db.scalar(select(func.coalesce(func.sum(LoteMaterial.cantidad_disponible), 0)).where(
            LoteMaterial.material_id == linea.referencia.material_id, LoteMaterial.estado == "aprobado"))
        if disponible < pendiente:
            raise ErrorNegocio(f"No hay producto liberado suficiente de {linea.referencia.codigo}: "
                               f"se piden {pendiente} y hay {int(disponible)}.")
    despachos = []
    for linea in pedido.lineas:
        pendiente = linea.cantidad - linea.despachada
        lotes = db.scalars(select(LoteMaterial).where(
            LoteMaterial.material_id == linea.referencia.material_id, LoteMaterial.estado == "aprobado",
            LoteMaterial.cantidad_disponible > 0).order_by(LoteMaterial.vencimiento, LoteMaterial.id)).all()
        for lote in lotes:
            if pendiente <= 0:
                break
            usado = int(min(lote.cantidad_disponible, pendiente))
            lote.cantidad_disponible -= usado
            if lote.cantidad_disponible <= 0:
                lote.estado = "agotado"
                orden = db.get(OrdenProduccion, lote.orden_id) if lote.orden_id else None
                if orden is not None and orden.estado == "liberado":
                    # Lote despachado por completo: el registro queda cerrado (Recetas y lotes, 7.2).
                    orden.estado = "cerrado"
                    registrar_evento(db, orden, "usuario", "cierre", {"pedido": pedido.codigo})
                    auditar(db, usuario, "orden", orden.codigo, "cerrar", "liberado", "cerrado")
            pendiente -= usado
            linea.despachada += usado
            d = Despacho(linea=linea, lote=lote, cantidad=usado)
            db.add(d)
            despachos.append(d)
    pedido.estado = "despachado"
    auditar(db, usuario, "pedido", pedido.codigo, "despachar", "abierto", "despachado")
    return despachos


def requerimiento_materiales(db: Session) -> list[dict]:
    """Insumos que piden las órdenes programadas o liberadas frente al inventario aprobado."""
    necesidad: dict[str, dict] = {}
    for o in db.scalars(select(OrdenProduccion).where(OrdenProduccion.estado.in_(["programada", "liberada"]))):
        for ing in json.loads(o.receta_control)["ingredientes"]:
            n = necesidad.setdefault(ing["material"], {"nombre": ing["nombre"], "unidad": ing["unidad"], "requerido": 0.0})
            n["requerido"] += ing["cantidad"]
    filas = []
    for codigo, n in sorted(necesidad.items()):
        disponible = db.scalar(select(func.coalesce(func.sum(LoteMaterial.cantidad_disponible), 0.0))
                               .join(LoteMaterial.material)
                               .where(LoteMaterial.estado == "aprobado", LoteMaterial.material.has(codigo=codigo)))
        en_compra = db.scalar(select(func.coalesce(func.sum(OrdenCompraLinea.cantidad), 0.0))
                              .join(OrdenCompraLinea.orden_compra).join(OrdenCompraLinea.material)
                              .where(OrdenCompra.estado == "abierta", Material.codigo == codigo))
        filas.append({"codigo": codigo, **n, "requerido": round(n["requerido"], 3), "disponible": round(disponible, 3),
                      "en_compra": round(en_compra, 3),
                      "comprar": round(max(n["requerido"] - disponible - en_compra, 0.0), 3)})
    return filas


def costo_lote(orden: OrdenProduccion) -> dict | None:
    """Costo real de materiales del lote y margen frente al precio de venta de las unidades conformes."""
    if not orden.consumos:
        return None
    materiales = sum(c.cantidad * c.lote.material.costo_unitario for c in orden.consumos)
    ventas = orden.unidades_buenas * orden.referencia.precio
    unidad = materiales / orden.unidades_buenas if orden.unidades_buenas else None
    return {"materiales": materiales, "ventas": ventas, "por_unidad": unidad,
            "margen_materiales": ventas - materiales if orden.unidades_buenas else None}


# ---------------------------------------------------------------- Indicadores de gestión

TERMINADOS = ("envasado", "liberado", "retenido", "cerrado")


def indicadores(db: Session, lotes: int = 10, dias: int = 7) -> dict:
    """Indicadores del tablero con su meta, sobre los últimos lotes envasados."""
    recientes = db.scalars(select(OrdenProduccion).where(OrdenProduccion.estado.in_(TERMINADOS))
                           .order_by(OrdenProduccion.fecha.desc(), OrdenProduccion.secuencia.desc())
                           .limit(lotes)).all()
    oees = [x for x in (calcular_oee(o) for o in recientes) if x]

    def prom(valores):
        valores = list(valores)
        return sum(valores) / len(valores) if valores else None

    llenadas = sum(o.unidades_llenadas for o in recientes)
    buenas = sum(o.unidades_buenas for o in recientes)
    plan = sum(o.unidades_plan for o in recientes)
    decididos = [o for o in recientes if o.estado in ("liberado", "retenido", "cerrado")]
    a_la_primera = [o for o in decididos if o.estado != "retenido" and not any(e.tipo == "retencion" for e in o.eventos)]
    desde = date.today() - timedelta(days=dias)
    por_dia = db.execute(select(OrdenProduccion.fecha, func.count(OrdenProduccion.id))
                         .where(OrdenProduccion.estado.in_(TERMINADOS), OrdenProduccion.fecha > desde)
                         .group_by(OrdenProduccion.fecha)).all()

    def fila(clave, nombre, valor, unidad="%", sentido="mayor"):
        meta = METAS[clave]
        # Se compara con la misma precisión que se muestra (0,1 % o 0,1 lotes).
        v = None if valor is None else round(valor, 3 if unidad == "%" else 0 if unidad in ("und", "min") else 1)
        cumple = None if v is None else (v >= meta if sentido == "mayor" else v <= meta)
        return {"clave": clave, "nombre": nombre, "valor": valor, "meta": meta, "unidad": unidad,
                "sentido": sentido, "cumple": cumple}

    # El lote 2 espera la noche en el tanque; el tiempo de ciclo comparable es el del lote 1 (Recetas y lotes, 9.3).
    ciclos = [c for c in (tiempos_fase(o)["ciclo_min"] for o in recientes if o.secuencia == 1) if c]
    buenas_semana = db.scalar(select(func.coalesce(func.sum(OrdenProduccion.unidades_buenas), 0))
                              .where(OrdenProduccion.estado.in_(TERMINADOS), OrdenProduccion.fecha > desde))
    filas = [
        fila("oee", "OEE de envasado", prom(x.oee for x in oees)),
        fila("disponibilidad", "Disponibilidad", prom(x.disponibilidad for x in oees)),
        fila("rendimiento", "Rendimiento", prom(x.rendimiento for x in oees)),
        fila("calidad", "Calidad (primera pasada)", prom(x.calidad for x in oees)),
        fila("no_conforme", "Producto no conforme", (llenadas - buenas) / llenadas if llenadas else None, sentido="menor"),
        fila("cumplimiento_plan", "Cumplimiento del plan (unidades)", buenas / plan if plan else None),
        fila("liberados_primera", "Lotes liberados a la primera", len(a_la_primera) / len(decididos) if decididos else None),
        fila("lotes_dia", f"Lotes por día de producción (últimos {dias} días)",
             prom(n for _, n in por_dia), unidad="lotes"),
        fila("unidades_operario", f"Unidades conformes por operario al día ({OPERARIOS} operarios)",
             buenas_semana / len(por_dia) / OPERARIOS if por_dia else None, unidad="und"),
        fila("tiempo_ciclo", "Tiempo de ciclo del lote 1 (carga a fin del envasado)", prom(ciclos), unidad="min",
             sentido="menor"),
    ]

    pareto: dict[str, float] = {}
    for o in recientes:
        for p in o.paradas:
            if p.minutos is not None:
                pareto[p.causa] = pareto.get(p.causa, 0.0) + p.minutos
    paradas = sorted(({"causa": c, "nombre": CAUSAS_PARADA.get(c, c), "minutos": round(m, 1)} for c, m in pareto.items()),
                     key=lambda r: -r["minutos"])
    rechazos: dict[str, int] = {}
    for o in recientes:
        for r in resumen_rechazos(o):
            rechazos[r["nombre"]] = rechazos.get(r["nombre"], 0) + r["cantidad"]
    rechazos_por_causa = sorted(({"nombre": n, "cantidad": c} for n, c in rechazos.items()), key=lambda r: -r["cantidad"])
    return {"lotes": len(recientes), "filas": filas, "paradas_por_causa": paradas,
            "rechazos_por_causa": rechazos_por_causa, "unidades_conformes": buenas}
