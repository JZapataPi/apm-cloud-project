from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select

from app import planeacion, recepcion, reportes
from app import servicios as s
from app.integracion import procesar
from app.models import LoteMaterial, OrdenProduccion, Proveedor, Referencia
from conftest import PLANTA, entrar


def ref(db, codigo):
    return db.scalar(select(Referencia).where(Referencia.codigo == codigo))


def orden(db, codigo):
    return db.scalar(select(OrdenProduccion).where(OrdenProduccion.codigo == codigo))


def _en_proceso(db, referencia="YB-200", secuencia=1):
    o = s.crear_orden(db, ref(db, referencia), date.today() + timedelta(days=3), secuencia, 550, "jefe")
    s.cambiar_estado(db, o, "liberar_orden", "jefe")
    s.cambiar_estado(db, o, "iniciar", "jefe")
    return o


CANTINA = {"litros": 40, "acidez": 0.15, "densidad": 1.031, "grasa": 3.4, "solidos_totales": 12.0, "ph": 6.7}


def test_rechazos_por_causa_no_superan_los_no_conformes(db):
    o = _en_proceso(db)
    o.unidades_llenadas, o.unidades_buenas = 1000, 970
    s.registrar_rechazo(db, o, "peso_bajo", 20, "usuario", "calidad")
    with pytest.raises(s.ErrorNegocio, match="30 unidades no conformes"):
        s.registrar_rechazo(db, o, "sellado", 11, "usuario", "calidad")
    procesar(db, "rechazo", {"causa": "tapa", "cantidad": "4"}, "nodered")
    assert s.resumen_rechazos(o) == [
        {"causa": "peso_bajo", "nombre": s.CAUSAS_RECHAZO["peso_bajo"], "cantidad": 20},
        {"causa": "sin_clasificar", "nombre": "Sin clasificar", "cantidad": 6},
        {"causa": "tapa", "nombre": s.CAUSAS_RECHAZO["tapa"], "cantidad": 4},
    ]


def test_fases_en_orden_y_tiempo_de_ciclo(db):
    o = _en_proceso(db)
    t0 = datetime(2027, 1, 4, 8, 5)
    procesar(db, "fase", {"nombre": "leche_aprobada"}, "nodered", ts=t0)
    procesar(db, "fase", {"nombre": "pasteurizado"}, "nodered", ts=t0 + timedelta(minutes=119))
    procesar(db, "fase", {"nombre": "pasteurizado"}, "nodered", ts=t0 + timedelta(minutes=120))  # reenvío
    with pytest.raises(s.ErrorNegocio, match="anterior"):
        s.registrar_fase(db, o, "base_preparada", "usuario", "jefe")
    assert s.fase_actual(o) == "Pasteurizado" and len(o.fases) == 2
    o.envasado_inicio, o.envasado_fin = t0 + timedelta(minutes=420), t0 + timedelta(minutes=544)
    t = s.tiempos_fase(o)
    assert [f["minutos"] for f in t["fases"]] == [119, 301, 124]
    assert t["ciclo_min"] == 544


def test_recepcion_de_leche_por_cantina(db):
    prov = db.scalar(select(Proveedor).where(Proveedor.tipo == "leche"))
    cantinas = [CANTINA, {**CANTINA, "acidez": 0.20}, {**CANTINA, "antibioticos_negativo": False},
                {**CANTINA, "densidad": 1.027}]
    rec = recepcion.recibir_leche(db, prov, "TK-102", cantinas, "operador")
    r = recepcion.resumen(rec)
    assert (r["aceptadas"], r["litros_aceptados"], r["litros_rechazados"]) == (1, 40, 120)
    assert "Acidez 0,2 fuera de 0,13–0,18" in r["detalle"][1]["motivo"]
    assert "antibióticos" in r["detalle"][2]["motivo"]
    assert rec.lote.cantidad_disponible == 40 and rec.lote.estado == "aprobado"
    with pytest.raises(s.ErrorNegocio):
        recepcion.recibir_leche(db, prov, "TK-999", cantinas, "operador")


def test_el_lote_2_consume_la_leche_de_tk102(db):
    prov = db.scalar(select(Proveedor).where(Proveedor.tipo == "leche"))
    recepcion.recibir_leche(db, prov, "TK-102", [CANTINA] * 14, "operador")
    o = s.crear_orden(db, ref(db, "YV-150"), date.today() + timedelta(days=3), 2, 550, "jefe")
    s.cambiar_estado(db, o, "liberar_orden", "jefe")
    s.consumir_insumos(db, o, "operador")
    leche = [c for c in o.consumos if c.lote.material.codigo == "LECHE"]
    assert all(recepcion.recepcion_de_lote(db, c.lote.id).tanque == "TK-102" for c in leche)
    assert sum(c.cantidad for c in leche) == pytest.approx(550)
    gen = s.genealogia(db, o)
    assert any("TK-102 · 14 cantinas" in g["origen"] for g in gen["atras"])


