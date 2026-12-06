-- -----------------------------------------------------------------------------
-- APM Cloud — shared database schema (SCADA + future MES/ERP stage 2)
--
-- This file is mounted into the PostgreSQL container's
-- /docker-entrypoint-initdb.d/ so it runs automatically the FIRST time the
-- database volume is created. Node-RED also re-creates the schema defensively
-- (CREATE TABLE IF NOT EXISTS) and seeds recipes at startup, so an existing
-- volume is kept in sync too.
--
-- Kept intentionally simple. Stage 2 (FastAPI MES/ERP) will use the same
-- database and can extend this schema without reworking the SCADA tables.
-- -----------------------------------------------------------------------------

-- Raw/normalized tag samples (time-series).
CREATE TABLE IF NOT EXISTS tag_history (
    id      BIGSERIAL PRIMARY KEY,
    ts      TIMESTAMPTZ NOT NULL DEFAULT now(),
    tag     TEXT NOT NULL,
    value   DOUBLE PRECISION,
    quality SMALLINT DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_tag_history_tag_ts ON tag_history(tag, ts);
CREATE INDEX IF NOT EXISTS idx_tag_history_ts ON tag_history(ts);

-- OEE snapshots over time (per batch, sampled).
CREATE TABLE IF NOT EXISTS oee_samples (
    id           BIGSERIAL PRIMARY KEY,
    ts           TIMESTAMPTZ NOT NULL DEFAULT now(),
    batch_id     TEXT,
    recipe       TEXT,
    availability DOUBLE PRECISION,
    performance  DOUBLE PRECISION,
    quality      DOUBLE PRECISION,
    oee          DOUBLE PRECISION,
    rate_u_min   DOUBLE PRECISION
);

-- Production batches (batch tracker / traceability).
CREATE TABLE IF NOT EXISTS batches (
    id             TEXT PRIMARY KEY,
    recipe         TEXT,
    route          TEXT,
    started_at     TIMESTAMPTZ,
    ended_at       TIMESTAMPTZ,
    target_units   INTEGER,
    units_produced INTEGER,
    units_packaged INTEGER,
    status         TEXT
);

-- Alarms (active + historical). id is a synthetic code-timestamp key.
CREATE TABLE IF NOT EXISTS alarms (
    id         TEXT PRIMARY KEY,
    ts         TIMESTAMPTZ,
    code       TEXT,
    severity   TEXT,
    message    TEXT,
    acked_at   TIMESTAMPTZ,
    cleared_at TIMESTAMPTZ
);

-- Recipes (shared with the future MES/ERP). speed_ref_twin is the achievable
-- rate calibrated for the digital twin (NOT the real-world nominal speed).
CREATE TABLE IF NOT EXISTS recipes (
    code           TEXT PRIMARY KEY,
    name           TEXT,
    route          TEXT,
    fill_ml        INTEGER,
    speed_nominal  DOUBLE PRECISION,
    speed_ref_twin DOUBLE PRECISION,
    target_units   INTEGER,
    units_per_box  INTEGER,
    flavor         TEXT,
    presentation   TEXT,
    fruit          TEXT,
    sugar_pct      DOUBLE PRECISION
);

INSERT INTO recipes (code, name, route, fill_ml, speed_nominal, speed_ref_twin, target_units, units_per_box, flavor, presentation, fruit, sugar_pct) VALUES
  ('YB-200', 'Yogurt bebible con fresa',          'bags', 200, 30, 8,  3079, 120, 'Fresa',      'Bolsa 200 ml', 'Sin fruta',        12),
  ('YV-150', 'Yogurt con fruta (mora)',           'cups', 150, 45, 10, 4369, 24,  'Mora',       'Vaso 150 ml',  'Prep. fruta 8%',   10),
  ('YV-300', 'Yogurt con trozos (melocotón)',     'cups', 300, 35, 8,  2260, 20,  'Melocotón',  'Vaso 300 ml',  'Trozos 12%',        9)
ON CONFLICT (code) DO NOTHING;
