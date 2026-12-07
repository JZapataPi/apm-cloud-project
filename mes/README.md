# Cremia MES/ERP · Planta la Hacienda (Etapa 2)

MES/ERP ligero para la planta de yogur **Planta la Hacienda** (cliente/tenant),
desarrollado por **Cremia Automations**. Se conecta al SCADA existente
(Node-RED + PostgreSQL) leyendo la **misma base de datos compartida**: muestra
KPIs, lotes, OEE, alarmas e histórico reales, y añade planificación (órdenes de
producción), inventario, calidad, reportes y un ERP ligero: compras con
recepción de leche cruda, y ventas con despacho de producto terminado.

- **Backend:** FastAPI + SQLAlchemy 2 + psycopg 3 (`mes/backend`).
- **Frontend:** Vite + React + TypeScript, servido por nginx (`mes/frontend`).
  Interfaz en español (es-CO); horas mostradas en `America/Bogota`.
- **Base de datos:** el servicio `postgres` existente de `compose.yaml`
  (no se crea una segunda base de datos).

---

## Arquitectura

```text
Navegador
   │  http://localhost:8080
   ▼
mes-frontend (nginx :8080) ── SPA React (build de Vite)
   │  /api/*, /docs, /openapi.json  (proxy)
   ▼
mes-backend (FastAPI :8000) ── JWT, roles, validación, CSV
   │  SQL (lectura de tablas del SCADA + tablas propias del MES)
   ▼
postgres (:5432, servicio compartido) ◄── node-red (SCADA :1880) escribe
                                          batches, oee_samples, alarms,
                                          tag_history y recipes
```

- El SCADA es la fuente única del estado de ejecución. El MES **lee**
  `batches`, `oee_samples`, `alarms`, `tag_history` y `recipes`.
- El MES crea sus propias tablas en el esquema `public` al arrancar el backend.
- Los logos de Cremia Automations van copiados dentro de la imagen del
  frontend (`mes/frontend/public/brand/`); el contenedor no depende de
  `./images_mes`.

---

## Cómo levantar

```bash
# 1) Variables de entorno (una vez por máquina)
cp .env.example .env
#   Completar: POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD (si no existen ya),
#   JWT_SECRET (openssl rand -base64 48), ADMIN_EMAIL, ADMIN_PASSWORD.

# 2) Construir y levantar todo (SCADA + Postgres + MES)
docker compose up -d --build

# 3) Ver el estado (los cuatro servicios deben quedar "healthy")
docker compose ps
```

