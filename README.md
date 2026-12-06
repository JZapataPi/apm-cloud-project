# APM Cloud — Node-RED (local development + Huawei Cloud ECS)

A clean, reproducible foundation for developing Node-RED flows locally in Docker
and deploying them to a Huawei Cloud ECS through Git.

The guiding idea:

> **`flows.json` is the product. Git versions it and ships it to the cloud.
> Secrets never travel — each machine keeps its own.**

---

## Project structure

```text
apm-cloud-project/
├── README.md               # this file
├── compose.yaml            # Node-RED service + shared PostgreSQL + MES/ERP services
├── compose.dev.yaml        # dev-only overlay: virtual line simulator
├── .gitignore              # keeps secrets and runtime data out of Git
├── .env.example            # environment template (placeholders only)
├── db/
│   └── init.sql            # shared DB schema + recipe seed (first boot)
├── mes/                    # MES/ERP web app (Etapa 2), see mes/README.md
│   ├── README.md
│   ├── backend/            # FastAPI API (port 8000)
│   └── frontend/           # React SPA served by nginx (port 8080)
├── node-red-data/          # bind-mounted to the SCADA container's /data
│   ├── settings.js         # Node-RED runtime settings (tracked)
│   ├── flows.json          # your flow definition (tracked — your work)
│   ├── package.json        # palette/node dependencies (tracked)
│   └── package-lock.json   # exact versions of those dependencies (tracked)
└── simulator-data/         # bind-mounted to the SIMULATOR container's /data (dev only)
    ├── settings.js
    ├── flows.json          # virtual line simulator + control panel
    └── package.json
```

Files under `node-red-data/` that Node-RED generates at runtime
(`flows_cred.json`, `.config.*.json`, `node_modules/`, `.npm/`, `context/`,
logs) are **git-ignored** and must never be committed. `node_modules/` and the
npm cache are rebuilt automatically by the container on every start.

---

## Requirements

- Docker Engine and the Docker Compose plugin
- Git
- A browser to open the Node-RED editor

---

## How persistence works

- `compose.yaml` bind-mounts `./node-red-data` to `/data` inside the container.
- Clicking **Deploy** in the editor writes your flows to
  `node-red-data/flows.json` on the host.
- Because that file lives in the repo, Git can version it and the ECS can pull it.
- `docker compose down` keeps `node-red-data/` intact. **Do not** use
  `docker compose down -v` — it can remove data.

---

## First-time local setup

```bash
cp .env.example .env
# Edit .env and:
#   - set TZ if needed
#   - generate and set a NODE_RED_CREDENTIAL_SECRET:  openssl rand -base64 32
docker compose up -d
```

Open the editor at **http://localhost:1880**.

**No manual node installation is needed.** On every start, the container
installs the palette nodes listed in `node-red-data/package.json` before
launching Node-RED (see the custom `entrypoint` in `compose.yaml`). The first
start downloads them once — a minute or so — and the download cache in
`node-red-data/.npm` keeps later starts fast.

---

## Daily development workflow

1. Build or edit flows in the editor at http://localhost:1880.
2. Click **Deploy** — this saves to `node-red-data/flows.json`.
3. Review and commit only the intended source files:

   ```bash
   git status
   git add .
   git commit -m "Describe the change"
   git push
   ```

When you add palette nodes in the editor (**Manage Palette**), Node-RED updates
`node-red-data/package.json` and `package-lock.json`. Commit both files: they
are the recipe every other machine (and the ECS) uses to auto-install the same
nodes on its next start.

When you run `git status`, you should see `flows.json` (and
`package.json`/`package-lock.json` if you added palette nodes). You should
**never** see `.env`, `flows_cred.json`, `.config.*.json` or `node_modules/`.
If you do, the `.gitignore` is not doing its job — fix it before committing.

---

## SCADA dashboard features

The SCADA flow (`node-red-data/flows.json`) runs a per‑second "Engine" function that
reads all existing MQTT signals from context and drives the whole dashboard. Tabs:

