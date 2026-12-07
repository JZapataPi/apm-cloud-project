"""Idempotent seed data: admin and demo users, inventory items, BOM (recipe_components),
suppliers and customers.

Runs at startup after schema creation. Never inserts or modifies recipes (the
SCADA owns them) and never overwrites existing rows.
"""

from __future__ import annotations

import logging
import math
import secrets
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models import Customer, InventoryItem, Recipe, RecipeComponent, StockMovement, Supplier, User

logger = logging.getLogger("mes.seed")

# Users behind the demo-access buttons of the login page (DEMO_ACCESS=true). The
# admin button uses ADMIN_EMAIL; the other two are created with a random password.
DEMO_USERS: dict[str, tuple[str | None, str]] = {
    "admin": (None, "Administrador"),
    "operador": ("operador@hacienda.local", "Operador de línea"),
    "calidad": ("calidad@hacienda.local", "Analista de calidad"),
}

# name, tax_id (NIT), kind, contact, phone, city
SUPPLIERS = [
    ("Asociación de Lecheros de San Pedro", "900.412.118-3", "leche", "Gloria Restrepo", "604 322 1180", "San Pedro de los Milagros"),
    ("Finca El Recreo", "71.654.902-1", "leche", "Hernán Ospina", "310 455 7821", "Entrerríos"),
    ("Hacienda La Esperanza", "900.877.230-5", "leche", "Marta Cárdenas", "311 602 4410", "Belmira"),
    ("Insumos Lácteos del Valle S.A.S.", "901.233.674-8", "insumos", "Camilo Arango", "602 485 9020", "Cali"),
    ("Empaques Flexibles Andinos S.A.S.", "800.566.091-2", "empaques", "Paula Giraldo", "604 448 3355", "Itagüí"),
]

# name, tax_id, channel, city, contact
CUSTOMERS = [
    ("Supermercados La Montaña", "890.900.608-9", "supermercado", "Medellín", "Compras lácteos"),
    ("Distribuidora Lácteos del Norte", "901.118.452-0", "distribuidor", "Bello", "Andrés Molina"),
    ("Tiendas Don Pacho", "71.390.224-6", "tienda", "Envigado", "Francisco Ruiz"),
    ("Restaurante Escolar Municipal", "890.980.040-8", "institucional", "Rionegro", "Secretaría de Educación"),
]

D = Decimal

# sku, name, category, uom, current_stock, min_stock, unit_cost (COP, approximate)
INVENTORY_ITEMS: list[tuple[str, str, str, str, str, str, str]] = [
    ("MP-LECHE", "Leche cruda", "materia_prima", "L", "3000", "1100", "1900"),
    ("MP-AZUCAR", "Azúcar", "materia_prima", "kg", "300", "150", "4500"),
    ("MP-ESTAB", "Estabilizante", "materia_prima", "kg", "1.5", "1", "45000"),
    ("MP-LPD", "Leche en polvo descremada", "materia_prima", "kg", "40", "15", "22000"),
    ("MP-CULTIVO", "Cultivo láctico", "materia_prima", "kg", "0.05", "0.02", "1200000"),
    ("MP-SABOR", "Saborizante", "materia_prima", "kg", "0.5", "0.6", "80000"),
    ("MP-COLOR", "Colorante", "materia_prima", "kg", "0.8", "0.3", "60000"),
    ("MP-PULPA-MORA", "Pulpa de mora", "materia_prima", "kg", "40", "60", "9000"),
    ("MP-TROZOS-MELOC", "Trozos de melocotón", "materia_prima", "kg", "200", "90", "14000"),
    ("EM-BOLSA-200", "Bolsa 200 ml", "empaque", "und", "8000", "3100", "120"),
    ("EM-VASO-150", "Vaso 150 ml", "empaque", "und", "3000", "4400", "180"),
    ("EM-VASO-300", "Vaso 300 ml", "empaque", "und", "6000", "2300", "260"),
    ("EM-CAJA", "Caja de cartón", "empaque", "und", "300", "400", "1800"),
    ("EM-CANASTA", "Canasta", "empaque", "und", "40", "20", "25000"),
    ("PT-YB-200", "Yogurt bebible con fresa - Bolsa 200 ml", "producto_terminado", "und", "0", "0", "2200"),
    ("PT-YV-150", "Yogurt con fruta (mora) - Vaso 150 ml", "producto_terminado", "und", "0", "0", "2500"),
    ("PT-YV-300", "Yogurt con trozos (melocotón) - Vaso 300 ml", "producto_terminado", "und", "0", "0", "4200"),
]

# BOM per standard 550 L batch (prompt.md section 11). Packaging per batch target.
_UNITS = {"YB-200": (3079, 120), "YV-150": (4369, 24), "YV-300": (2260, 20)}

