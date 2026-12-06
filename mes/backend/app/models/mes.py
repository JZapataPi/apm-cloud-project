"""Tables owned by the MES/ERP (created idempotently at startup in the shared DB)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    name: Mapped[str | None] = mapped_column(Text)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )


class ProductionOrder(Base):
    __tablename__ = "production_orders"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    recipe_code: Mapped[str] = mapped_column(Text, ForeignKey("recipes.code"), nullable=False)
    target_units: Mapped[int] = mapped_column(Integer, nullable=False)
    priority: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default="DRAFT")
    due_date: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (Index("ix_production_orders_status", "status"),)


class ProductionOrderBatch(Base):
    __tablename__ = "production_order_batches"

    order_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("production_orders.id", ondelete="CASCADE"), primary_key=True
    )
    batch_id: Mapped[str] = mapped_column(Text, ForeignKey("batches.id"), primary_key=True)

    # A real batch can belong to a single production order.
    __table_args__ = (
        Index("ux_production_order_batches_batch_id", "batch_id", unique=True),
    )


class InventoryItem(Base):
    __tablename__ = "inventory_items"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    sku: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    uom: Mapped[str] = mapped_column(Text, nullable=False)
    current_stock: Mapped[Decimal] = mapped_column(
        Numeric, nullable=False, default=Decimal("0"), server_default=text("0")
    )
    min_stock: Mapped[Decimal] = mapped_column(
        Numeric, nullable=False, default=Decimal("0"), server_default=text("0")
    )
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric)


class StockMovement(Base):
    __tablename__ = "stock_movements"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    item_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("inventory_items.id"), nullable=False
    )
    # IN | OUT | ADJUST. IN/OUT store a positive quantity; ADJUST stores a signed delta.
    type: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    ref: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        Index("ix_stock_movements_item_id", "item_id"),
        Index("ix_stock_movements_ref", "ref"),
        Index("ix_stock_movements_created_at", "created_at"),
    )


class RecipeComponent(Base):
    """Bill of materials per recipe (quantities per standard 550 L batch)."""

    __tablename__ = "recipe_components"

    recipe_code: Mapped[str] = mapped_column(
        Text, ForeignKey("recipes.code"), primary_key=True
    )
    item_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("inventory_items.id"), primary_key=True
    )
    qty_per_batch: Mapped[Decimal] = mapped_column(Numeric, nullable=False)


class QualityCheck(Base):
    __tablename__ = "quality_checks"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    batch_id: Mapped[str] = mapped_column(Text, nullable=False)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    ph: Mapped[Decimal | None] = mapped_column(Numeric)
    fat_pct: Mapped[Decimal | None] = mapped_column(Numeric)
    temperature: Mapped[Decimal | None] = mapped_column(Numeric)
    result: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    checked_by: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (Index("ix_quality_checks_batch_id", "batch_id"),)


# Only these tables are ever passed to metadata.create_all().
MES_TABLES = [
    User.__table__,
    ProductionOrder.__table__,
    ProductionOrderBatch.__table__,
    InventoryItem.__table__,
    StockMovement.__table__,
    RecipeComponent.__table__,
    QualityCheck.__table__,
]
