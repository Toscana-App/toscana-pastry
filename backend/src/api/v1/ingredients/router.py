from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import JSONResponse

from api.v1.dependencies import require_admin
from api.v1.ingredients.dependencies import get_ingredient_repository
from api.v1.ingredients.schemas import (
    ImportRequest,
    ImportResponse,
    IngredientCreate,
    IngredientDetailResponse,
    IngredientListResponse,
    IngredientResponse,
    IngredientUpdate,
    MovementListResponse,
    StockAdjustment,
    StockAdjustmentResponse,
    StockMovementResponse,
)
from api.v1.money import cents_to_decimal
from domain.ingredients_import import ImportLineError, parse_import_line
from domain.models import (
    Ingredient,
    IngredientInUseError,
    StockMovement,
    StockStatus,
    User,
)
from domain.repositories import IngredientRepository
from domain.stock import InsufficientStockError, apply_movement, stock_status

router = APIRouter(prefix="/ingredients", tags=["ingredients"])

_MOVEMENTS_IN_DETAIL_LIMIT = 50
INGREDIENT_IN_USE_DETAIL = "El insumo se usa en recetas activas y no se puede borrar."


def _to_response(ingredient: Ingredient) -> IngredientResponse:
    return IngredientResponse(
        id=ingredient.id,
        name=ingredient.name,
        unit=ingredient.unit,
        price_per_unit=ingredient.price_per_unit,
        stock_qty=ingredient.stock_qty,
        low_stock_threshold=ingredient.low_stock_threshold,
        status=stock_status(ingredient.stock_qty, ingredient.low_stock_threshold).value,
    )


def _movement_response(movement: StockMovement) -> StockMovementResponse:
    return StockMovementResponse(
        id=movement.id,
        qty_delta=movement.qty_delta,
        reason=movement.reason,
        ref=movement.ref,
        created_at=movement.created_at,
    )


@router.get("", response_model=IngredientListResponse)
async def list_ingredients(
    q: str | None = Query(default=None, min_length=1, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    status_: StockStatus | None = Query(default=None, alias="status"),
    repo: IngredientRepository = Depends(get_ingredient_repository),
    current_user: User = Depends(require_admin),
):
    items, total = await repo.list(q, status_, page, page_size)
    return IngredientListResponse(
        items=[_to_response(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=IngredientResponse, status_code=status.HTTP_201_CREATED)
async def create_ingredient(
    payload: IngredientCreate,
    repo: IngredientRepository = Depends(get_ingredient_repository),
    _admin: User = Depends(require_admin),
):
    try:
        data = payload.model_dump()
        data["price_per_unit"] = cents_to_decimal(data["price_per_unit"])
        ingredient = Ingredient(**data)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)
        ) from e
    initial_movement = None
    if ingredient.stock_qty > 0:
        initial_movement = StockMovement(
            qty_delta=ingredient.stock_qty,
            reason="compra",
            ref="inicial",
            ingredient_id=ingredient.id,
        )
    await repo.create(ingredient, initial_movement)
    return _to_response(ingredient)


@router.post(
    "/import", response_model=ImportResponse, status_code=status.HTTP_201_CREATED
)
async def import_ingredients(
    payload: ImportRequest,
    repo: IngredientRepository = Depends(get_ingredient_repository),
    _admin: User = Depends(require_admin),
):
    created = 0
    errors = []
    for index, line in enumerate(payload.lines, start=1):
        try:
            parsed = parse_import_line(line)
            ingredient = Ingredient(
                name=parsed.name,
                unit=parsed.unit,
                price_per_unit=parsed.price_per_unit,
                stock_qty=parsed.qty,
            )
        except (ImportLineError, ValueError) as e:
            errors.append({"line": index, "message": str(e)})
            continue
        initial_movement = None
        if parsed.qty > 0:
            initial_movement = StockMovement(
                qty_delta=parsed.qty,
                reason="compra",
                ref="inicial",
                ingredient_id=ingredient.id,
            )
        await repo.create(ingredient, initial_movement)
        created += 1
    return ImportResponse(created=created, errors=errors)


@router.get("/{ingredient_id}", response_model=IngredientDetailResponse)
async def get_ingredient(
    ingredient_id: str,
    include_movements: bool = Query(default=False),
    repo: IngredientRepository = Depends(get_ingredient_repository),
    current_user: User = Depends(require_admin),
):
    ingredient = await repo.get(ingredient_id)
    if ingredient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Ingrediente no encontrado"
        )
    movements = None
    if include_movements:
        movement_items, _ = await repo.list_movements(
            ingredient_id, 1, _MOVEMENTS_IN_DETAIL_LIMIT
        )
        movements = [_movement_response(m) for m in movement_items]
    return IngredientDetailResponse(
        ingredient=_to_response(ingredient), movements=movements
    )


