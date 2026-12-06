# Cremia MES/ERP

Plataforma de ejecución de manufactura y planeación de recursos de la línea de
yogur de La Hacienda. Corre en tres contenedores, separados del SCADA:

| Contenedor | Qué hace | Puerto |
|---|---|---|
| `postgres` | PostgreSQL 16 compartido con el SCADA (volumen `postgres-data`); el MES crea sus propias tablas | `127.0.0.1:5432` |
| `mes-api` | Backend FastAPI: reglas de negocio, API web y API de planta | 8000, solo dentro de la red de Docker |
| `mes-web` | Frontend (HTML/JS estático en nginx); reenvía `/api/` al backend | `127.0.0.1:8080` |

El MES no habla directamente con el PLC ni con el gemelo digital: **el Node-RED
del SCADA es el único puente**. Node-RED recibe los datos de planta por MQTT y los
envía al MES por HTTP dentro de la red de Docker (`http://mes-api:8000/api/planta`).

```text
PLC / NX MCD / RobotStudio ──MQTT──> Node-RED (SCADA) ──HTTP + X-API-Key──> mes-api ──> postgres
                                         ^                                     ^
                                         └──── receta y meta de la orden ──────┘
Navegador ──HTTPS──> proxy de la ECS ──> mes-web (nginx) ──/api/──> mes-api
```

## Qué cubre

- **Recetas (ISA-88)**: receta maestra por referencia con versiones y el ciclo de vida de
  Recetas y lotes, 6.4: en elaboración → en revisión → aprobada (Calidad, con firma
  electrónica: su contraseña) → liberada → obsoleta. Cada versión nueva exige el motivo.
  Solo la versión liberada genera órdenes; al crear una orden se escala a receta de control
  según los litros de leche del lote (480 a 550 L).
- **Órdenes y lotes**: código `REF-AAAAMMDD-N`, máximo dos lotes por día; estados
  programada → liberada → en proceso → envasado → liberado / retenido → cerrado (cuando
  se despacha todo el lote). Una orden no se
  libera a planta si el inventario aprobado no alcanza para su receta de control.
- **Plan semanal (ERP)**: propone los 12 lotes siguientes del ciclo de 10 lotes
  (Recetas y lotes, 7.5), de lunes a sábado, y crea las órdenes que falten. El día del ciclo
  se deduce de lo último programado.
- **Recepción de leche por cantina**: análisis de cada cantina (acidez, densidad, grasa,
  sólidos, pH, alcohol y antibióticos, Decreto 616 de 2006); solo la leche aceptada entra a
  TK-101 o TK-102 como un lote. El lote 1 consume la leche de TK-101 y el lote 2 la de
  TK-102, y la genealogía muestra el tanque y las cantinas.
- **Registro de lote**: eventos de planta (conteos, estado de máquina, mediciones) con
  identificador único para no duplicar reenvíos; mediciones manuales de Calidad.
- **Fases ISA-88** (Recetas y lotes, 7.2): Leche aprobada → Base preparada → Pasteurizado →
  Fermentado conforme → Acondicionado → Envasado, con su hora y duración; el tablero muestra
  la fase del lote en proceso y el tiempo de ciclo del lote 1 frente a la meta de 563 min.
- **Rechazos por causa**: las unidades no conformes se clasifican (peso bajo o alto, sellado,
  tapa, código); lo que falta por clasificar aparece como «sin clasificar». Pareto en el tablero.
- **Paradas**: cada vez que la máquina de envasado se detiene durante un lote queda una
  parada (máquina, inicio, duración); el operario le asigna la causa y puede anotar paradas
  sin señal. El apagado al terminar el lote marca el fin del envasado y no cuenta como parada.
- **Liberación por registro de proceso** (Recetas y lotes, 8.1–8.3): pasteurización ≥ 85 °C
  con sostenimiento de 5–10 min, pH de corte 4,4–4,6, acidez 80–90 °Th, envasado ≤ 20 °C,
  en el lote 2 enfriamiento ≤ 15 °C a las 4 h, unidades buenas, consumo registrado e
  instrumentos críticos con la calibración vigente. Si falta un criterio, el lote no se libera.
