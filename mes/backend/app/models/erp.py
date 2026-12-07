"""ERP tables: suppliers, purchase orders, raw-milk reception, customers and sales orders.

Every stock change still goes through inventory_items/stock_movements, with the
document code (OC-..., RL-..., PV-...) as the movement `ref`.
"""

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
    Numeric,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Supplier(Base):
    __tablename__ = "suppliers"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    tax_id: Mapped[str | None] = mapped_column(Text)
    # leche | insumos | empaques
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    contact: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    supplier_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("suppliers.id"), nullable=False)
    # DRAFT -> SENT -> RECEIVED; CANCELLED from DRAFT or SENT.
    status: Mapped[str] = mapped_column(Text, nullable=False, default="DRAFT")
    expected_date: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (Index("ix_purchase_orders_status", "status"),)


class PurchaseOrderLine(Base):
    __tablename__ = "purchase_order_lines"

    order_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("purchase_orders.id", ondelete="CASCADE"), primary_key=True
    )
    item_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("inventory_items.id"), primary_key=True
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric)


class MilkReception(Base):
    """Raw milk received from a dairy supplier, with the platform (andén) tests."""

    __tablename__ = "milk_receptions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    supplier_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("suppliers.id"), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    liters: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    temperature: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    acidity_th: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    fat_pct: Mapped[Decimal | None] = mapped_column(Numeric)
    density: Mapped[Decimal | None] = mapped_column(Numeric)
    antibiotics: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # ACEPTADA | RECHAZADA
    result: Mapped[str] = mapped_column(Text, nullable=False)
    reasons: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (Index("ix_milk_receptions_received_at", "received_at"),)


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    tax_id: Mapped[str | None] = mapped_column(Text)
    # supermercado | tienda | institucional | distribuidor
    channel: Mapped[str] = mapped_column(Text, nullable=False)
    city: Mapped[str | None] = mapped_column(Text)
    contact: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )


class SalesOrder(Base):
    __tablename__ = "sales_orders"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    customer_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("customers.id"), nullable=False)
    # PENDING -> DISPATCHED; CANCELLED from PENDING.
    status: Mapped[str] = mapped_column(Text, nullable=False, default="PENDING")
    due_date: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (Index("ix_sales_orders_status", "status"),)


class SalesOrderLine(Base):
    __tablename__ = "sales_order_lines"

    order_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("sales_orders.id", ondelete="CASCADE"), primary_key=True
    )
    item_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("inventory_items.id"), primary_key=True
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric)


ERP_TABLES = [
    Supplier.__table__,
    PurchaseOrder.__table__,
    PurchaseOrderLine.__table__,
    MilkReception.__table__,
    Customer.__table__,
    SalesOrder.__table__,
    SalesOrderLine.__table__,
]
