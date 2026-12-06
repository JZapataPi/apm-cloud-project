import json
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select

from app import servicios as s
from app.integracion import procesar
from app.models import Instrumento, LoteMaterial, OrdenProduccion, Pedido, RecetaMaestra, Referencia


def ref(db, codigo):
    return db.scalar(select(Referencia).where(Referencia.codigo == codigo))


def test_codigo_de_lote_sigue_la_convencion(db):
    assert s.codigo_lote(ref(db, "YV-150"), date(2027, 9, 20), 2) == "YV150-20270920-2"


def test_receta_de_control_escala_con_la_leche(db):
    receta = s.receta_liberada(db, ref(db, "YB-200").id)
    rc = s.receta_control(receta, 500)
    azucar = next(i for i in rc["ingredientes"] if i["material"] == "AZUCAR")
    assert azucar["cantidad"] == pytest.approx(75.7 * 500 / 550, abs=1e-3)
    assert rc["unidades_plan"] == round(3079 * 500 / 550)
    assert rc["numero_receta_plc"] == 1


def test_lote_fuera_de_rango_de_leche(db):
    with pytest.raises(s.ErrorNegocio):
        s.crear_orden(db, ref(db, "YB-200"), date(2027, 1, 4), 1, 600, "jefe")


def test_no_se_repite_el_codigo_de_lote(db):
    s.crear_orden(db, ref(db, "YB-200"), date(2027, 1, 4), 1, 550, "jefe")
    with pytest.raises(s.ErrorNegocio, match="Ya existe"):
        s.crear_orden(db, ref(db, "YB-200"), date(2027, 1, 4), 1, 550, "jefe")


def test_consumo_fefo_usa_primero_el_lote_que_vence_antes(db):
    o = s.crear_orden(db, ref(db, "YB-200"), date(2027, 1, 4), 1, 550, "jefe")
    lotes_azucar = db.scalars(select(LoteMaterial).where(LoteMaterial.codigo.like("AZUCAR-DEMO-%"),
                                                         LoteMaterial.cantidad_disponible > 0)
                              .order_by(LoteMaterial.vencimiento)).all()
    primero_antes = lotes_azucar[0].cantidad_disponible
    s.consumir_insumos(db, o, "operador")
    consumo_azucar = [c for c in o.consumos if c.lote.material.codigo == "AZUCAR"]
    assert consumo_azucar[0].lote.id == lotes_azucar[0].id
    assert lotes_azucar[0].cantidad_disponible == pytest.approx(max(primero_antes - 75.7, 0), abs=1e-6)
    with pytest.raises(s.ErrorNegocio):
        s.consumir_insumos(db, o, "operador")


def test_sin_inventario_no_consume(db):
    for l in db.scalars(select(LoteMaterial).where(LoteMaterial.codigo.like("CULTIVO-%"))):
        l.cantidad_disponible = 0
    o = s.crear_orden(db, ref(db, "YB-200"), date(2027, 1, 4), 1, 550, "jefe")
    with pytest.raises(s.ErrorNegocio, match="Cultivo"):
        s.consumir_insumos(db, o, "operador")
    assert o.consumos == []


def test_oee_es_disponibilidad_por_rendimiento_por_calidad(db):
    o = s.crear_orden(db, ref(db, "YB-200"), date(2027, 1, 4), 1, 550, "jefe")
    o.envasado_inicio = datetime(2027, 1, 4, 15, 0)
    o.envasado_fin = o.envasado_inicio + timedelta(minutes=100)
    o.minutos_parada = 10
    o.unidades_llenadas, o.unidades_buenas = 2430, 2400
    r = s.calcular_oee(o)
    assert r.disponibilidad == pytest.approx(0.9)
    assert r.rendimiento == pytest.approx(2430 / (30 * 90))
    assert r.calidad == pytest.approx(2400 / 2430)
    assert r.oee == pytest.approx(0.9 * 0.9 * 2400 / 2430)


def _orden_envasada(db, secuencia=1, **mediciones):
    # Mañana: no choca con el programa de hoy de la semilla y las calibraciones están vigentes.
    o = s.crear_orden(db, ref(db, "YB-200"), date.today() + timedelta(days=1), secuencia, 550, "jefe")
    s.cambiar_estado(db, o, "liberar_orden", "jefe")
    s.cambiar_estado(db, o, "iniciar", "jefe")
    s.consumir_insumos(db, o, "operador")
    o.unidades_llenadas, o.unidades_buenas = 3079, 3040
    for k, v in mediciones.items():
        setattr(o, k, v)
    s.cambiar_estado(db, o, "terminar_envasado", "operador")
    return o