- **Instrumentos**: plan de calibración (TT-301, AT-301, TT-302, TT-303, TT-501, CK-401,
  CK-402…) con su frecuencia; Calidad registra cada verificación. CK-401 y CK-402 se
  verifican en cada turno, así que antes de liberar un lote hay que registrar su verificación.
- **Indicadores con meta** en el tablero: OEE (82 %) y su desglose (92 / 90 / 98,5 %),
  producto no conforme (≤ 1,5 %), cumplimiento del plan (≥ 95 %), lotes liberados a la
  primera (≥ 98 %), lotes por día (2), unidades conformes por operario al día (1.301),
  tiempo de ciclo y Pareto de paradas y de rechazos por causa.
- **Compras (ERP)**: órdenes de compra por proveedor con lo que falta para lo programado,
  descontando el inventario y lo que ya está en camino; al recibirlas entran los lotes.
- **Reportes**: producción por día y turno (A 7:00–14:00, B 12:00–19:00) con OEE; producción,
  ventas, costo de materiales y margen por referencia; horas de operación, paradas, MTBF y
  MTTR por máquina para el mantenimiento preventivo.
- **OEE** por lote = disponibilidad × rendimiento × calidad.
- **Inventario FEFO**: recepción de materia prima, consumo por lote y producto terminado
  con vencimiento a 21 días.
- **Pedidos y despachos** FEFO, exportación CSV y **genealogía** hacia atrás
  (lotes de insumos) y hacia adelante (clientes).
- **Usuarios y roles**: admin, gerencia, jefe de producción, calidad, operador, compras.
  Cada cambio importante queda en la auditoría (quién, cuándo, antes, después, motivo).

### Modo demostración (por defecto)

- **Acceso libre** (`MES_ACCESO_LIBRE=true`): en la pantalla de inicio se elige el rol
  (administrador, gerencia, jefe de producción, calidad, operador, compras) sin contraseña. Los
  permisos de cada rol siguen aplicando; la firma de calidad es una confirmación. Con `false`
  se vuelve al inicio de sesión con contraseña.
- **Sin llaves entre contenedores**: con `MES_API_KEY` vacía, Node-RED llama la API de planta
  sin clave por la red privada de Docker. La seguridad se pone en la nube: grupo de seguridad
  con solo los puertos necesarios y acceso restringido por IP.

## Correr en local sin Docker

Sirve para desarrollar el backend y el frontend. Usa SQLite.

```bash
cd mes/backend
python -m venv ../../.venv
../../.venv/Scripts/pip install -r requirements.txt pytest httpx   # Linux/macOS: ../../.venv/bin/pip
cd ..
../.venv/Scripts/python dev.py
```

Abrir http://localhost:8000. La documentación de la API está en
http://localhost:8000/api/docs. Usuarios de prueba: `admin` / `cremia2026` y
`jefe`, `calidad`, `operador`, `compras`, `gerencia` / `demo2026`.

Pruebas:

```bash
cd mes/backend
../../.venv/Scripts/python -m pytest -q
```

## Correr con Docker (local o ECS)

Desde la raíz del repositorio:

```bash
cp .env.example .env
# En local funciona con los valores por defecto. En la nube llenar POSTGRES_PASSWORD,
# MES_SECRET_KEY, MES_API_KEY (activa el puente con Node-RED) y MES_ADMIN_PASSWORD
docker compose up -d --build
docker compose ps
```

- MES/ERP: http://localhost:8080 (en la ECS, por túnel SSH:
  `ssh -L 8080:localhost:8080 <usuario>@<ip-ecs>`).
- La primera vez que arranca con la base vacía, el backend crea las tablas, los
  materiales, las tres referencias con sus recetas y los usuarios. Con
  `MES_SEED_DEMO=true` también carga inventario, lotes y un pedido de demostración.

### Acceso público con HTTPS (ECS)

