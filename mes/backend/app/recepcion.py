"""Recepción de leche cruda por cantina (MES).

Cada cantina se analiza en el laboratorio de recepción (LAB-101) antes de mezclarla.
Solo la leche de las cantinas aceptadas entra al tanque y queda como un lote de leche
ligado a su proveedor, a su tanque (TK-101 para el lote 1, TK-102 para el lote 2) y a
sus cantinas; ese lote es el primer eslabón de la genealogía del yogur.
"""
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Cantina, Material, Proveedor, RecepcionLeche
from .servicios import ErrorNegocio, auditar, recibir_lote

TANQUES = {"TK-101": "TK-101 · lote 1 (se carga la misma mañana)", "TK-102": "TK-102 · lote 2 (refrigerado a 4 °C)"}

# Requisitos de la leche cruda del Decreto 616 de 2006 (art. 16) y, para el pH, la
# referencia de recepción de la planta.
LIMITES = {
    "acidez": (0.13, 0.18, "% ácido láctico"),
    "densidad": (1.030, 1.033, "g/mL a 15 °C"),
    "grasa": (3.0, None, "%"),
    "solidos_totales": (11.3, None, "%"),
    "ph": (6.5, 6.8, ""),
}
NOMBRES = {"acidez": "Acidez", "densidad": "Densidad", "grasa": "Grasa", "solidos_totales": "Sólidos totales",
           "ph": "pH"}


def evaluar_cantina(c: Cantina) -> tuple[bool, str]:
    """Acepta la cantina solo si todos los análisis están dentro de los límites."""
    fallas = []
    for campo, (lo, hi, unidad) in LIMITES.items():
        valor = getattr(c, campo)
        if valor is None:
            if campo == "ph":
                continue
            fallas.append(f"{NOMBRES[campo]} sin dato")
        elif (lo is not None and valor < lo) or (hi is not None and valor > hi):
            rango = f"{lo:g}–{hi:g}" if hi is not None else f"≥ {lo:g}"
            fallas.append(f"{NOMBRES[campo]} {valor:g} fuera de {rango} {unidad}".strip())
    if not c.alcohol_negativo:
        fallas.append("prueba de alcohol positiva")
    if not c.antibioticos_negativo:
        fallas.append("residuos de antibióticos")
    return not fallas, "; ".join(fallas).replace(".", ",")


def recibir_leche(db: Session, proveedor: Proveedor, tanque: str, cantinas: list[dict], usuario: str,
                  fecha: datetime | None = None) -> RecepcionLeche:
    if tanque not in TANQUES:
        raise ErrorNegocio("El tanque de destino es TK-101 o TK-102.")
    if not cantinas:
        raise ErrorNegocio("Registre el análisis de al menos una cantina.")
    fecha = fecha or datetime.now()
    n = (db.scalar(select(func.count(RecepcionLeche.id)).where(
        func.date(RecepcionLeche.fecha) == fecha.date(), RecepcionLeche.tanque == tanque)) or 0) + 1
    rec = RecepcionLeche(codigo=f"RL-{fecha:%Y%m%d}-{tanque.replace('-', '')}-{n}", fecha=fecha,
                         proveedor=proveedor, tanque=tanque, usuario=usuario)
    for i, datos in enumerate(cantinas, start=1):
        c = Cantina(numero=datos.get("numero") or i, litros=datos.get("litros", 40.0), acidez=datos["acidez"],
                    densidad=datos["densidad"], grasa=datos["grasa"], solidos_totales=datos["solidos_totales"],
                    ph=datos.get("ph"), alcohol_negativo=datos.get("alcohol_negativo", True),
                    antibioticos_negativo=datos.get("antibioticos_negativo", True))
        if c.litros <= 0 or c.litros > 50:
            raise ErrorNegocio(f"La cantina {c.numero} debe tener entre 0 y 50 L.")
        c.aceptada, c.motivo = evaluar_cantina(c)
        rec.cantinas.append(c)
    db.add(rec)
    aceptados = sum(c.litros for c in rec.cantinas if c.aceptada)
    if aceptados > 0:
        leche = db.scalar(select(Material).where(Material.codigo == "LECHE"))
        rec.lote = recibir_lote(db, leche, aceptados, fecha.date() + timedelta(days=leche.vida_util_dias),
                                proveedor.id, usuario, codigo=f"LECHE-{rec.codigo[3:]}")
    rechazadas = [c for c in rec.cantinas if not c.aceptada]
    auditar(db, usuario, "recepcion_leche", rec.codigo, "recibir",
            despues=f"{aceptados:g} L aceptados en {tanque}; {len(rechazadas)} cantinas rechazadas")
    return rec


def resumen(rec: RecepcionLeche) -> dict:
    aceptadas = [c for c in rec.cantinas if c.aceptada]
    return {
        "id": rec.id, "codigo": rec.codigo, "fecha": rec.fecha, "proveedor": rec.proveedor.nombre,
        "tanque": rec.tanque, "usuario": rec.usuario, "lote": rec.lote.codigo if rec.lote else None,
        "cantinas": len(rec.cantinas), "aceptadas": len(aceptadas),
        "litros_aceptados": sum(c.litros for c in aceptadas),
        "litros_rechazados": sum(c.litros for c in rec.cantinas if not c.aceptada),
        "detalle": [{"numero": c.numero, "litros": c.litros, "acidez": c.acidez, "densidad": c.densidad,
                     "grasa": c.grasa, "solidos_totales": c.solidos_totales, "ph": c.ph,
                     "alcohol_negativo": c.alcohol_negativo, "antibioticos_negativo": c.antibioticos_negativo,
                     "aceptada": c.aceptada, "motivo": c.motivo} for c in rec.cantinas],
    }


def recepcion_de_lote(db: Session, lote_id: int) -> RecepcionLeche | None:
    return db.scalar(select(RecepcionLeche).where(RecepcionLeche.lote_material_id == lote_id))


def tanque_preferido(secuencia: int) -> str:
    """El lote 1 se carga desde TK-101 y el lote 2 desde TK-102 (Recetas y lotes, 7.1)."""
    return "TK-101" if secuencia == 1 else "TK-102"

