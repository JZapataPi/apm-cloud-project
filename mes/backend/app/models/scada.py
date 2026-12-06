"""Read-only mappings of the tables owned by the SCADA (Node-RED).

Schema reference: db/init.sql. The MES reads these tables and never alters
their structure. The only write allowed by the spec is the admin-only edit of
`recipes` (PUT /api/recipes/{code}).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Double, Integer, SmallInteger, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class TagHistory(Base):
    __tablename__ = "tag_history"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    tag: Mapped[str] = mapped_column(Text)
    value: Mapped[float | None] = mapped_column(Double)
    quality: Mapped[int | None] = mapped_column(SmallInteger)


class OeeSample(Base):
    __tablename__ = "oee_samples"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    batch_id: Mapped[str | None] = mapped_column(Text)
    recipe: Mapped[str | None] = mapped_column(Text)
    availability: Mapped[float | None] = mapped_column(Double)
    performance: Mapped[float | None] = mapped_column(Double)
    quality: Mapped[float | None] = mapped_column(Double)
    oee: Mapped[float | None] = mapped_column(Double)
    rate_u_min: Mapped[float | None] = mapped_column(Double)


class Batch(Base):
    __tablename__ = "batches"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    recipe: Mapped[str | None] = mapped_column(Text)
    route: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    target_units: Mapped[int | None] = mapped_column(Integer)
    units_produced: Mapped[int | None] = mapped_column(Integer)
    units_packaged: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str | None] = mapped_column(Text)


class Alarm(Base):
    __tablename__ = "alarms"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    ts: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    code: Mapped[str | None] = mapped_column(Text)
    severity: Mapped[str | None] = mapped_column(Text)
    message: Mapped[str | None] = mapped_column(Text)
    acked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cleared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Recipe(Base):
    __tablename__ = "recipes"

    code: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str | None] = mapped_column(Text)
    route: Mapped[str | None] = mapped_column(Text)
    fill_ml: Mapped[int | None] = mapped_column(Integer)
    speed_nominal: Mapped[float | None] = mapped_column(Double)
    speed_ref_twin: Mapped[float | None] = mapped_column(Double)
    target_units: Mapped[int | None] = mapped_column(Integer)
    units_per_box: Mapped[int | None] = mapped_column(Integer)
    flavor: Mapped[str | None] = mapped_column(Text)
    presentation: Mapped[str | None] = mapped_column(Text)
    fruit: Mapped[str | None] = mapped_column(Text)
    sugar_pct: Mapped[float | None] = mapped_column(Double)


SCADA_TABLES = [
    TagHistory.__table__,
    OeeSample.__table__,
    Batch.__table__,
    Alarm.__table__,
    Recipe.__table__,
]