- **Resumen** – overall line state, comm‑health (NX / RobotStudio), OEE gauges
  (Disponibilidad / Rendimiento / Calidad / OEE) and an alarm summary strip.
  All values are **real/derived** from the signals (OEE Performance uses a
  *twin‑calibrated* reference rate; Quality is a proxy until a reject signal exists).
- **NX MCD** – bag & cup machines: state, produced/packaged counts, smoothed
  rates, target progress bars (with `producido / meta` label), Start/Stop and metas.
- **RobotStudio** – robot state, cycles and cycle rate, Start/Stop.
- **Recetas** – pick a recipe and *Aplicar*: it sets the active recipe/route,
  publishes the target to the existing `scada/meta_bolsas|meta_vasos` topic,
  interlecks the other route, and opens a new tracked batch. The 3 recipes
  (YB‑200 bags, YV‑150 & YV‑300 cups) carry a **twin reference rate** so OEE is
  meaningful even though NX cannot reach the real nominal speeds.
- **Alarmas** – active alarms table + summary + acknowledge; history from DB.
  Rules (from the existing signals only): comm loss (NX/Robot), bag/cup jam
  (machine−conveyor accumulation), machine‑on‑no‑production, robot fault,
  low rate vs reference, low OEE.
- **Tendencias** – live charts of production rate and OEE components.
- **Histórico** – batch history and OEE samples read from PostgreSQL.
- **Lote** – current batch card (recipe, status, produced/target, elapsed, ETA).

### HMI Style Guide (ISA-101)

The SCADA follows the visual principles of ANSI/ISA-101.01 (High-Performance HMI).
"Gray is good": when everything is normal the screen stays neutral; color draws
attention only when something needs it.

- **Neutral background**: light gray `#E0E0E0` (page) / `#F0F0F0` (cards). No
  gradients, no black backgrounds.
- **No decoration**: no gradients, shadows, glows or hover animations; flat 2D.
- **Color semantics** (reserved and consistent):
  - `#2E7D32` dark green — running / communication OK.
  - `#9E9E9E` gray — stopped / neutral state.
  - `#C62828` red — abnormal condition / high-critical alarm.
  - `#F57C00` amber — warning / medium alarm.
- **Normal values** are dark gray text (`#212121`); labels are muted (`#616161`).
- **State is never color-only**: every indicator carries a text label, and the
  overall line state is also shown as text ("EN MARCHA", "DETENIDA", ...).
- **Buttons are neutral** (gray); saturated colors are reserved for alarms.
- **Consistency**: same typography, sizes and semantics across all tabs.

### Shared database (PostgreSQL)

`compose.yaml` runs a **PostgreSQL** service (`postgres:16-alpine`) used now by the
SCADA and, in stage 2, by the MES/ERP (same database, relational + time‑series).
`db/init.sql` creates the schema on first boot (`tag_history`, `oee_samples`,
`batches`, `alarms`, `recipes`). Node‑RED writes history every 5 s via the `pg`
module exposed in `settings.js` (`functionGlobalContext`). Credentials come from
`POSTGRES_*` in `.env` (see `.env.example`).

---

## MES/ERP (Etapa 2)

`compose.yaml` also runs the **Cremia MES/ERP** for *Planta la Hacienda*:
`mes-backend` (FastAPI) and `mes-frontend` (React + nginx). Both are built from
`mes/` and use the same `postgres` service: the MES reads the SCADA tables,
creates its own tables at startup and never sends commands to the line.

```bash
cp .env.example .env    # or add the "MES/ERP" block to your existing .env
docker compose up -d --build
```

| Service | URL |
|---|---|
| SCADA Node-RED | http://localhost:1880 |
| MES/ERP frontend | http://localhost:8080 |
| MES/ERP API docs | http://localhost:8000/docs |
| PostgreSQL | `127.0.0.1:5432` |

Initial credentials, roles, endpoints, ECS notes and SCADA integration rules are
in [mes/README.md](mes/README.md) (in Spanish).

---

## Stopping and starting

```bash
docker compose stop          # stop the container (data preserved)
docker compose start         # start it again
docker compose down          # remove the container (data preserved)
docker compose logs -f node-red
```

Avoid `docker compose down -v` as routine cleanup.

---

