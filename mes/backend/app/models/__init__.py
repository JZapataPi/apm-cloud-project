from app.models.base import Base
from app.models.erp import (
    ERP_TABLES,
    Customer,
    MilkReception,
    PurchaseOrder,
    PurchaseOrderLine,
    SalesOrder,
    SalesOrderLine,
    Supplier,
)
from app.models.mes import (
    MES_TABLES as _CORE_MES_TABLES,
    InventoryItem,
    ProductionOrder,
    ProductionOrderBatch,
    QualityCheck,
    RecipeComponent,
    StockMovement,
    User,
)
from app.models.scada import SCADA_TABLES, Alarm, Batch, OeeSample, Recipe, TagHistory

# Tables created by the backend at startup (core MES + ERP). SCADA tables excluded.
MES_TABLES = [*_CORE_MES_TABLES, *ERP_TABLES]

__all__ = [
    "Base",
    "ERP_TABLES",
    "MES_TABLES",
    "SCADA_TABLES",
    "Alarm",
    "Batch",
    "Customer",
    "InventoryItem",
    "MilkReception",
    "OeeSample",
    "ProductionOrder",
    "ProductionOrderBatch",
    "PurchaseOrder",
    "PurchaseOrderLine",
    "QualityCheck",
    "Recipe",
    "RecipeComponent",
    "SalesOrder",
    "SalesOrderLine",
    "StockMovement",
    "Supplier",
    "TagHistory",
    "User",
]