BOM: dict[str, dict[str, Decimal]] = {
    "YB-200": {
        "MP-LECHE": D("550"),
        "MP-AZUCAR": D("75.7"),
        "MP-ESTAB": D("0.206"),
        "MP-LPD": D("5.7"),
        "MP-CULTIVO": D("0.007"),
        "MP-SABOR": D("0.206"),
        "MP-COLOR": D("0.110"),
        "EM-BOLSA-200": D(_UNITS["YB-200"][0]),
        "EM-CAJA": D(math.ceil(_UNITS["YB-200"][0] / _UNITS["YB-200"][1])),
    },
    "YV-150": {
        "MP-LECHE": D("550"),
        "MP-AZUCAR": D("63.1"),
        "MP-ESTAB": D("0.412"),
        "MP-LPD": D("7.1"),
        "MP-CULTIVO": D("0.007"),
        "MP-SABOR": D("0.206"),
        "MP-COLOR": D("0.090"),
        "MP-PULPA-MORA": D("57.2"),
        "EM-VASO-150": D(_UNITS["YV-150"][0]),
        "EM-CAJA": D(math.ceil(_UNITS["YV-150"][0] / _UNITS["YV-150"][1])),
    },
    "YV-300": {
        "MP-LECHE": D("550"),
        "MP-AZUCAR": D("56.7"),
        "MP-ESTAB": D("0.412"),
        "MP-LPD": D("7.1"),
        "MP-CULTIVO": D("0.007"),
        "MP-SABOR": D("0.206"),
        "MP-COLOR": D("0.060"),
        "MP-TROZOS-MELOC": D("88.8"),
        "EM-VASO-300": D(_UNITS["YV-300"][0]),
        "EM-CAJA": D(math.ceil(_UNITS["YV-300"][0] / _UNITS["YV-300"][1])),
    },
}


def seed_admin(db: Session) -> None:
    settings = get_settings()
    email = settings.admin_email.strip().lower()
    exists = db.scalar(select(User.id).where(func.lower(User.email) == email))
    if exists is not None:
        return  # never overwrite an existing admin (or its password)
    password = settings.admin_password
    generated = not password
    if generated:
        password = secrets.token_urlsafe(12)
    db.add(
        User(
            email=email,
            name=settings.admin_name,
            password_hash=hash_password(password),
            role="admin",
            is_active=True,
        )
    )
    db.commit()
    if generated:
        # Logged exactly once, at creation time. Not the configured secret.
        logger.warning(
            "ADMIN_PASSWORD no está definido. Se creó el usuario %s con la contraseña "
            "temporal: %s  -> Cámbiela desde Usuarios o defina ADMIN_PASSWORD.",
            email,
            password,
        )
    else:
        logger.info("Usuario administrador %s creado.", email)


def seed_inventory(db: Session) -> None:
    rows = [
        {
            "sku": sku,
            "name": name,
            "category": category,
            "uom": uom,
            "current_stock": D(stock),
            "min_stock": D(min_stock),
            "unit_cost": D(cost),
        }
        for sku, name, category, uom, stock, min_stock, cost in INVENTORY_ITEMS
    ]
    inserted = db.execute(
        pg_insert(InventoryItem)
        .values(rows)
        .on_conflict_do_nothing(index_elements=["sku"])
        .returning(InventoryItem.id, InventoryItem.current_stock)
    ).all()
    # Opening balance as an IN movement so the movement history explains the stock.
    for item_id, stock in inserted:
        if stock and stock > 0:
            db.add(
                StockMovement(
                    item_id=item_id,
                    type="IN",
                    quantity=stock,
                    reason="Stock inicial (semilla)",
                    created_by="sistema",
                )
            )
    db.commit()
    if inserted:
        logger.info("Inventario sembrado: %d ítems nuevos.", len(inserted))


def seed_bom(db: Session) -> None:
    recipe_codes = set(db.scalars(select(Recipe.code)).all())
    sku_to_id = dict(db.execute(select(InventoryItem.sku, InventoryItem.id)).all())
    rows = []
    for recipe_code, lines in BOM.items():
        if recipe_code not in recipe_codes:
            continue  # only for recipes that exist in the SCADA table
        for sku, qty in lines.items():
            item_id = sku_to_id.get(sku)
            if item_id is not None:
                rows.append({"recipe_code": recipe_code, "item_id": item_id, "qty_per_batch": qty})
    if rows:
        db.execute(
            pg_insert(RecipeComponent)
            .values(rows)
            .on_conflict_do_nothing(index_elements=["recipe_code", "item_id"])
        )
    db.commit()


def seed_demo_users(db: Session) -> None:
    if not get_settings().demo_access:
        return
    created = 0
    for role, (email, name) in DEMO_USERS.items():
        if email is None:
            continue
        exists = db.scalar(select(User.id).where(func.lower(User.email) == email))
        if exists is not None:
            continue
        db.add(
            User(
                email=email,
                name=name,
                password_hash=hash_password(secrets.token_urlsafe(16)),
                role=role,
                is_active=True,
            )
        )
        created += 1
    db.commit()
    if created:
        logger.info("Usuarios de demostración creados: %d.", created)


def seed_partners(db: Session) -> None:
    db.execute(
        pg_insert(Supplier)
        .values(
            [
                {"name": n, "tax_id": t, "kind": k, "contact": c, "phone": p, "city": city}
                for n, t, k, c, p, city in SUPPLIERS
            ]
        )
        .on_conflict_do_nothing(index_elements=["name"])
    )
    db.execute(
        pg_insert(Customer)
        .values(
            [
                {"name": n, "tax_id": t, "channel": ch, "city": city, "contact": c}
                for n, t, ch, city, c in CUSTOMERS
            ]
        )
        .on_conflict_do_nothing(index_elements=["name"])
    )
    db.commit()


def run_seed(db: Session) -> None:
    seed_admin(db)
    seed_demo_users(db)
    seed_partners(db)
    seed_inventory(db)
    seed_bom(db)
