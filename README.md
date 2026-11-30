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
├── compose.yaml            # Node-RED service definition
├── .gitignore              # keeps secrets and runtime data out of Git
├── .env.example            # environment template (placeholders only)
├── mes/                    # Cremia MES/ERP: backend, frontend, Node-RED bridge (see mes/README.md)
├── scripts/
│   └── respaldo_db.sh      # PostgreSQL backup to Huawei Cloud OBS
└── node-red-data/          # bind-mounted to the container's /data
    ├── settings.js         # Node-RED runtime settings (tracked)
    ├── flows.json          # your flow definition (tracked — your work)
    ├── package.json        # palette/node dependencies (tracked)
    └── package-lock.json   # exact versions of those dependencies (tracked)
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

## MES/ERP services

`compose.yaml` also runs the Cremia MES/ERP in three containers: `db`
(PostgreSQL), `mes-api` (FastAPI backend) and `mes-web` (nginx frontend on
`127.0.0.1:8080`). The MES never talks to the PLC or the digital twin directly:
Node-RED is the only bridge, calling `http://mes-api:8000/api/planta` inside the
Docker network with the `MES_API_KEY` header.

```bash
cp .env.example .env     # fill POSTGRES_PASSWORD, MES_SECRET_KEY, MES_API_KEY, MES_ADMIN_PASSWORD
docker compose up -d --build
```

Import `mes/nodered/puente-mes.json` in the Node-RED editor to connect the
SCADA with the MES. Details, the MQTT contract and backups: [mes/README.md](mes/README.md).

---

## Out of scope (for now)

No CI/CD, automatic deployment or production security hardening yet. This
structure is intentionally compatible with adding them later. The MQTT broker is
external.
