"""Conversión de objetos del modelo a diccionarios JSON para el frontend y Node-RED."""
import json

from .models import Instrumento, LoteMaterial, OrdenProduccion, Parada, Pedido, RecetaMaestra
from .servicios import (CAUSAS_PARADA, calcular_oee, costo_lote, fase_actual, no_conforme, resumen_rechazos,
                        tiempos_fase)


def orden_resumen(o: OrdenProduccion) -> dict:
    oee = calcular_oee(o)
    return {
        "id": o.id, "codigo": o.codigo, "referencia": o.referencia.codigo, "fecha": o.fecha.isoformat(),
        "secuencia": o.secuencia, "estado": o.estado, "litros_leche": o.litros_leche,
        "unidades_plan": o.unidades_plan, "unidades_llenadas": o.unidades_llenadas,
        "unidades_buenas": o.unidades_buenas, "empaques": o.empaques, "no_conforme": no_conforme(o),
        "fase": fase_actual(o),
        "oee": None if oee is None else {
            "planeado_min": oee.planeado_min, "operando_min": oee.operando_min,
            "disponibilidad": oee.disponibilidad, "rendimiento": oee.rendimiento, "calidad": oee.calidad,
            "oee": oee.oee,
        },
    }


def orden_detalle(o: OrdenProduccion) -> dict:
    return {
        **orden_resumen(o),
        "receta": o.receta.nombre,
        "receta_control": json.loads(o.receta_control),
        "envasado_inicio": o.envasado_inicio, "envasado_fin": o.envasado_fin, "minutos_parada": o.minutos_parada,
        "temp_pasteurizacion_min": o.temp_pasteurizacion_min, "sostenimiento_min": o.sostenimiento_min,
        "ph_corte": o.ph_corte, "acidez_th": o.acidez_th, "temp_envasado": o.temp_envasado,
        "temp_enfriamiento_4h": o.temp_enfriamiento_4h,
        "paradas": [parada(p) for p in o.paradas],
        "rechazos": resumen_rechazos(o),
        "tiempos_fase": tiempos_fase(o),
        "fases_registradas": [f.fase for f in o.fases],
        # Rendimiento del lote (Recetas y lotes, 9.3): litros envasados conformes por litro de leche.
        "rendimiento_leche": o.unidades_buenas * o.referencia.volumen_ml / 1000 / o.litros_leche if o.litros_leche else None,
        "motivo_retencion": o.motivo_retencion, "creada_por": o.creada_por, "liberada_por": o.liberada_por,
        "costo": costo_lote(o),
        "eventos": [{"ts": e.ts, "origen": e.origen, "tipo": e.tipo, "detalle": json.loads(e.detalle or "{}")}
                    for e in reversed(o.eventos)],
    }


def parada(p: Parada) -> dict:
    return {"id": p.id, "maquina": p.maquina, "inicio": p.inicio, "fin": p.fin, "minutos": p.minutos,
            "causa": p.causa, "causa_nombre": CAUSAS_PARADA.get(p.causa, p.causa), "comentario": p.comentario,
            "origen": p.origen, "clasificada_por": p.clasificada_por}


def instrumento(i: Instrumento) -> dict:
    return {"id": i.id, "tag": i.tag, "descripcion": i.descripcion, "critico": i.critico, "maquina": i.maquina,
            "frecuencia_dias": i.frecuencia_dias,
            "ultima_calibracion": i.ultima_calibracion, "vence": i.vence}


def receta(r: RecetaMaestra) -> dict:
    return {
        "id": r.id, "nombre": r.nombre, "referencia": r.referencia.codigo, "referencia_nombre": r.referencia.nombre,
        "version": r.version, "estado": r.estado, "litros_base": r.litros_base, "notas": r.notas,
        "creada_por": r.creada_por, "aprobada_por": r.aprobada_por, "fecha_aprobacion": r.fecha_aprobacion,
        "ingredientes": [{"id": i.id, "material": i.material.codigo, "nombre": i.material.nombre,
                          "cantidad": i.cantidad, "unidad": i.material.unidad} for i in r.ingredientes],
        "parametros": [{"id": p.id, "fase": p.fase, "nombre": p.nombre, "valor": p.valor, "unidad": p.unidad}
                       for p in r.parametros],
    }


def lote(l: LoteMaterial) -> dict:
    return {
        "id": l.id, "codigo": l.codigo, "material": l.material.codigo, "material_nombre": l.material.nombre,
        "categoria": l.material.categoria, "unidad": l.material.unidad, "cantidad_inicial": l.cantidad_inicial,
        "cantidad_disponible": l.cantidad_disponible, "vencimiento": l.vencimiento, "estado": l.estado,
        "proveedor": l.proveedor.nombre if l.proveedor else None, "fecha_ingreso": l.fecha_ingreso,
    }


def pedido(p: Pedido) -> dict:
    return {
        "id": p.id, "codigo": p.codigo, "cliente": p.cliente.nombre, "fecha": p.fecha,
        "fecha_entrega": p.fecha_entrega, "estado": p.estado,
        "lineas": [{"referencia": li.referencia.codigo, "cantidad": li.cantidad, "despachada": li.despachada,
                    "valor": li.cantidad * li.referencia.precio,
                    "lotes": [{"lote": d.lote.codigo, "cantidad": d.cantidad} for d in li.despachos]}
                   for li in p.lineas],
    }