El servicio `proxy` (Caddy, perfil `publico`) publica en los puertos 80 y 443 el
MES/ERP en `/` y el dashboard del SCADA en `/dashboard`, con certificado de Let's
Encrypt. El editor de Node-RED no se publica.

1. En el grupo de seguridad de la ECS, abrir los puertos 80 y 443.
2. En `.env`: `DOMINIO=<ip-con-guiones>.sslip.io` (por ejemplo
   `203-0-113-10.sslip.io` para la IP 203.0.113.10) y `MES_COOKIE_SEGURA=true`.
3. `docker compose --profile publico up -d --build`
4. Abrir `https://<dominio>/` (MES/ERP) y `https://<dominio>/dashboard` (SCADA).

Mientras el broker MQTT sea público y el dashboard no tenga usuario, cualquiera con
el enlace puede operar el SCADA; conviene activar `adminAuth`/`httpNodeAuth` en
`node-red-data/settings.js` antes de compartirlo.

Actualizar en la ECS:

```bash
git pull
docker compose up -d --build mes-api mes-web
```

Nunca usar `docker compose down -v`: borra el volumen `postgres-data`, es decir, la base de datos del SCADA y del MES.

## Respaldos

`scripts/respaldo_db.sh` hace `pg_dump` comprimido en `respaldos/` y, si
`RESPALDO_OBS_BUCKET` está definido, lo copia a Huawei Cloud OBS con `obsutil`.
La base del MES pesa pocos megabytes, así que el respaldo se puede programar cada
5 minutos, que es la pérdida máxima de datos (RPO) de la propuesta:

```bash
*/5 * * * * cd /home/<usuario>/apm-cloud-project && ./scripts/respaldo_db.sh >> respaldos/respaldo.log 2>&1
```

En la ECS conviene dejar `RESPALDO_DIAS_LOCAL=2` y una regla de ciclo de vida en el
bucket de OBS que borre los objetos de más de 30 días (retención de la propuesta).

Restaurar:

```bash
gunzip -c respaldos/cremia-AAAAMMDD-HHMM.sql.gz | docker compose exec -T postgres psql -U apm -d apm
```

## Integración con el SCADA (Node-RED)

### Activar el puente

La pestaña **Puente MES** ya viene dentro de `node-red-data/flows.json`. Para activarla
basta con poner un valor en `MES_API_KEY` en `.env` (lo reciben `mes-api` y `node-red`) y
reiniciar: `docker compose up -d`. Con la variable vacía el SCADA funciona solo.
`mes/nodered/puente-mes.json` queda como copia del flujo, por si se quiere importar en
otro Node-RED.

La pestaña **Puente MES** tiene dos partes:

1. **Planta → MES**: se suscribe a `G1amp/NX-robot_Studio/plc/#`, traduce cada tópico a
   un evento y lo envía a `POST /api/planta/eventos`.
2. **MES → PLC**: cada 10 s consulta `GET /api/planta/orden-activa`. Cuando cambia la
   orden en proceso, publica la receta y la meta de unidades.

### Tópicos de planta que entiende el MES

| Tópico MQTT (`G1amp/NX-robot_Studio/plc/...`) | Evento del MES | Efecto en la orden |
|---|---|---|
| `count_bolsas` | `conteo_llenadas`, envase bolsas | unidades llenadas (solo YB-200) |
| `count_vasos` | `conteo_llenadas`, envase vasos | unidades llenadas (YV-150, YV-300) |
| `count_bolsas_final_banda` | `conteo_buenas`, envase bolsas | unidades buenas |
| `count_vasos_final_banda` | `conteo_buenas`, envase vasos | unidades buenas |
| `contador_cajas_finales` | `empaques` | cajas o canastas |
| `on_maquina_bolsas` | `maquina`, envase bolsas | inicio de envasado y paradas |
| `on_envasadora` | `maquina`, envase vasos | inicio de envasado y paradas |
| `fase` (**propuesto**) | `fase`; payload: `leche_aprobada`, `base_preparada`, `pasteurizado`, `fermentado_conforme` o `acondicionado` | fase ISA-88 del lote |
| `rechazo` (**propuesto**) | `rechazo`; payload JSON `{"causa": "peso_bajo", "cantidad": 3}` | rechazos por causa |

