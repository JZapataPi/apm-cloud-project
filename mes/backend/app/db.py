"""Database engine, sessions and idempotent schema creation for the MES tables."""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.models import MES_TABLES, Base

logger = logging.getLogger("mes.db")

settings = get_settings()

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
    # Sessions run in UTC so TIMESTAMPTZ values come back as timezone-aware UTC
    # datetimes (serialized as ISO 8601 with offset). Local-time grouping is done
    # explicitly with AT TIME ZONE <APP_TZ>.
    connect_args={"options": "-c timezone=UTC", "connect_timeout": 5},
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def wait_for_db(retries: int | None = None, delay_s: float | None = None) -> None:
    """Block until PostgreSQL accepts connections (it may still be initializing)."""
    retries = retries if retries is not None else settings.db_connect_retries
    delay_s = delay_s if delay_s is not None else settings.db_connect_delay_s
    for attempt in range(1, retries + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            logger.info("Conexión a PostgreSQL establecida (%s).", settings.postgres_host)
            return
        except OperationalError as exc:
            logger.warning(
                "PostgreSQL no disponible (intento %d/%d): %s",
                attempt,
                retries,
                exc.orig.__class__.__name__ if exc.orig else exc.__class__.__name__,
            )
            if attempt == retries:
                raise
            time.sleep(delay_s)


# Copied verbatim from db/init.sql. On the existing volume these are no-ops; they
# only guarantee that the FK targets of the MES tables exist. The MES never
# ALTERs or DROPs SCADA tables.
SCADA_FK_TARGETS_DDL = (
    """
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
""",
    """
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
""",
)


def init_schema() -> None:
    """Create the MES tables if they do not exist (idempotent)."""
    with engine.begin() as conn:
        for ddl in SCADA_FK_TARGETS_DDL:
            conn.execute(text(ddl))
        # Only MES tables: SCADA tables are mapped on the same Base for FK
        # resolution but are intentionally excluded here.
        Base.metadata.create_all(conn, tables=MES_TABLES, checkfirst=True)
    logger.info("Esquema MES verificado (%d tablas).", len(MES_TABLES))