def test_no_libera_sin_todos_los_puntos_criticos(db):
    o = _orden_envasada(db, temp_pasteurizacion_min=84.0, sostenimiento_min=7, ph_corte=4.5, acidez_th=85,
                        temp_envasado=18)
    with pytest.raises(s.ErrorNegocio, match="Pasteurización"):
        s.liberar_lote(db, o, "calidad")


def test_liberar_crea_el_lote_de_producto_y_retener_lo_bloquea(db):
    o = _orden_envasada(db, temp_pasteurizacion_min=86.5, sostenimiento_min=7, ph_corte=4.5, acidez_th=85,
                        temp_envasado=18)
    pt = s.liberar_lote(db, o, "calidad")
    assert (pt.codigo, pt.cantidad_disponible, pt.estado) == (o.codigo, 3040, "aprobado")
    assert pt.vencimiento == o.fecha + timedelta(days=21)
    with pytest.raises(s.ErrorNegocio):
        s.retener_lote(db, o, "calidad", "  ")
    s.retener_lote(db, o, "calidad", "Reclamo de cliente")
    assert (o.estado, pt.estado) == ("retenido", "retenido")


def test_despacho_fefo_y_stock_insuficiente(db):
    pedido = db.scalar(select(Pedido).where(Pedido.codigo == "PED-0001"))
    pedido.lineas[0].cantidad = 10**6
    with pytest.raises(s.ErrorNegocio, match="No hay producto liberado"):
        s.despachar_pedido(db, pedido, "gerencia")
    pedido.lineas[0].cantidad = 1000
    despachos = s.despachar_pedido(db, pedido, "gerencia")
    assert sum(d.cantidad for d in despachos) == 1000
    assert pedido.estado == "despachado"


def test_mensajes_de_planta_y_duplicados(db):
    o = _orden_envasada(db)
    o.estado = "en_proceso"
    t0 = datetime(2027, 1, 4, 15, 0)
    procesar(db, "maquina", {"encendida": "true"}, "nodered", "a1", ts=t0)
    procesar(db, "maquina", {"encendida": "false"}, "nodered", "a2", ts=t0 + timedelta(minutes=30))
    procesar(db, "maquina", {"encendida": "true"}, "nodered", "a3", ts=t0 + timedelta(minutes=42))
    assert procesar(db, "maquina", {"encendida": "true"}, "nodered", "a3") is None  # duplicado
    procesar(db, "conteo_llenadas", {"valor": "1500"}, "nodered")
    procesar(db, "medicion", {"nombre": "ph_corte", "valor": "4,52"}, "nodered")
    assert o.envasado_inicio == t0
    assert o.minutos_parada == pytest.approx(12)
    assert (o.unidades_llenadas, o.ph_corte) == (1500, 4.52)
    with pytest.raises(s.ErrorNegocio):
        procesar(db, "desconocido", {}, "nodered")


def test_nueva_version_y_aprobacion_de_receta(db):
    actual = s.receta_liberada(db, ref(db, "YV-300").id)
    with pytest.raises(s.ErrorNegocio, match="motivo"):
        s.nueva_version(db, actual, "jefe", " ")
    nueva = s.nueva_version(db, actual, "jefe", "Menos azúcar")
    assert (nueva.version, nueva.estado, len(nueva.ingredientes)) == (2, "en_elaboracion", len(actual.ingredientes))
    with pytest.raises(s.ErrorNegocio):
        s.cambiar_estado_receta(db, nueva, "aprobar", "calidad")  # primero va a revisión
    s.cambiar_estado_receta(db, nueva, "enviar_revision", "jefe")
    with pytest.raises(s.ErrorNegocio, match="observaciones"):
        s.cambiar_estado_receta(db, nueva, "devolver", "calidad")
    s.cambiar_estado_receta(db, nueva, "aprobar", "calidad")
    # Aprobada, pero todavía no genera órdenes: la versión liberada sigue siendo la anterior.
    assert s.receta_liberada(db, ref(db, "YV-300").id).id == actual.id
    s.cambiar_estado_receta(db, nueva, "liberar", "jefe")
    assert (actual.estado, nueva.estado, nueva.aprobada_por) == ("obsoleta", "liberada", "calidad")
    assert s.receta_liberada(db, ref(db, "YV-300").id).id == nueva.id


def test_requerimiento_de_materiales_suma_las_ordenes_programadas(db):
    filas = {f["codigo"]: f for f in s.requerimiento_materiales(db)}
    programadas = db.scalars(select(OrdenProduccion).where(OrdenProduccion.estado == "programada")).all()
    leche = sum(next(i["cantidad"] for i in json.loads(o.receta_control)["ingredientes"] if i["material"] == "LECHE")
                for o in programadas)
    assert filas["LECHE"]["requerido"] == pytest.approx(leche)