Si ya tenía un `.env` de la Etapa 1, no hace falta borrarlo: basta con añadir
el bloque `# MES/ERP` de `.env.example`. Sin esas variables el MES también
arranca (ver [Credenciales iniciales](#credenciales-iniciales)).

### Accesos y puertos

| Servicio | URL / dirección | Contenedor |
|---|---|---|
| SCADA Node-RED | http://localhost:1880 | `apm-cloud-node-red` |
| MES/ERP (frontend) | http://localhost:8080 | `apm-cloud-mes-frontend` |
| MES/ERP API docs (Swagger) | http://localhost:8000/docs (también http://localhost:8080/docs) | `apm-cloud-mes-backend` |
| PostgreSQL | `127.0.0.1:5432` | `apm-cloud-postgres` |

Los puertos 8000 y 8080 se publican en `MES_BIND_ADDR` (por defecto
`127.0.0.1`, solo local), igual que 1880 y 5432.

### Variables de entorno del MES

| Variable | Uso | Valor por defecto |
|---|---|---|
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Las mismas del SCADA (BD compartida) | `apm` |
| `JWT_SECRET` | Firma de los tokens de sesión | aleatorio en cada arranque (con advertencia) |
| `JWT_EXPIRE_MINUTES` | Duración del token | `480` |
| `ADMIN_EMAIL` | Usuario administrador inicial | `admin@hacienda.local` |
| `ADMIN_PASSWORD` | Contraseña del admin inicial | aleatoria, se imprime una vez en el log |
| `ADMIN_NAME` | Nombre del admin inicial | `Administrador` |
| `DEMO_ACCESS` | Botones de acceso por rol sin contraseña en el login | `true` |
| `CORS_ORIGINS` | Orígenes del navegador permitidos (separados por coma) | `http://localhost:8080,http://127.0.0.1:8080` |
| `MQTT_URL` | Opcional, solo lectura; el MVP no se conecta ni publica | vacío |
| `VITE_API_URL` | URL de la API vista desde el navegador (tiempo de build) | vacío = mismo origen |
| `VITE_SCADA_URL` | Enlace al SCADA en Configuración (tiempo de build) | `http://localhost:1880` |
| `MES_BIND_ADDR` | Dirección donde se publican 8000 y 8080 | `127.0.0.1` |
| `TZ` | Zona horaria (días, turnos, reportes, CSV) | `America/Bogota` |

**`VITE_API_URL`** se incrusta en el bundle al construir la imagen; después de
cambiarla ejecute `docker compose up -d --build mes-frontend`.

- `VITE_API_URL=http://localhost:8000` (valor de `.env.example`): el navegador
  llama directamente al backend. El origen del frontend debe estar en
  `CORS_ORIGINS` y el puerto 8000 debe ser accesible desde el navegador.
- `VITE_API_URL=` (vacío): el navegador llama a `/api` en el mismo origen y
  nginx lo reenvía a `mes-backend:8000`. Es la opción recomendada en la nube y
  con túneles SSH, porque solo se necesita el puerto 8080.

---

## Despliegue en Huawei Cloud ECS

```bash
cd apm-cloud-project
git pull
# Primera vez: añadir el bloque MES/ERP de .env.example al .env del ECS
# (JWT_SECRET y ADMIN_PASSWORD propios de esa máquina).
docker compose up -d --build
docker compose ps
```

Acceso desde su equipo con un túnel SSH (los puertos están ligados a
`127.0.0.1` en el ECS):

```bash
ssh -L 8080:localhost:8080 -L 8000:localhost:8000 -L 1880:localhost:1880 <user>@<ecs-ip>
# MES:  http://localhost:8080   API: http://localhost:8000/docs   SCADA: http://localhost:1880
```

Con `VITE_API_URL=` (vacío) basta con tunelizar 8080. Para exponer el MES sin
túnel, ponga `MES_BIND_ADDR=0.0.0.0`, deje `VITE_API_URL=` vacío (o use la URL
pública del backend y añada el origen público a `CORS_ORIGINS`) y restrinja el
acceso con el grupo de seguridad del ECS. No exponga PostgreSQL.

---

## Credenciales iniciales

- En el **primer arranque** el backend crea el usuario `ADMIN_EMAIL` con rol
  `admin` y la contraseña `ADMIN_PASSWORD`, solo si ese correo no existe.
  Cambiar estas variables después **no** modifica un usuario existente.
- Si `ADMIN_PASSWORD` está vacía, se genera una contraseña aleatoria y se
  imprime **una sola vez**:

  ```bash
  docker compose logs mes-backend | grep -i "ADMIN_PASSWORD"
  ```

  Cámbiela después del primer inicio de sesión (Configuración → Usuarios).
- Si `JWT_SECRET` está vacío, se genera uno aleatorio en cada arranque (con una
  advertencia en el log) y todas las sesiones se cierran al reiniciar el
  backend. Defínalo en `.env` en cualquier entorno compartido.

---

### Acceso de demostración

Con `DEMO_ACCESS=true` (valor por defecto) el login muestra tres botones:
**Administrador**, **Operador de línea** y **Analista de calidad**. Cada uno entra
sin contraseña con el usuario de ese rol. El backend crea al arrancar los
usuarios `operador@hacienda.local` y `calidad@hacienda.local` con una contraseña
aleatoria que nadie usa; el botón de administrador usa `ADMIN_EMAIL`. El login con
correo y contraseña sigue funcionando igual.

Sirve para la demostración local y la sustentación. Donde otras personas puedan
abrir el MES, ponga `DEMO_ACCESS=false`: los botones desaparecen y
`POST /api/auth/demo-login` responde 403.

---

## Roles y permisos

| Acción | admin | operador | calidad |
|---|:-:|:-:|:-:|
| Ver panel, lotes, recetas, órdenes, inventario, alarmas, calidad y reportes | ✔ | ✔ | ✔ |
| Crear/editar órdenes, cambiar estado, vincular/desvincular lotes | ✔ | ✔ | |
| Crear/editar ítems, registrar movimientos y consumo por lote | ✔ | ✔ | |
| Registrar controles de calidad | ✔ | | ✔ |
| Proveedores, clientes, órdenes de compra y pedidos de venta | ✔ | ✔ | |
| Registrar recepción de leche cruda | ✔ | ✔ | ✔ |
| Editar recetas (incluida `speed_ref_twin`, con confirmación) | ✔ | | |
| Gestionar usuarios | ✔ | | |

Un administrador no puede desactivarse ni quitarse el rol a sí mismo.

---

## Endpoints de la API

Todos bajo `/api`. Requieren `Authorization: Bearer <token>` excepto
`/api/health`, `/api/auth/login` y `/api/auth/token`. Documentación interactiva
en `/docs` (botón **Authorize** usa `/api/auth/token`).

Convenciones: las listas aceptan `page` (≥ 1, por defecto 1) y `page_size`
(1 a 100, por defecto 20) y responden `{items, total, page, page_size}`; los
errores responden `{detail: "<mensaje en español>"}`; las fechas van en ISO 8601
con zona. Los filtros `from`/`to` aceptan `YYYY-MM-DD` (día local de Bogotá) o
fecha y hora ISO.

| Método y ruta | Descripción |
|---|---|
| `GET /api/health` | Estado del servicio y de la BD (503 si la BD no responde) |
| `POST /api/auth/login` | `{email, password}` → `{access_token, token_type, expires_in, user}` |
| `POST /api/auth/token` | Igual, con formulario OAuth2 (`username` = email) |
| `GET /api/auth/me` | Usuario autenticado |
| `GET/POST /api/users`, `PUT /api/users/{id}` | Usuarios (solo admin) |
| `GET /api/dashboard/kpis?period=day\|shift` | KPIs del día o del turno, lotes en curso y estado de línea |
| `GET /api/dashboard/series?range=24h\|7d` | OEE en el tiempo, tasa u/min y producción por receta |
| `GET /api/recipes`, `GET /api/recipes/{code}` | Recetas y ficha (BOM, costo, estadísticas de lotes) |
| `PUT /api/recipes/{code}` | Editar receta (admin; `confirm_speed_ref_twin_change=true` para cambiar `speed_ref_twin`) |
| `GET/POST /api/production-orders` | Órdenes (filtros `status`, `recipe_code`, `q`, `due_from`, `due_to`) |
| `GET/PUT/DELETE /api/production-orders/{id}` | Detalle con lotes y métricas, edición, borrado (solo DRAFT o CANCELLED) |
| `PATCH /api/production-orders/{id}/status` | Transición de estado |
| `POST /api/production-orders/{id}/batches` | Vincular lote `{batch_id}` |
| `DELETE /api/production-orders/{id}/batches/{batch_id}` | Desvincular lote |
| `GET /api/batches` | Lotes del SCADA (filtros `status`, `recipe`, `route`, `from`, `to`, `q`) |
| `GET /api/batches/{id}` | Trazabilidad: OEE, alarmas en la ventana del lote, calidad, consumo teórico |
| `GET /api/batches/{id}/oee-samples` | Muestras de OEE del lote |
| `POST /api/batches/{id}/order` | Asignar el lote a una orden `{order_id}` |
| `GET/POST /api/inventory/items`, `GET/PUT /api/inventory/items/{id}` | Ítems (filtros `category`, `q`, `low_stock`) |
| `GET/POST /api/inventory/movements` | Movimientos IN/OUT/ADJUST (filtros `item_id`, `type`, `ref`, `from`, `to`) |
| `GET /api/inventory/stock` | Stock, valor y alertas de bajo mínimo |
| `POST /api/inventory/consume-batch/{batch_id}` | Salidas según BOM escaladas a lo producido (una vez por lote) |
| `GET /api/erp/summary` | Órdenes de compra abiertas, pedidos pendientes, leche de 7 días e ítems bajo mínimo |
| `GET/POST /api/purchasing/suppliers`, `PUT /api/purchasing/suppliers/{id}` | Proveedores (filtros `kind`, `active_only`) |
| `GET/POST /api/purchasing/orders`, `GET /api/purchasing/orders/{id}` | Órdenes de compra (filtros `status`, `q`) |
| `PATCH /api/purchasing/orders/{id}/status` | `DRAFT → SENT → RECEIVED`; `CANCELLED` desde las dos primeras. Al recibir, cada línea entra al inventario |
| `GET /api/purchasing/suggestions` | Ítems bajo el mínimo con la cantidad sugerida (2 × mínimo − stock) |
| `GET /api/purchasing/milk/limits` | Criterios de aceptación de leche cruda |
| `GET/POST /api/purchasing/milk` | Recepciones de leche (filtros `result`, `supplier_id`); la aceptada entra a `MP-LECHE` |
| `GET/POST /api/sales/customers`, `PUT /api/sales/customers/{id}` | Clientes |
| `GET/POST /api/sales/orders`, `GET /api/sales/orders/{id}` | Pedidos de venta (solo producto terminado) |
| `PATCH /api/sales/orders/{id}/status` | `PENDING → DISPATCHED` (descuenta el producto terminado; 400 si falta) o `CANCELLED` |
| `GET /api/auth/demo`, `POST /api/auth/demo-login` | Acceso de demostración (`{role}`), solo con `DEMO_ACCESS=true` |
| `GET /api/quality/reference` | Rangos de referencia (pH 4.4–4.6, grasa 2.6–3.1 %) |
| `GET/POST /api/quality/checks` | Controles de calidad (filtros `batch_id`, `result`) |
| `GET /api/alarms` | Alarmas, solo lectura (filtros `severity`, `active`, `acked`, `code`, `from`, `to`) |
| `GET /api/reports/oee?group=day\|week\|recipe` | OEE final por lote agregado |
| `GET /api/reports/production?group=day\|recipe` | Producción y empaque |
| `GET /api/reports/orders` | Cumplimiento de órdenes (filtro `status`) |

Los tres reportes aceptan `from`/`to` (por defecto los últimos 30 días) y
`export=csv` (UTF-8 con BOM, encabezados en español, horas de Bogotá).

Estados de orden: `DRAFT → RELEASED → IN_PROGRESS → COMPLETED`, y `CANCELLED`
desde cualquiera de los tres primeros. Un lote solo puede pertenecer a una
orden y debe tener la misma receta; vincular un lote a una orden `RELEASED` la
pasa a `IN_PROGRESS`.

---

## Base de datos del MES

`db/init.sql` solo se ejecuta con un volumen nuevo, así que el backend crea sus
tablas al arrancar, de forma idempotente (`CREATE TABLE IF NOT EXISTS`):

- `production_orders`, `production_order_batches` (planificación)
- `inventory_items`, `stock_movements`, `recipe_components` (inventario y BOM)
- `quality_checks` (calidad)
- `users` (autenticación)
- `suppliers`, `purchase_orders`, `purchase_order_lines`, `milk_receptions`
  (compras y recepción de leche)
- `customers`, `sales_orders`, `sales_order_lines` (ventas y despachos)

Las tablas del SCADA no se alteran. La única escritura sobre ellas es la
edición de recetas por un admin.

### Datos semilla (idempotentes)

- Usuario administrador (ver arriba).
- 17 ítems de inventario: materias primas (`MP-*`: leche cruda, azúcar,
  estabilizante, leche en polvo descremada, cultivo láctico, saborizante,
  colorante, pulpa de mora, trozos de melocotón), empaques (`EM-*`: bolsa
  200 ml, vaso 150 ml, vaso 300 ml, caja de cartón, canasta) y producto
  terminado por receta (`PT-YB-200`, `PT-YV-150`, `PT-YV-300`). Cada stock
  inicial queda registrado como movimiento de entrada. `MP-SABOR`,
  `MP-PULPA-MORA`, `EM-VASO-150` y `EM-CAJA` empiezan bajo el mínimo para que
  se vea la alerta.
- BOM por lote estándar de 550 L para YB-200, YV-150 y YV-300 (fórmula de
  referencia del producto, más empaques y cajas según la meta). Solo se siembra
  para recetas que ya existen en la tabla `recipes`; con un volumen nuevo, si el
  MES arranca antes que el SCADA siembre las recetas, el BOM aparece en el
  siguiente reinicio de `mes-backend`.

---

### Compras, leche y ventas (ERP ligero)

Todo cambio de stock pasa por `stock_movements`, con el código del documento
como `ref`, así el historial del inventario muestra de dónde vino cada entrada o
salida:

| Documento | Código | Efecto en inventario |
|---|---|---|
| Orden de compra recibida | `OC-AAAAMMDD-NNN` | Entrada de cada línea; actualiza el costo unitario |
| Recepción de leche aceptada | `RL-AAAAMMDD-NNN` | Entrada de los litros a `MP-LECHE` |
| Recepción de leche rechazada | `RL-AAAAMMDD-NNN` | Ninguno; queda el registro con el motivo |
| Pedido despachado | `PV-AAAAMMDD-NNN` | Salida del producto terminado (400 si no alcanza) |
| Consumo de un lote (`consume-batch`) | id del lote | Salidas del BOM y **entrada del producto terminado** `PT-<receta>` con las unidades empacadas (o producidas si no hay empacadas) |

La última fila une la línea con las ventas: cuando un lote del SCADA termina y
se registra su consumo, sus unidades quedan disponibles para despachar.

**Criterios de aceptación de leche cruda** (Decreto 616 de 2006): temperatura
hasta 6 °C (cadena de frío de 4 ± 2 °C), acidez 13–17 °Th (0,13–0,17 % de ácido
láctico), grasa mínima 3,0 %, densidad 1,030–1,033 g/mL y antibióticos
negativos. Grasa y densidad son opcionales en el formulario; si se miden, se
evalúan.

**Semilla:** cinco proveedores (tres de leche, uno de insumos y uno de empaques)
y cuatro clientes (supermercado, distribuidor, tienda e institucional). Se
insertan solo si no existe uno con el mismo nombre.

---

## Reglas de integración con el SCADA

- **Solo lectura sobre la producción.** El MES no arranca ni detiene la línea,
  no fija metas y no envía comandos MQTT. No crea temas MQTT ni cambia
  payloads. `MQTT_URL` se lee pero no se usa en el MVP.
- **Órdenes ↔ lotes.** Los lotes (`batches`) los crea y cierra el SCADA; el MES
  solo los asocia a órdenes para comparar planificado y real (producido,
  empacado, cumplimiento %, merma).
- **Alarmas.** Se reconocen en el SCADA. El MES las muestra sin escribir
  `acked_at`, porque el SCADA reescribe `acked_at` y `cleared_at` de sus
  alarmas recientes cada ~5 s y revertiría cualquier cambio.
- **Recetas.** El SCADA vuelve a sembrar las recetas desde su propia
  configuración cada vez que se reinicia Node-RED y controla la línea con su
  copia en memoria. Las ediciones hechas en el MES son informativas y se
  sobrescriben en ese reinicio. `speed_ref_twin` es la velocidad calibrada del
  gemelo que usa el SCADA para el OEE: cambiarla exige confirmación.
- **OEE.** `oee_samples` guarda el OEE acumulado por lote; los KPIs y reportes
  usan la última muestra de cada lote.
- **Estado de línea.** Se deriva del último valor de cada tag en `tag_history`
  (marcado como desactualizado si tiene más de 60 s).

---

## Desarrollo local sin Docker

Requisitos: Python 3.12 y Node 20. PostgreSQL puede seguir en Docker
(`docker compose up -d postgres`, publicado en `127.0.0.1:5432`).

Backend:

```bash
cd mes/backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt
export POSTGRES_HOST=localhost POSTGRES_DB=<db> POSTGRES_USER=<user> POSTGRES_PASSWORD=<password>
export JWT_SECRET=dev-secret ADMIN_PASSWORD=<password>
uvicorn app.main:app --reload --port 8000
```

En PowerShell use `$env:POSTGRES_HOST="localhost"` (y así con cada variable).

Frontend:

```bash
cd mes/frontend
npm install
npm run dev        # http://localhost:5173, con proxy de /api, /docs y /openapi.json a :8000
npm run build      # tsc -b && vite build
```

El repositorio todavía no incluye `mes/frontend/package-lock.json`. Al ejecutar
`npm install` por primera vez, haga commit del lockfile generado: el
`Dockerfile` usa `npm ci` cuando existe y `npm install` cuando no.

### Pruebas del backend

Pruebas unitarias de la lógica de servicios (transiciones de órdenes, métricas,
validación de stock, calidad, CSV y ventanas de día/turno). No necesitan base
de datos:

```bash
cd mes/backend
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q
```

Las pruebas no se copian a la imagen Docker; ejecútelas en local.

---

## Solución de problemas

- **`mes-backend` no queda healthy:** `docker compose logs mes-backend`. El
  backend reintenta la conexión a PostgreSQL unos 60 s; revise que
  `POSTGRES_*` coincida con el volumen existente (las credenciales de un volumen
  ya creado no cambian al editar `.env`).
- **`mes-frontend` no arranca:** depende de que `mes-backend` esté healthy.
  Revise primero el backend.
- **Error de red o CORS en el login:** si `VITE_API_URL` apunta a
  `http://localhost:8000`, el puerto 8000 debe ser accesible desde el navegador
  y el origen del frontend debe estar en `CORS_ORIGINS`. Alternativa: deje
  `VITE_API_URL=` vacío y reconstruya con
  `docker compose up -d --build mes-frontend`.
- **Cambié `VITE_API_URL` y no tuvo efecto:** es un valor de build;
  reconstruya `mes-frontend`.
- **Todas las sesiones se cierran al reiniciar:** falta `JWT_SECRET` en `.env`.
- **No conozco la contraseña del admin:** búsquela en
  `docker compose logs mes-backend` (solo aparece en el arranque que creó el
  usuario). Si ya no está, otro admin puede cambiarla desde Configuración →
  Usuarios.
- **Recetas sin BOM:** reinicie `mes-backend` después de que el SCADA haya
  sembrado las recetas (`docker compose restart mes-backend`).
- **El build de la imagen falla en `npm install` o `pip install`:** la
  construcción necesita acceso a internet (registros de npm y PyPI).