@router.patch("/{ingredient_id}", response_model=IngredientResponse)
async def update_ingredient(
    ingredient_id: str,
    payload: IngredientUpdate,
    repo: IngredientRepository = Depends(get_ingredient_repository),
    _admin: User = Depends(require_admin),
):
    existing = await repo.get(ingredient_id)
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Ingrediente no encontrado"
        )
    updates = {
        key: value
        for key, value in payload.model_dump(exclude_unset=True).items()
        if value is not None
    }
    if "price_per_unit" in updates:
        updates["price_per_unit"] = cents_to_decimal(updates["price_per_unit"])
    try:
        updated = Ingredient(
            name=updates.get("name", existing.name),
            unit=updates.get("unit", existing.unit),
            price_per_unit=updates.get("price_per_unit", existing.price_per_unit),
            stock_qty=existing.stock_qty,
            low_stock_threshold=updates.get(
                "low_stock_threshold", existing.low_stock_threshold
            ),
            id=existing.id,
            deleted_at=existing.deleted_at,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)
        ) from e
    saved = await repo.update(updated)
    if saved is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Ingrediente no encontrado"
        )
    return _to_response(saved)


@router.delete("/{ingredient_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_ingredient(
    ingredient_id: str,
    repo: IngredientRepository = Depends(get_ingredient_repository),
    _admin: User = Depends(require_admin),
):
    try:
        deleted = await repo.soft_delete(ingredient_id)
    except IngredientInUseError as e:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "detail": INGREDIENT_IN_USE_DETAIL,
                "impacted_recipes": e.impacted_recipes,
            },
        )
    if deleted is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Ingrediente no encontrado"
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{ingredient_id}/stock", response_model=StockAdjustmentResponse)
async def adjust_stock(
    ingredient_id: str,
    payload: StockAdjustment,
    repo: IngredientRepository = Depends(get_ingredient_repository),
    _admin: User = Depends(require_admin),
):
    ingredient = await repo.get_for_update(ingredient_id)
    if ingredient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Ingrediente no encontrado"
        )
    try:
        updated, movement = apply_movement(
            ingredient, payload.delta, payload.reason, payload.ref
        )
    except (InsufficientStockError, ValueError) as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)
        ) from e
    saved = await repo.add_movement(ingredient_id, movement, updated.stock_qty)
    if saved is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Ingrediente no encontrado"
        )
    return StockAdjustmentResponse(
        stock_qty=updated.stock_qty, movement=_movement_response(saved)
    )


@router.get("/{ingredient_id}/movements", response_model=MovementListResponse)
async def list_movements(
    ingredient_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    repo: IngredientRepository = Depends(get_ingredient_repository),
    current_user: User = Depends(require_admin),
):
    ingredient = await repo.get(ingredient_id)
    if ingredient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Ingrediente no encontrado"
        )
    items, total = await repo.list_movements(ingredient_id, page, page_size)
    return MovementListResponse(
        items=[_movement_response(m) for m in items],
        total=total,
        page=page,
        page_size=page_size,
    )