## Secrets & credentials (read this)

There are three distinct "secrets" in play. Keep them separate in your head:

| Secret | What it protects | Where it lives | Committed? |
|---|---|---|---|
| `NODE_RED_CREDENTIAL_SECRET` | The key that encrypts/decrypts the credential vault | `.env` (per machine) | ❌ No |
| Node credentials (MQTT password, API token, DB password…) | Logging into the *external* services your flows use | `node-red-data/flows_cred.json` (encrypted) | ❌ No |
| `adminAuth` editor password | Who can open the Node-RED editor | `settings.js` (bcrypt hash) | optional / later |

How they relate:

```text
.env
  └─ NODE_RED_CREDENTIAL_SECRET   → the vault key that unlocks…
       flows_cred.json            → which holds the real service passwords
```

- `NODE_RED_CREDENTIAL_SECRET` is **not** a password for any service. It is used
  only by Node-RED to encrypt/decrypt `flows_cred.json`.
- If it is left empty, Node-RED auto-generates a key and stores it in
  `node-red-data/.config.runtime.json` (git-ignored).
- Keep it **stable** and backed up (password manager / Huawei Secrets Manager).
  Changing it after credentials exist makes them permanently unreadable.
- Only fields a node marks as *credentials* are encrypted. Do **not** hardcode
  passwords in function/inject nodes — those land in `flows.json` in plaintext.
  Prefer node credential fields, or reference environment variables
  (e.g. `env.get("MY_SECRET")` in a function node).

Generate a secret:

```bash
openssl rand -base64 32
```

---

## Deploying to a Huawei Cloud ECS

Prerequisites on the ECS: Docker Engine + Compose plugin, and Git.

1. Clone the repository (same repo used locally):

   ```bash
   git clone <your-github-repo> apm-cloud-project
   cd apm-cloud-project
   ```

2. Create the ECS-specific `.env` (do not copy local secrets into Git):

   ```bash
   cp .env.example .env
   # set TZ and a NODE_RED_CREDENTIAL_SECRET for this machine
   ```

3. Start Node-RED:

   ```bash
   docker compose up -d
   ```

   The palette nodes listed in `node-red-data/package.json` install
   automatically on first start — nothing to install by hand.

4. Reach the editor. Compose binds `127.0.0.1:1880`, so from your laptop use an
   SSH tunnel:

   ```bash
   ssh -L 1880:localhost:1880 <user>@<ecs-ip>
   # then open http://localhost:1880 locally
   ```

5. Because `flows_cred.json` is not in Git, **re-enter the node credentials once**
   in the ECS editor, then click **Deploy**. Node-RED re-encrypts them locally.

### Applying flow updates

Develop and test locally, commit and push, then on the ECS:

```bash
git pull
docker compose restart      # reloads flows.json and installs any new palette nodes
```

Keep the ECS as a deployment target: build flows locally, pull them on the ECS.
Use the ECS editor only to (re)enter credentials, not to diverge the flows.

---

## Troubleshooting

- **Permission denied writing to `node-red-data/`** — the container runs as UID
  `1000`. On the host (or ECS) run `sudo chown -R 1000:1000 node-red-data/`.
- **Editor not reachable** — check `docker compose ps` and
  `docker compose logs -f node-red`; confirm port `1880` is bound to `127.0.0.1`.
- **Credentials lost / unreadable** — the `NODE_RED_CREDENTIAL_SECRET` changed.
  Restore the original value (or re-enter credentials).
- **Flows not updating after `git pull`** — restart the service so Node-RED
  reloads `flows.json`.
- **Unknown node types / missing palette nodes** — nodes are installed
  automatically at container start from `node-red-data/package.json`; check
  `docker compose logs -f node-red`. A failed install stops the startup with a
  visible error instead of letting Node-RED run with missing nodes.

---

## Out of scope (for now)

No CI/CD, automatic deployment, OBS backups or production security hardening yet.
This structure is intentionally compatible with adding them later. HiveMQ and
other services will be external; this Compose file runs Node-RED, the shared
PostgreSQL database and the MES/ERP (`mes-backend`, `mes-frontend`).
