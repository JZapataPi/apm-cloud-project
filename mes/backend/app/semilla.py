"""Datos iniciales de la planta La Hacienda.

Las fórmulas, parámetros y referencias salen del documento «Recetas y lotes de
la línea de yogur» del repositorio Cremia-Automations (secciones 4.1, 5.1 y 5.3).
Los costos de los insumos son de referencia para la demostración.
"""
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import (
    Cliente,
    Instrumento,
    Material,
    FaseLote,
    Parada,
    Rechazo,
    Pedido,
    PedidoLinea,
    Proveedor,
    RecetaIngrediente,
    RecetaMaestra,
    RecetaParametro,
    Referencia,
    Usuario,
)
from .seguridad import hash_clave
from . import recepcion
from . import servicios as s

MATERIALES = [
    # codigo, nombre, categoria, unidad, costo COP por unidad, vida útil en días
    ("LECHE", "Leche cruda", "leche", "L", 2100, 2),
    ("AZUCAR", "Azúcar refinado", "insumo", "kg", 4200, 365),
    ("ESTAB", "Estabilizante", "insumo", "kg", 45000, 365),
    ("LPOLVO", "Leche en polvo descremada", "insumo", "kg", 17000, 365),
    ("CULTIVO", "Cultivo láctico DVS", "insumo", "kg", 1200000, 180),
    ("SAB-FRESA", "Saborizante de fresa", "insumo", "kg", 38000, 365),
    ("SAB-MORA", "Saborizante de mora", "insumo", "kg", 38000, 365),
    ("SAB-MELOC", "Saborizante de melocotón", "insumo", "kg", 38000, 365),
    ("COLORANTE", "Colorante", "insumo", "kg", 42000, 365),
    ("FRUTA-MORA", "Preparado de mora", "insumo", "kg", 8500, 90),
    ("FRUTA-MELOC", "Trozos de melocotón", "insumo", "kg", 10500, 90),
    ("BOLSA-200", "Película para bolsa de 200 ml", "envase", "und", 28, 720),
    ("VASO-150", "Vaso de 150 ml", "envase", "und", 95, 720),
    ("VASO-300", "Vaso de 300 ml", "envase", "und", 140, 720),
    ("TAPA", "Tapa termosellable", "envase", "und", 22, 720),
    ("CAJA-24", "Caja para 24 vasos", "envase", "und", 1100, 720),
    ("CAJA-20", "Caja para 20 vasos", "envase", "und", 1100, 720),
    ("PT-YB-200", "Yogur bebible fresa, bolsa de 200 ml", "producto", "und", 0, 21),
    ("PT-YV-150", "Yogur con mora, vaso de 150 ml", "producto", "und", 0, 21),
    ("PT-YV-300", "Yogur con trozos de melocotón, vaso de 300 ml", "producto", "und", 0, 21),
]

REFERENCIAS = [
    # codigo, nombre, receta PLC, ml, unidades por lote, u/min, por empaque, empaque, máquina, precio
    ("YB-200", "Yogur bebible de fresa en bolsa de 200 ml", 1, 200, 3079, 30, 120, "canasta", "EMP-401", 1200),
    ("YV-150", "Yogur con preparado de mora en vaso de 150 ml", 2, 150, 4369, 45, 24, "caja", "LL-402", 1500),
    ("YV-300", "Yogur con trozos de melocotón en vaso de 300 ml", 3, 300, 2260, 35, 20, "caja", "LL-402", 2900),
]

# Ingredientes por lote de 550 L de leche (Recetas y lotes, tabla 4.1)
FORMULAS = {
    "YB-200": [("LECHE", 550), ("AZUCAR", 75.7), ("ESTAB", 0.206), ("LPOLVO", 5.7), ("CULTIVO", 0.007),
               ("SAB-FRESA", 0.206), ("COLORANTE", 0.110), ("BOLSA-200", 3079)],
    "YV-150": [("LECHE", 550), ("AZUCAR", 63.1), ("ESTAB", 0.412), ("LPOLVO", 7.1), ("CULTIVO", 0.007),
               ("SAB-MORA", 0.206), ("COLORANTE", 0.090), ("FRUTA-MORA", 57.2), ("VASO-150", 4369),
               ("TAPA", 4369), ("CAJA-24", 183)],
    "YV-300": [("LECHE", 550), ("AZUCAR", 56.7), ("ESTAB", 0.412), ("LPOLVO", 7.1), ("CULTIVO", 0.007),
               ("SAB-MELOC", 0.206), ("COLORANTE", 0.060), ("FRUTA-MELOC", 88.8), ("VASO-300", 2260),
               ("TAPA", 2260), ("CAJA-20", 113)],
}