def test_plan_semanal_sigue_el_ciclo_y_salta_el_domingo(db):
    lunes = date(2027, 1, 4)
    filas = planeacion.propuesta(db, lunes, 1, 12)
    assert [f["referencia"] for f in filas[:4]] == ["YB-200", "YB-200", "YV-150", "YB-200"]
    assert filas[-1]["fecha"] == date(2027, 1, 9) and all(f["fecha"].weekday() != 6 for f in filas)
    assert [f["dia_ciclo"] for f in filas[::2]] == [1, 2, 3, 4, 5, 1]
    creadas = planeacion.crear_plan(db, lunes, 1, 12, 550, "jefe")
    assert len(creadas) == 12
    # Después de los días 1..5 y 1 del ciclo, sigue el día 2.
    assert planeacion.siguiente_dia_ciclo(db) == 2
    with pytest.raises(s.ErrorNegocio, match="ya están programados"):
        planeacion.crear_plan(db, lunes, 1, 12, 550, "jefe")


def test_ordenes_de_compra_cubren_el_faltante_y_se_reciben(db):
    planeacion.crear_plan(db, date(2027, 1, 4), 1, 12, 550, "jefe")
    for l in db.scalars(select(LoteMaterial).where(LoteMaterial.codigo.like("CULTIVO-%"))):
        l.cantidad_disponible = 0
    antes = {f["codigo"]: f for f in s.requerimiento_materiales(db)}
    assert antes["CULTIVO"]["comprar"] == pytest.approx(antes["CULTIVO"]["requerido"])
    ocs = planeacion.generar_ordenes_compra(db, "compras")
    assert {oc.proveedor.tipo for oc in ocs} <= {"insumos", "envase"}
    despues = {f["codigo"]: f for f in s.requerimiento_materiales(db)}
    assert all(f["comprar"] == 0 for c, f in despues.items() if c != "LECHE")
    with pytest.raises(s.ErrorNegocio, match="cubren"):
        planeacion.generar_ordenes_compra(db, "compras")
    oc = ocs[0]
    planeacion.recibir_orden_compra(db, oc, "compras")
    assert oc.estado == "recibida" and all(l.lote and l.lote.estado == "aprobado" for l in oc.lineas)
    with pytest.raises(s.ErrorNegocio):
        planeacion.anular_orden_compra(db, oc, "compras", "ya llegó")


def test_reportes_por_turno_referencia_y_maquina(db):
    ayer = date.today() - timedelta(days=1)
    turnos = reportes.por_turno(db, ayer, date.today())
    assert {t["turno"] for t in turnos} == set(reportes.TURNOS.values())
    refs = {r["referencia"]: r for r in reportes.por_referencia(db, ayer, date.today())}
    assert refs["YB-200"]["lotes"] == 1 and refs["YB-200"]["margen_unidad"] > 0
    maquinas = {m["maquina"]: m for m in reportes.por_maquina(db)}
    assert maquinas["EMP-401"]["paradas"] == 2 and maquinas["LL-402"]["horas_periodo"] > 1.5


def test_api_de_las_nuevas_pantallas(cliente):
    entrar(cliente, "jefe")
    p = cliente.get("/api/plan/propuesta").json()
    assert len(p["lotes"]) == 12 and 1 <= p["dia_ciclo"] <= 5
    assert cliente.get("/api/reportes/produccion").status_code == 200
    assert cliente.post("/api/compras/ordenes/generar").status_code == 403  # el jefe no compra
    leche = cliente.get("/api/leche/recepciones").json()
    assert len(leche["recepciones"]) == 2 and leche["limites"]["acidez"]["max"] == 0.18
    r = cliente.post("/api/planta/eventos", headers=PLANTA, json={"tipo": "fase", "datos": {"nombre": "x"}})
    assert r.status_code == 404 or r.status_code == 422 or r.json()["registrado"]


def test_lote_despachado_por_completo_queda_cerrado(db):
    from app.models import Pedido
    o = orden(db, f"YB200-{date.today() - timedelta(days=1):%Y%m%d}-1")
    assert o.estado == "liberado"
    pedido = db.scalar(select(Pedido).where(Pedido.codigo == "PED-0001"))
    pedido.lineas[0].cantidad = o.unidades_buenas
    s.despachar_pedido(db, pedido, "gerencia")
    assert o.estado == "cerrado"


def test_aprobar_receta_exige_firma_electronica(cliente):
    entrar(cliente, "jefe")
    rid = next(r["id"] for r in cliente.get("/api/recetas").json() if r["referencia"] == "YB-200")
    nueva = cliente.post(f"/api/recetas/{rid}/nueva-version", json={"motivo": "Ajuste de azúcar"}).json()
    assert cliente.post(f"/api/recetas/{nueva['id']}/enviar_revision", json={}).status_code == 200
    entrar(cliente, "calidad")
    r = cliente.post(f"/api/recetas/{nueva['id']}/aprobar", json={"clave": "otra"})
    assert r.status_code == 422 and "Firma" in r.json()["detail"]
    r = cliente.post(f"/api/recetas/{nueva['id']}/aprobar", json={"clave": "demo2026"})
    assert r.json()["estado"] == "aprobada"
    assert cliente.post(f"/api/recetas/{nueva['id']}/liberar", json={}).json()["estado"] == "liberada"
