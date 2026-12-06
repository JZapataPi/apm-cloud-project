from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select, text

from app.api.deps import AdminUser, CurrentUser, DbSession, Pagination
from app.models import Recipe
from app.schemas.common import Page
from app.schemas.recipes import (
    BomLine,
    RecipeDetail,
    RecipeOut,
    RecipeStats,
    RecipeUpdate,
    RecipeUpdateResult,
)
from app.services.bom import to_decimal
from app.services.inventory import bom_lines

router = APIRouter(prefix="/api/recipes", tags=["Recetas"])

SCADA_NOTICE = (
    "Las recetas son propiedad del SCADA: al reiniciar Node-RED vuelve a sembrarlas desde su "
    "propia configuración y controla la línea con su copia en memoria. Los cambios hechos "
    "desde el MES son informativos para el MES y pueden sobrescribirse."
)

_STATS_SQL = text(
    """
    SELECT COUNT(*) AS batch_count,
           COALESCE(SUM(units_produced), 0) AS total_produced,
           COALESCE(SUM(units_packaged), 0) AS total_packaged,
           MAX(started_at) AS last_batch_at
      FROM batches WHERE recipe = :code
    """
)

_AVG_FINAL_OEE_SQL = text(
    """
    SELECT AVG(oee) FROM (
        SELECT DISTINCT ON (batch_id) batch_id, oee
          FROM oee_samples
         WHERE batch_id IN (SELECT id FROM batches WHERE recipe = :code)
         ORDER BY batch_id, ts DESC
    ) last_per_batch
    """
)


def _detail(db, recipe: Recipe) -> dict:
    lines = bom_lines(db, recipe.code)
    components = []
    total_cost = to_decimal(0)
    has_cost = False
    for line in lines:
        line_cost = None
        if line["unit_cost"] is not None:
            line_cost = to_decimal(line["unit_cost"]) * to_decimal(line["qty_per_batch"])
            total_cost += line_cost
            has_cost = True
        components.append(
            BomLine(
                item_id=line["item_id"],
                sku=line["sku"],
                name=line["name"],
                uom=line["uom"],
                category=line["category"],
                qty_per_batch=line["qty_per_batch"],
                unit_cost=line["unit_cost"],
                line_cost=line_cost,
            )
        )
    stats = db.execute(_STATS_SQL, {"code": recipe.code}).mappings().one()
    avg_oee = db.execute(_AVG_FINAL_OEE_SQL, {"code": recipe.code}).scalar_one_or_none()
    return {
        **RecipeOut.model_validate(recipe).model_dump(),
        "components": components,
        "bom_cost": total_cost if has_cost else None,
        "stats": RecipeStats(**stats, avg_final_oee=avg_oee),
        "scada_notice": SCADA_NOTICE,
    }


def _get_recipe(db, code: str) -> Recipe:
    recipe = db.get(Recipe, code)
    if recipe is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Receta {code} no encontrada.")
    return recipe


@router.get("", response_model=Page[RecipeOut], summary="Listar recetas")
def list_recipes(db: DbSession, page: Pagination, _user: CurrentUser) -> Page[RecipeOut]:
    """Recetas del SCADA ordenadas por código (tabla pequeña: use page_size=100 para todas)."""
    total = db.scalar(select(func.count()).select_from(Recipe)) or 0
    recipes = db.scalars(
        select(Recipe).order_by(Recipe.code).offset(page.offset).limit(page.page_size)
    ).all()
    return Page[RecipeOut](
        items=[RecipeOut.model_validate(r) for r in recipes],
        total=total,
        page=page.page,
        page_size=page.page_size,
    )


@router.get("/{code}", response_model=RecipeDetail, summary="Ficha de producto")
def get_recipe(code: str, db: DbSession, _user: CurrentUser) -> RecipeDetail:
    """Receta + lista de materiales (BOM por lote estándar) + estadísticas de lotes."""
    return RecipeDetail(**_detail(db, _get_recipe(db, code)))


@router.put(
    "/{code}",
    response_model=RecipeUpdateResult,
    summary="Editar receta (solo admin)",
    responses={409: {"description": "Cambio de speed_ref_twin sin confirmación"}},
)
def update_recipe(code: str, body: RecipeUpdate, db: DbSession, _admin: AdminUser) -> RecipeUpdateResult:
    """Edita los campos de la receta en la tabla compartida `recipes`.

    **Advertencia:** `speed_ref_twin` es la velocidad calibrada del gemelo digital que el SCADA
    usa para calcular el OEE; cambiarla requiere `confirm_speed_ref_twin_change=true`.

    **Nota:** el SCADA vuelve a sembrar las recetas desde su propia configuración cuando
    Node-RED se reinicia y controla la línea con su copia en memoria, por lo que estos
    cambios son informativos para el MES.
    """
    recipe = _get_recipe(db, code)
    fields = body.model_dump(exclude_unset=True, exclude={"confirm_speed_ref_twin_change"})
    if (
        "speed_ref_twin" in fields
        and fields["speed_ref_twin"] is not None
        and fields["speed_ref_twin"] != recipe.speed_ref_twin
        and not body.confirm_speed_ref_twin_change
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "speed_ref_twin es la velocidad calibrada del gemelo que el SCADA usa para el OEE. "
            "Cambiarla altera el cálculo del rendimiento; confirme con "
            "confirm_speed_ref_twin_change=true.",
        )
    for key in ("name", "route", "fill_ml", "speed_nominal", "speed_ref_twin", "target_units", "units_per_box"):
        if key in fields and fields[key] is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"El campo {key} no puede ser nulo.")
    for key, value in fields.items():
        setattr(recipe, key, value)
    db.commit()
    return RecipeUpdateResult(**_detail(db, recipe), message="Receta actualizada. " + SCADA_NOTICE)