def test_conteo_de_otra_maquina_no_cambia_la_orden(db):
    o = _orden_envasada(db)  # YB-200: bolsas
    o.estado = "en_proceso"
    procesar(db, "conteo_llenadas", {"valor": 120, "envase": "bolsas"}, "nodered")
    ev = procesar(db, "conteo_llenadas", {"valor": 9999, "envase": "vasos"}, "nodered")
    assert o.unidades_llenadas == 120
    assert ev.orden_id is None


BUENO = dict(temp_pasteurizacion_min=86.5, sostenimiento_min=7, ph_corte=4.5, acidez_th=85, temp_envasado=18)


def test_lote_2_exige_curva_de_enfriamiento(db):
    o = _orden_envasada(db, secuencia=2, **BUENO)
    with pytest.raises(s.ErrorNegocio, match="Enfriamiento del lote 2"):
        s.liberar_lote(db, o, "calidad")
    o.temp_enfriamiento_4h = 14.0
    assert s.liberar_lote(db, o, "calidad").estado == "aprobado"


def test_sostenimiento_fuera_de_rango_no_libera(db):
    o = _orden_envasada(db, **{**BUENO, "sostenimiento_min": 3})
    with pytest.raises(s.ErrorNegocio, match="Sostenimiento"):
        s.liberar_lote(db, o, "calidad")


def test_calibracion_vencida_bloquea_y_verificar_la_renueva(db):
    o = _orden_envasada(db, **BUENO)
    ck = db.scalar(select(Instrumento).where(Instrumento.tag == "CK-401"))
    ck.vence = o.fecha - timedelta(days=1)
    with pytest.raises(s.ErrorNegocio, match="calibración vigente"):
        s.liberar_lote(db, o, "calidad")
    # La controladora de vasos no aplica a un lote de bolsas.
    db.scalar(select(Instrumento).where(Instrumento.tag == "CK-402")).vence = o.fecha - timedelta(days=30)
    s.verificar_instrumento(db, ck, date.today(), "calidad")
    assert ck.vence == date.today() + timedelta(days=1) == o.fecha
    assert s.liberar_lote(db, o, "calidad").estado == "aprobado"


def test_no_se_libera_una_orden_sin_inventario(db):
    for l in db.scalars(select(LoteMaterial).where(LoteMaterial.codigo.like("BOLSA-200-%"))):
        l.cantidad_disponible = 0
    o = s.crear_orden(db, ref(db, "YB-200"), date(2027, 1, 4), 1, 550, "jefe")
    with pytest.raises(s.ErrorNegocio, match="bolsa"):
        s.cambiar_estado(db, o, "liberar_orden", "jefe")
    assert o.estado == "programada"


def test_paradas_de_planta_y_apagado_final(db):
    o = s.crear_orden(db, ref(db, "YV-150"), date(2027, 1, 4), 1, 550, "jefe")
    s.cambiar_estado(db, o, "liberar_orden", "jefe")
    s.cambiar_estado(db, o, "iniciar", "jefe")
    t0 = datetime(2027, 1, 4, 10, 0)
    procesar(db, "maquina", {"encendida": True}, "nodered", ts=t0)
    procesar(db, "maquina", {"encendida": False}, "nodered", ts=t0 + timedelta(minutes=20))
    procesar(db, "maquina", {"encendida": True}, "nodered", ts=t0 + timedelta(minutes=27))
    procesar(db, "maquina", {"encendida": False}, "nodered", ts=t0 + timedelta(minutes=117))
    assert [p.minutos for p in o.paradas] == [pytest.approx(7), None]
    assert o.paradas[0].maquina == "LL-402" and o.paradas[0].causa == "sin_clasificar"
    s.cambiar_estado(db, o, "terminar_envasado", "operador")
    # El apagado al final del lote marca el fin del envasado; no es una parada.
    assert len(o.paradas) == 1 and o.envasado_fin == t0 + timedelta(minutes=117)
    s.clasificar_parada(db, o.paradas[0], "limpieza", "atasco de tapas", "operador")
    s.registrar_parada(db, o, 4, "ajuste", "", "operador")
    assert o.minutos_parada == pytest.approx(11)
    with pytest.raises(s.ErrorNegocio):
        s.registrar_parada(db, o, 4, "inventada", "", "operador")


def test_indicadores_tienen_meta_y_pareto_de_paradas(db):
    ind = s.indicadores(db)
    filas = {f["clave"]: f for f in ind["filas"]}
    assert filas["oee"]["meta"] == 0.82 and filas["no_conforme"]["sentido"] == "menor"
    assert filas["oee"]["valor"] is not None
    assert ind["paradas_por_causa"][0]["minutos"] >= ind["paradas_por_causa"][-1]["minutos"]
    assert {p["causa"] for p in ind["paradas_por_causa"]} >= {"ajuste", "falla_mecanica"}