Un conteo de la máquina que no corresponde al envase del lote en proceso se guarda en
el registro, pero no cambia la orden.

Los contadores se toman como valores absolutos del lote: el PLC debe reiniciarlos al
comenzar cada lote (por ejemplo, al recibir una nueva meta). Si no los reinicia, el MES
mostrará el acumulado de lotes anteriores.

### Probar sin PLC ni gemelo digital

`mes/nodered/simulador-planta.json` es un flujo con botones que publica en los mismos
tópicos del PLC (encender máquina, contar unidades y rechazos, parar, reanudar y apagar al
terminar). Toma la orden activa que publica el MES. Importarlo solo cuando el
gemelo digital esté apagado, para no mezclar datos.

### Lo que publica el MES

| Tópico | Contenido | Estado |
|---|---|---|
| `G1amp/NX-robot_Studio/scada/meta_bolsas` o `.../meta_vasos` | unidades planeadas del lote | ya existe en el SCADA |
| `G1amp/NX-robot_Studio/scada/receta` | número de receta del PLC: 1 = YB-200, 2 = YV-150, 3 = YV-300 | **por acordar con quien programa el PLC** |
| `G1amp/mes/orden_activa` | JSON con código, referencia, receta y meta (retenido) | para el dashboard |

### API de planta

Todas las llamadas llevan la cabecera `X-API-Key: <MES_API_KEY>`. Sin ella, la respuesta es 401.

`GET /api/planta/orden-activa` devuelve `{"codigo": null}` si no hay lote en proceso;
si lo hay, el resumen de la orden con su `receta_control` (número de receta del PLC,
unidades planeadas, máquina, ingredientes escalados y parámetros por fase).

`POST /api/planta/eventos`:

```json
{"tipo": "conteo_llenadas", "datos": {"valor": 1520, "envase": "vasos"}, "mensaje_id": "count_vasos-1733000000000-a1b2c3"}
{"tipo": "maquina", "datos": {"encendida": true, "envase": "bolsas"}}
{"tipo": "medicion", "datos": {"nombre": "ph_corte", "valor": 4.52}}
```

Tipos: `conteo_llenadas`, `conteo_buenas`, `empaques`, `maquina`, `medicion`, `fase`
(`{"nombre": "pasteurizado"}`), `rechazo` (`{"causa": "peso_bajo", "cantidad": 3}`) y
`alarma`. Mediciones: `temp_pasteurizacion_min`, `sostenimiento_min`, `ph_corte`,
`acidez_th`, `temp_envasado`, `temp_enfriamiento_4h`. Respuesta: `{"registrado": true, "duplicado": false}`;
si el `mensaje_id` ya llegó antes, `{"registrado": false, "duplicado": true}`.

## Estructura

```text
mes/
├── backend/          # FastAPI (contenedor mes-api)
│   ├── app/
│   │   ├── main.py         # aplicación, sesiones, salud
│   │   ├── models.py       # tablas (ISA-95 / ISA-88)
│   │   ├── servicios.py    # reglas de negocio: recetas, órdenes, FEFO, fases, OEE, liberación
│   │   ├── recepcion.py    # recepción de leche por cantina
│   │   ├── planeacion.py   # plan semanal y compras
│   │   ├── reportes.py     # producción por turno, margen por referencia, horas por máquina
│   │   ├── integracion.py  # mensajes de planta
│   │   ├── planta.py       # API para Node-RED
│   │   ├── rutas.py        # API para el frontend (MES)
│   │   ├── rutas_erp.py    # API para el frontend (leche, plan, compras, reportes)
│   │   ├── seguridad.py    # roles y permisos
│   │   └── semilla.py      # datos iniciales y de demostración
│   └── tests/
├── frontend/         # SPA estática en nginx (contenedor mes-web)
├── nodered/
│   ├── puente-mes.json     # flujo importable para el SCADA
│   └── simulador-planta.json  # imita al PLC para probar sin el gemelo digital
└── dev.py            # servidor local sin Docker
```