def parametros(ref: str) -> list[tuple[str, str, str, str]]:
    """Parámetros por fase (Recetas y lotes, tablas 5.1 y 5.3)."""
    bolsa = ref == "YB-200"
    p = [
        ("PU1 Recepción y carga", "Volumen de leche", "550", "L"),
        ("PU2 Preparación", "Precalentamiento", "25", "°C"),
        ("PU2 Preparación", "Temperatura de homogeneización", "62", "°C"),
        ("PU2 Preparación", "Presión de homogeneización", "150–200", "bar"),
        ("PU2 Preparación", "Recirculación por H-301", "45", "min"),
        ("PU2 Preparación", "Temperatura de pasteurización", "87", "°C"),
        ("PU2 Preparación", "Sostenimiento (85 °C o más)", "7", "min"),
        ("PU2 Preparación", "Enfriamiento a inoculación", "43", "°C"),
        ("PU3 Fermentación", "Temperatura de incubación", "43", "°C"),
        ("PU3 Fermentación", "pH de corte (lote 1 / lote 2)", "4,5 / 4,6", ""),
        ("PU3 Fermentación", "Tiempo máximo de incubación", "300", "min"),
        ("PU4 Acondicionamiento", "Agitación tras la incubación", "30–40" if bolsa else "15–20", "rpm"),
        ("PU4 Acondicionamiento", "Temperatura de salida de E-301", "15–20", "°C"),
        ("PU5 Envasado", "Volumen nominal", {"YB-200": "200", "YV-150": "150", "YV-300": "300"}[ref], "ml"),
        ("PU5 Envasado", "Velocidad nominal", {"YB-200": "30", "YV-150": "45", "YV-300": "35"}[ref],
         "bolsas/min" if bolsa else "vasos/min"),
    ]
    if not bolsa:
        p.append(("PU5 Envasado", "Fruta dosificada en línea", "8" if ref == "YV-150" else "12", "%"))
    return p


# Plan de calibración (documento de equipos e instrumentación, sección 10). Los críticos
# vigilan un punto crítico de control: con la calibración vencida, el lote no se libera.
# (tag, descripción, crítico, máquina, frecuencia en días)
INSTRUMENTOS = [
    ("TT-301", "Temperatura del producto en T-301 (pasteurización y enfriamiento del lote 2)", True, None, 30),
    ("AT-301", "pH en línea de T-301 (fin de la incubación)", True, None, 7),
    ("TT-302", "Temperatura a la salida del enfriador E-301", True, None, 90),
    ("TT-303", "Temperatura del tanque pulmón T-302 (envasado)", True, None, 90),
    ("TT-501", "Temperatura del cuarto frío CF-501", True, None, 90),
    ("CK-401", "Controladora de peso de bolsas", True, "EMP-401", 1),
    ("CK-402", "Controladora de peso de vasos", True, "LL-402", 1),
    ("TT-102", "Temperatura de la leche del lote 2 en TK-102", False, None, 90),
    ("PT-302", "Presión del homogeneizador H-301", False, None, 180),
]

USUARIOS = [
    ("admin", "Administrador Cremia", "admin"),
    ("gerencia", "Gerencia La Hacienda", "gerencia"),
    ("jefe", "Jefe de producción", "jefe_produccion"),
    ("calidad", "Analista de calidad", "calidad"),
    ("operador", "Operador de preparación", "operador"),
    ("compras", "Compras y bodega", "compras"),
]


