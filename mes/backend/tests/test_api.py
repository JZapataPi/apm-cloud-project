from datetime import date, timedelta

from conftest import PLANTA, entrar


def test_sin_sesion_pide_iniciar(cliente):
    assert cliente.get("/api/tablero").status_code == 401
    assert cliente.post("/api/auth/login", json={"usuario": "jefe", "clave": "mala"}).status_code == 401


def test_salud(cliente):
    assert cliente.get("/api/salud").json() == {"estado": "ok"}


def test_permisos_por_rol(cliente):
    entrar(cliente, "operador")
    r = cliente.post("/api/ordenes", json={"referencia": "YB-200", "fecha": "2027-01-04", "secuencia": 1})
    assert r.status_code == 403
    assert cliente.get("/api/auditoria").status_code == 403
    assert "ordenes_operar" in cliente.get("/api/auth/yo").json()["permisos"]


def test_flujo_completo_de_un_lote(cliente):
    entrar(cliente, "jefe")
    # Mañana: las calibraciones de la semilla están vigentes y no choca con el programa de hoy.
    manana = date.today() + timedelta(days=1)
    r = cliente.post("/api/ordenes", json={"referencia": "YV-300", "fecha": str(manana), "secuencia": 1,
                                           "litros_leche": 500})
    assert r.status_code == 200, r.text
    codigo = r.json()["codigo"]
    assert codigo == f"YV300-{manana:%Y%m%d}-1"
    for accion in ("liberar_orden", "iniciar", "consumir"):
        assert cliente.post(f"/api/ordenes/{codigo}/acciones/{accion}").status_code == 200

    # Node-RED consulta la orden activa y reporta datos de planta.
    activa = cliente.get("/api/planta/orden-activa", headers=PLANTA).json()
    assert activa["codigo"] == codigo and activa["receta_control"]["numero_receta_plc"] == 3
    for tipo, datos in [("maquina", {"encendida": True}), ("conteo_llenadas", {"valor": 2054}),
                        ("conteo_buenas", {"valor": 2030}), ("medicion", {"nombre": "temp_pasteurizacion_min", "valor": 86}),
                        ("medicion", {"nombre": "sostenimiento_min", "valor": 7}),
                        ("medicion", {"nombre": "ph_corte", "valor": 4.55}),
                        ("medicion", {"nombre": "temp_envasado", "valor": 16})]:
        r = cliente.post("/api/planta/eventos", headers=PLANTA, json={"tipo": tipo, "datos": datos})
        assert r.json()["registrado"], r.text
    assert cliente.post(f"/api/ordenes/{codigo}/acciones/terminar_envasado").status_code == 200

    entrar(cliente, "calidad")
    assert cliente.post(f"/api/ordenes/{codigo}/liberar-lote").status_code == 422  # falta la acidez
    cliente.post(f"/api/ordenes/{codigo}/mediciones", json={"nombre": "acidez_th", "valor": 84})
    lote = cliente.post(f"/api/ordenes/{codigo}/liberar-lote").json()
    assert lote["estado"] == "liberado" and lote["unidades_buenas"] == 2030

    entrar(cliente, "gerencia")
    clientes = cliente.get("/api/catalogos").json()["clientes"]
    p = cliente.post("/api/pedidos", json={"cliente_id": clientes[0]["id"], "fecha_entrega": str(date.today()),
                                           "lineas": [{"referencia": "YV-300", "cantidad": 2000}]}).json()
    despachado = cliente.post(f"/api/pedidos/{p['id']}/despachar").json()
    assert despachado["estado"] == "despachado"
    assert despachado["lineas"][0]["lotes"] == [{"lote": codigo, "cantidad": 2000}]
    csv = cliente.get("/api/pedidos/exportar.csv").text
    assert codigo in csv

    gen = cliente.get(f"/api/ordenes/{codigo}").json()["genealogia"]
    assert gen["adelante"][0]["cantidad"] == 2000 and len(gen["atras"]) >= 10


def test_api_de_planta_exige_clave(cliente):
    assert cliente.get("/api/planta/orden-activa").status_code == 401
    assert cliente.get("/api/planta/orden-activa", headers={"X-API-Key": "otra"}).status_code == 401
    r = cliente.post("/api/planta/eventos", headers=PLANTA, json={"tipo": "conteo_llenadas", "datos": {"valor": 5},
                                                                  "mensaje_id": "x1"})
    assert r.json() == {"registrado": True, "duplicado": False}
    r = cliente.post("/api/planta/eventos", headers=PLANTA, json={"tipo": "conteo_llenadas", "datos": {"valor": 5},
                                                                  "mensaje_id": "x1"})
    assert r.json() == {"registrado": False, "duplicado": True}


def test_acceso_libre_y_api_de_planta_sin_clave(cliente, monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "acceso_libre", True)
    monkeypatch.setattr(get_settings(), "api_key", "")
    modo = cliente.get("/api/auth/modo").json()
    assert modo["acceso_libre"] and {u["usuario"] for u in modo["usuarios"]} >= {"admin", "jefe", "calidad"}
    assert cliente.post("/api/auth/login", json={"usuario": "calidad"}).status_code == 200
    assert cliente.get("/api/auth/yo").json()["usuario"] == "calidad"
    assert cliente.post("/api/auth/login", json={"usuario": "nadie"}).status_code == 401
    assert cliente.get("/api/planta/orden-activa").status_code == 200  # sin X-API-Key


def test_planta_en_vivo_sin_tablas_del_scada(cliente):
    entrar(cliente, "jefe")
    r = cliente.get("/api/scada/resumen").json()
    assert r["disponible"] is False and "SCADA" in r["motivo"]