def cargar(db: Session) -> bool:
    """Carga los datos iniciales si la base está vacía. Devuelve True si cargó algo."""
    if db.scalar(select(Usuario).limit(1)):
        return False
    cfg = get_settings()
    for usuario, nombre, rol in USUARIOS:
        clave = cfg.admin_password if usuario == "admin" else cfg.demo_password
        db.add(Usuario(usuario=usuario, nombre=nombre, rol=rol, hash_clave=hash_clave(clave)))

    hoy = date.today()
    for tag, desc, critico, maquina, frec in INSTRUMENTOS:
        # Verificados hace un tercio de su periodo; PT-302 queda por vencer para que se vea la alerta.
        ultima = hoy - timedelta(days=frec - 5 if tag == "PT-302" else frec // 3)
        db.add(Instrumento(tag=tag, descripcion=desc, critico=critico, maquina=maquina, frecuencia_dias=frec,
                           ultima_calibracion=ultima, vence=ultima + timedelta(days=frec)))

    mats = {}
    for codigo, nombre, cat, unidad, costo, vida in MATERIALES:
        mats[codigo] = Material(codigo=codigo, nombre=nombre, categoria=cat, unidad=unidad, costo_unitario=costo,
                                vida_util_dias=vida)
        db.add(mats[codigo])

    prov_leche = Proveedor(nombre="Asociación de ganaderos de Guasca", tipo="leche")
    prov_ins = Proveedor(nombre="Distribuidora de insumos lácteos", nit="900123456-1", tipo="insumos")
    prov_env = Proveedor(nombre="Empaques Andinos", nit="900654321-2", tipo="envase")
    db.add_all([prov_leche, prov_ins, prov_env])
    clientes = [Cliente(nombre="Supermercados del Centro", nit="800111222-3", ciudad="Bogotá"),
                Cliente(nombre="Distribuidora Sabana", nit="800333444-5", ciudad="Chía"),
                Cliente(nombre="Tiendas de barrio Guasca", nit="", ciudad="Guasca")]
    db.add_all(clientes)

    refs = {}
    for codigo, nombre, nrec, ml, und, vel, emp_n, emp, maq, precio in REFERENCIAS:
        refs[codigo] = Referencia(codigo=codigo, nombre=nombre, numero_receta_plc=nrec, volumen_ml=ml,
                                  unidades_por_lote=und, velocidad_nominal=vel, unidades_por_empaque=emp_n,
                                  empaque=emp, maquina=maq, precio=precio, material=mats[f"PT-{codigo}"])
        db.add(refs[codigo])
    db.flush()

    for codigo, formula in FORMULAS.items():
        r = RecetaMaestra(referencia=refs[codigo], version=1, estado="aprobada", creada_por="admin",
                          aprobada_por="calidad", fecha_aprobacion=datetime(2027, 5, 3, 9, 0),
                          notas="Versión inicial validada en el arranque con producto (EDT 1.8.3).")
        r.ingredientes = [RecetaIngrediente(material=mats[m], cantidad=c) for m, c in formula]
        r.parametros = [RecetaParametro(orden=i, fase=f, nombre=n, valor=v, unidad=u)
                        for i, (f, n, v, u) in enumerate(parametros(codigo))]
        db.add(r)
    db.flush()

    if cfg.seed_demo:
        _datos_demo(db, mats, refs, prov_leche, prov_ins, prov_env, clientes)
    db.commit()
    return True


def _datos_demo(db, mats, refs, prov_leche, prov_ins, prov_env, clientes):
    """Inventario, dos lotes del día anterior y un pedido, para mostrar la plataforma funcionando."""
    hoy = date.today()
    proveedor = {"leche": prov_leche, "insumo": prov_ins, "envase": prov_env}
    cantidades = {"LECHE": 2200, "AZUCAR": 1500, "ESTAB": 10, "LPOLVO": 150, "CULTIVO": 0.2, "SAB-FRESA": 5,
                  "SAB-MORA": 5, "SAB-MELOC": 5, "COLORANTE": 5, "FRUTA-MORA": 400, "FRUTA-MELOC": 400,
                  "BOLSA-200": 40000, "VASO-150": 30000, "VASO-300": 20000, "TAPA": 50000, "CAJA-24": 1500,
                  "CAJA-20": 1000}
    for codigo, cant in cantidades.items():
        m = mats[codigo]
        # Dos lotes por material, con vencimientos distintos, para que se vea el FEFO.
        for k, frac in enumerate((0.4, 0.6)):
            venc = hoy + timedelta(days=max(m.vida_util_dias // (2 - k), 1))
            s.recibir_lote(db, m, round(cant * frac, 3), venc, proveedor[m.categoria].id, "compras",
                           codigo=f"{codigo}-DEMO-{k + 1}")

    ayer = hoy - timedelta(days=1)
    # Lote 1 de ayer: bolsas, liberado por calidad.
    o1 = s.crear_orden(db, refs["YB-200"], ayer, 1, 550, "jefe")
    for accion in ("liberar_orden", "iniciar"):
        s.cambiar_estado(db, o1, accion, "jefe")
    s.consumir_insumos(db, o1, "operador")
    inicio = datetime.combine(ayer, datetime.min.time()).replace(hour=15, minute=5)
    o1.envasado_inicio, o1.envasado_fin, o1.minutos_parada = inicio, inicio + timedelta(minutes=124), 9.9
    o1.unidades_llenadas, o1.unidades_buenas, o1.empaques = 3079, 3033, 26
    for minuto, duracion, causa in ((38, 6.4, "ajuste"), (91, 3.5, "falta_material")):
        t = inicio + timedelta(minutes=minuto)
        db.add(Parada(orden=o1, maquina="EMP-401", inicio=t, fin=t + timedelta(minutes=duracion), causa=causa,
                      clasificada_por="operador"))
    # Programa del lote 1 (Recetas y lotes, 7.4): carga a las 8:05 y envasado de 15:05 a 17:10.
    for minuto, fase in ((0, "leche_aprobada"), (24, "base_preparada"), (119, "pasteurizado"),
                         (389, "fermentado_conforme"), (419, "acondicionado")):
        db.add(FaseLote(orden=o1, fase=fase, ts=inicio.replace(hour=8, minute=5) + timedelta(minutes=minuto)))
    db.add_all([Rechazo(orden=o1, causa="peso_bajo", cantidad=28, origen="planta", ts=inicio + timedelta(minutes=40)),
                Rechazo(orden=o1, causa="sellado", cantidad=12, origen="usuario", usuario="calidad",
                        ts=inicio + timedelta(minutes=90))])
    o1.temp_pasteurizacion_min, o1.sostenimiento_min, o1.ph_corte, o1.acidez_th, o1.temp_envasado = 86.4, 7.2, 4.5, 84, 17.5
    s.cambiar_estado(db, o1, "terminar_envasado", "operador")
    s.liberar_lote(db, o1, "calidad")

    # Lote 2 de ayer: vasos de 150 ml, envasado y pendiente de liberación.
    o2 = s.crear_orden(db, refs["YV-150"], ayer, 2, 550, "jefe")
    for accion in ("liberar_orden", "iniciar"):
        s.cambiar_estado(db, o2, accion, "jefe")
    s.consumir_insumos(db, o2, "operador")
    inicio2 = datetime.combine(hoy, datetime.min.time()).replace(hour=10)
    o2.envasado_inicio, o2.envasado_fin, o2.minutos_parada = inicio2, inicio2 + timedelta(minutes=117), 9.4
    o2.unidades_llenadas, o2.unidades_buenas, o2.empaques = 4369, 4303, 179
    for minuto, duracion, causa in ((25, 5.2, "falla_mecanica"), (70, 4.2, "sin_clasificar")):
        t = inicio2 + timedelta(minutes=minuto)
        db.add(Parada(orden=o2, maquina="LL-402", inicio=t, fin=t + timedelta(minutes=duracion), causa=causa))
    o2.temp_pasteurizacion_min, o2.sostenimiento_min, o2.ph_corte, o2.temp_envasado = 86.9, 7.0, 4.6, 14.2
    o2.temp_enfriamiento_4h = 13.8
    # Lote 2: carga a las 15:45, incubación nocturna, acidez confirmada a las 7:00 y envasado a las 10:00.
    carga2 = datetime.combine(ayer, datetime.min.time()).replace(hour=15, minute=45)
    for ts, fase in ((carga2, "leche_aprobada"), (carga2 + timedelta(minutes=24), "base_preparada"),
                     (carga2 + timedelta(minutes=119), "pasteurizado"),
                     (inicio2.replace(hour=7, minute=0), "fermentado_conforme"),
                     (inicio2.replace(hour=7, minute=25), "acondicionado")):
        db.add(FaseLote(orden=o2, fase=fase, ts=ts))
    db.add_all([Rechazo(orden=o2, causa="peso_bajo", cantidad=30, origen="planta", ts=inicio2 + timedelta(minutes=30)),
                Rechazo(orden=o2, causa="tapa", cantidad=22, origen="planta", ts=inicio2 + timedelta(minutes=60)),
                Rechazo(orden=o2, causa="peso_alto", cantidad=14, origen="planta", ts=inicio2 + timedelta(minutes=80))])

    # Leche de hoy: 14 cantinas a TK-101 (lote 1) y 14 a TK-102 (lote 2); una cantina con antibióticos.
    manana = datetime.combine(hoy, datetime.min.time()).replace(hour=7, minute=20)
    for tanque, rechazada in (("TK-101", None), ("TK-102", 9)):
        cantinas = [{"numero": i, "litros": 40, "acidez": 0.14 + (i % 4) * 0.01, "densidad": 1.030 + (i % 3) * 0.001,
                     "grasa": 3.3 + (i % 5) * 0.1, "solidos_totales": 11.8 + (i % 4) * 0.2, "ph": 6.65 + (i % 3) * 0.05,
                     "antibioticos_negativo": i != rechazada} for i in range(1, 15)]
        recepcion.recibir_leche(db, prov_leche, tanque, cantinas, "operador", fecha=manana)
    s.cambiar_estado(db, o2, "terminar_envasado", "operador")

    # Programa de hoy.
    s.crear_orden(db, refs["YB-200"], hoy, 1, 550, "jefe")
    s.crear_orden(db, refs["YV-300"], hoy, 2, 520, "jefe")

    pedido = Pedido(codigo="PED-0001", cliente=clientes[0], fecha=hoy, fecha_entrega=hoy + timedelta(days=1))
    pedido.lineas = [PedidoLinea(referencia=refs["YB-200"], cantidad=1200)]
    db.add(pedido)
