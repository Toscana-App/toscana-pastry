import asyncio
import csv as csv_module
import logging
from dataclasses import dataclass
from dataclasses import replace as replace_domain
from decimal import Decimal
from io import StringIO
from pathlib import Path, PurePosixPath
from typing import Dict, Iterable, List, Optional

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import JSONResponse

from api.v1.csv_export import csv_safe
from api.v1.dependencies import (
    get_current_user,
    require_admin,
    require_admin_or_audience,
    require_role,
)
from api.v1.ingredients.dependencies import get_ingredient_repository
from api.v1.money import decimal_to_cents, format_money_cents, money_str
from api.v1.pdf.dependencies import get_pdf_client
from api.v1.pricing.schemas import Audience
from data.accent import accent_fold, validate_search_term
from data.pdf.client import PdfClient
from api.v1.products.dependencies import (
    get_media_root,
    get_product_repository,
)
from api.v1.uploads import read_upload_capped
from api.v1.products.image_service import (
    MAX_IMAGE_BYTES,
    ImageValidationError,
    validate_image,
)
from api.v1.products.schemas import (
    AudiencePricesResponse,
    PriceBreakdownResponse,
    ProductCategoriesResponse,
    ProductCategoryCount,
    ProductCreate,
    ProductDetailResponse,
    ProductListItem,
    ProductListResponse,
    ProductTagCount,
    ProductTagsResponse,
    ProductUpdate,
    RecipeItemInput,
    RecipeItemResponse,
    VariantInput,
    VariantNamesResponse,
    VariantResponse,
)
from api.v1.settings.dependencies import get_settings_repository
from domain.models import (
    BusinessSettings,
    Ingredient,
    Product,
    RecipeItem,
    User,
    UserRole,
    Variant,
)
from domain.pricing import CostBreakdown
from domain.pricing_service import (
    AudienceForbiddenError,
    derive_audience_price,
    resolve_audience,
)
from domain.product_price import ProductPrice, derive_product_price, line_cost_of_item
from domain.store_variants import StoreVariant, cheapest, price_store_variants
from domain.variants import variant_display_name
from domain.repositories import (
    IngredientRepository,
    ProductRepository,
    SettingsRepository,
)
from domain.use_cases import (
    CreateProduct,
    GetSettings,
    ProductPublishBlockedError,
    ProductValidationError,
    UpdateProduct,
)
from domain.variants import VariantDraft, with_variant

router = APIRouter(prefix="/products", tags=["products"])
logger = logging.getLogger(__name__)

_LIST_PAGE_SIZE = 500
_DEFAULT_PAGE_SIZE = 50
_MAX_PAGE_SIZE = 500
_MAX_PRODUCT_TAGS = 10
_MAX_PRODUCT_TAG_LENGTH = 30


def _normalize_tags(tags: Optional[List[str]]) -> Optional[List[str]]:
    if not tags:
        return None
    cleaned: List[str] = []
    seen: set = set()
    for raw in tags:
        value = raw.strip()
        if not value or len(value) > _MAX_PRODUCT_TAG_LENGTH:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"tag invalido: la longitud debe estar entre 1 y "
                    f"{_MAX_PRODUCT_TAG_LENGTH} caracteres"
                ),
            )
        key = value.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(value)
    if len(cleaned) > _MAX_PRODUCT_TAGS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"maximo {_MAX_PRODUCT_TAGS} tags por filtro",
        )
    return cleaned


async def _list_all_products(product_repo: ProductRepository) -> list:
    products: list = []
    page = 1
    while True:
        batch, total = await product_repo.list(
            q=None, category=None, page=page, page_size=_LIST_PAGE_SIZE
        )
        products.extend(batch)
        if not batch or len(products) >= total:
            return products
        page += 1


def _resolve_or_403(user: User, audience: str) -> str:
    try:
        return resolve_audience(user.role, audience)
    except AudienceForbiddenError as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(e),
        ) from e


@dataclass(frozen=True)
class _StoreRow:
    """A product as the store sells it to one audience.

    With flavors, ``price`` is the cheapest flavor ("desde") and
    ``product_price`` that flavor's breakdown.
    """

    product: Product
    price: Decimal
    product_price: ProductPrice
    variants: tuple[StoreVariant, ...] = ()


def _store_row(
    product: Product,
    ingredients_by_id: dict,
    settings: BusinessSettings,
    audience: str,
    *,
    with_stock: bool = False,
) -> _StoreRow | None:
    """None when the store does not sell the product."""
    price = derive_product_price(product, ingredients_by_id, settings)
    if not product.available or not price.complete or price.breakdown is None:
        return None
    if not product.variants:
        return _StoreRow(
            product,
            derive_audience_price(
                price.breakdown.rounded, settings.consumer_markup_pct, audience
            ),
            price,
        )
    variants = price_store_variants(
        product, ingredients_by_id, settings, audience, with_stock=with_stock
    )
    if not variants:
        # PS4 (recommended): hidden only when no flavor has a complete price.
        return None
    best = cheapest(variants)
    return _StoreRow(product, best.price, best.product_price, variants)


async def _build_store_rows(
    product_repo: ProductRepository,
    ingredient_repo: IngredientRepository,
    settings_repo: SettingsRepository,
    resolved: str,
    q: str | None = None,
    tags: list[str] | None = None,
    page: int | None = None,
    page_size: int | None = None,
) -> tuple[list[_StoreRow], int, list[str]]:
    settings = await GetSettings(settings_repo).execute()
    products = await _list_all_products(product_repo)
    ingredients_by_id = await _load_ingredients(ingredient_repo, products)
    rows = [
        row
        for row in (
            _store_row(product, ingredients_by_id, settings, resolved)
            for product in products
        )
        if row is not None
    ]
    if q is not None:
        folded = accent_fold(validate_search_term(q))
        rows = [row for row in rows if folded in accent_fold(row.product.name)]
    if tags:
        wanted = {tag.lower() for tag in tags}
        rows = [
            row
            for row in rows
            if wanted <= {tag.lower() for tag in row.product.tags}
        ]
    total = len(rows)
    categories = sorted({row.product.category for row in rows})
    if page is not None or page_size is not None:
        size = page_size or _DEFAULT_PAGE_SIZE
        start = ((page or 1) - 1) * size
        rows = rows[start : start + size]
    return rows, total, categories


def _pricelist_rows(rows: list[_StoreRow]) -> list[tuple[_StoreRow, str, Decimal]]:
    """(row, name, price): one line per flavor, as "Producto · Sabor" (PS8)."""
    lines: list[tuple[_StoreRow, str, Decimal]] = []
    for row in rows:
        if not row.variants:
            lines.append((row, row.product.name, row.price))
            continue
        for flavor in row.variants:
            lines.append(
                (
                    row,
                    variant_display_name(row.product.name, flavor.variant.name),
                    flavor.price,
                )
            )
    return lines


async def _load_ingredients(
    repo: IngredientRepository, products: Iterable[Product]
) -> Dict[str, Ingredient]:
    ids = {ingredient_id for product in products for ingredient_id in product.ingredient_ids()}
    return {ingredient.id: ingredient for ingredient in await repo.get_many(list(ids))}


def _to_recipe_items(inputs: List[RecipeItemInput]) -> List[RecipeItem]:
    return [
        RecipeItem(ingredient_id=entry.ingredient_id, qty=entry.qty, unit=entry.unit)
        for entry in inputs
    ]


def _to_variant_drafts(inputs: List[VariantInput]) -> List[VariantDraft]:
    return [
        VariantDraft(
            name=entry.name,
            extras=tuple(_to_recipe_items(entry.extras)),
            available=entry.available,
            id=entry.id,
        )
        for entry in inputs
    ]


def _breakdown_response(
    breakdown: Optional[CostBreakdown],
) -> Optional[PriceBreakdownResponse]:
    if breakdown is None:
        return None
    return PriceBreakdownResponse(
        materials=breakdown.materials,
        waste=breakdown.waste,
        materials_con_merma=breakdown.materials_con_merma,
        labor=breakdown.labor,
        gas=breakdown.gas,
        base=breakdown.base,
        margin_pct=breakdown.margin_pct,
        final=breakdown.final,
        rounded=breakdown.rounded,
    )


def _recipe_item_response(
    item: RecipeItem, ingredients_by_id: Dict[str, Ingredient]
) -> RecipeItemResponse:
    ingredient = ingredients_by_id.get(item.ingredient_id)
    missing = (
        ingredient is None
        or ingredient.deleted_at is not None
        or ingredient.price_per_unit == 0
    )
    return RecipeItemResponse(
        ingredient_id=item.ingredient_id,
        ingredient_name=(
            ingredient.name if ingredient is not None else "Insumo desconocido"
        ),
        qty=item.qty,
        unit=item.unit,
        purchase_unit=ingredient.unit if ingredient is not None else None,
        price_per_unit=ingredient.price_per_unit if ingredient is not None else None,
        line_cost=None if missing else line_cost_of_item(item, ingredients_by_id),
        missing=missing,
    )


def _list_item(product: Product, price: ProductPrice) -> ProductListItem:
    return ProductListItem(
        id=product.id,
        name=product.name,
        category=product.category,
        price_final=price.breakdown.rounded if price.complete else None,
        price_per_serving=price.per_serving,
        complete=price.complete,
        available=product.available,
        image_url=product.image_url,
        tags=list(product.tags),
        variant_count=len(product.variants),
    )


def _variant_response(
    product: Product,
    variant: Variant,
    ingredients_by_id: Dict[str, Ingredient],
    settings: BusinessSettings,
) -> VariantResponse:
    price = derive_product_price(
        with_variant(product, variant), ingredients_by_id, settings
    )
    complete = price.complete and price.breakdown is not None
    return VariantResponse(
        id=variant.id,
        name=variant.name,
        available=variant.available,
        position=variant.position,
        extras=[
            _recipe_item_response(item, ingredients_by_id) for item in variant.extras
        ],
        complete=price.complete,
        missing_ingredients=list(price.missing),
        price=_breakdown_response(price.breakdown if complete else None),
        price_per_serving=price.per_serving,
        prices=(
            AudiencePricesResponse(
                revendedores=derive_audience_price(
                    price.breakdown.rounded,
                    settings.consumer_markup_pct,
                    "revendedores",
                ),
                consumidor_final=derive_audience_price(
                    price.breakdown.rounded,
                    settings.consumer_markup_pct,
                    "consumidor_final",
                ),
            )
            if complete
            else None
        ),
    )


def _detail_response(
    product: Product,
    price: ProductPrice,
    ingredients_by_id: Dict[str, Ingredient],
    settings: BusinessSettings,
) -> ProductDetailResponse:
    return ProductDetailResponse(
        id=product.id,
        name=product.name,
        category=product.category,
        description=product.description,
        prep_time_min=product.prep_time_min,
        servings=product.servings,
        difficulty=product.difficulty,
        complete=price.complete,
        missing_ingredients=list(price.missing),
        available=product.available,
        image_url=product.image_url,
        tags=list(product.tags),
        price=_breakdown_response(price.breakdown if price.complete else None),
        price_per_serving=price.per_serving,
        recipe=[
            _recipe_item_response(item, ingredients_by_id)
            for item in product.recipe
        ],
        variants=[
            _variant_response(product, variant, ingredients_by_id, settings)
            for variant in product.variants
        ],
    )


def _build_csv(rows: list[dict[str, str]]) -> str:
    output = StringIO()
    header = list(rows[0].keys()) if rows else ["name", "category", "price"]
    writer = csv_module.writer(output, lineterminator="\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow([csv_safe(row[h]) for h in header])
    return output.getvalue()


@router.get("")
async def list_products(
    q: Optional[str] = Query(default=None, min_length=1, max_length=120),
    category: Optional[str] = Query(default=None, min_length=1, max_length=60),
    tags: Optional[List[str]] = Query(
        default=None, description="Filtro por tags de restriccion (AND)"
    ),
    page: Optional[int] = Query(default=None, ge=1, description="Pagina (opcional)"),
    page_size: Optional[int] = Query(
        default=None, ge=1, le=_MAX_PAGE_SIZE, description="Tamano de pagina (opcional)"
    ),
    audience: Optional[Audience] = Query(
        default=None, description="Audiencia de precios (S3)"
    ),
    repo: ProductRepository = Depends(get_product_repository),
    ingredient_repo: IngredientRepository = Depends(get_ingredient_repository),
    settings_repo: SettingsRepository = Depends(get_settings_repository),
    current_user: User = Depends(require_admin_or_audience),
):
    if audience is not None:
        resolved = _resolve_or_403(current_user, audience)
        rows, total, categories = await _build_store_rows(
            repo, ingredient_repo, settings_repo, resolved, q=q,
            tags=_normalize_tags(tags),
            page=page, page_size=page_size,
        )
        return {
            "audience": resolved,
            "products": [
                {
                    "id": row.product.id,
                    "name": row.product.name,
                    "category": row.product.category,
                    "description": row.product.description,
                    "image_url": row.product.image_url,
                    "tags": list(row.product.tags),
                    "price": money_str(row.price),
                    "price_per_serving": money_str(row.product_price.per_serving),
                    "complete": True,
                    "variant_count": len(row.variants),
                }
                for row in rows
            ],
            "total": total,
            "categories": categories,
        }
    page = page or 1
    page_size = page_size or 20
    if page_size > 100:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="page_size must be <= 100",
        )
    settings = await GetSettings(settings_repo).execute()
    items, total = await repo.list(
        q, category, page, page_size, tags=_normalize_tags(tags)
    )
    categories = await repo.distinct_categories()
    ingredients_by_id = await _load_ingredients(ingredient_repo, items)
    return ProductListResponse(
        items=[
            _list_item(item, derive_product_price(item, ingredients_by_id, settings))
            for item in items
        ],
        total=total,
        page=page,
        page_size=page_size,
        categories=categories,
    )


@router.get("/categories", response_model=ProductCategoriesResponse)
async def list_product_categories(
    repo: ProductRepository = Depends(get_product_repository),
    current_user: User = Depends(require_admin_or_audience),
):
    rows = await repo.category_counts(
        published_only=current_user.role != UserRole.ADMIN
    )
    return ProductCategoriesResponse(
        categories=[
            ProductCategoryCount(name=name, count=count) for name, count in rows
        ]
    )


@router.get("/tags", response_model=ProductTagsResponse)
async def list_product_tags(
    repo: ProductRepository = Depends(get_product_repository),
    current_user: User = Depends(require_admin_or_audience),
):
    rows = await repo.tag_counts(
        published_only=current_user.role != UserRole.ADMIN
    )
    ordered = sorted(rows, key=lambda row: (row[0].lower(), row[0]))
    return ProductTagsResponse(
        tags=[ProductTagCount(name=name, count=count) for name, count in ordered]
    )


@router.get("/variants", response_model=VariantNamesResponse)
async def list_variant_names(
    repo: ProductRepository = Depends(get_product_repository),
    _admin: User = Depends(require_admin),
):
    """Variant names already used by live products, for the admin's suggestions."""
    return VariantNamesResponse(names=await repo.variant_names())


@router.get("/{product_id}")
async def get_product(
    product_id: str,
    audience: Optional[Audience] = Query(
        default=None, description="Audiencia de precios (S3)"
    ),
    repo: ProductRepository = Depends(get_product_repository),
    ingredient_repo: IngredientRepository = Depends(get_ingredient_repository),
    settings_repo: SettingsRepository = Depends(get_settings_repository),
    current_user: User = Depends(require_admin_or_audience),
):
    product = await repo.get(product_id)
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Producto no encontrado"
        )
    settings = await GetSettings(settings_repo).execute()
    ingredients_by_id = await _load_ingredients(ingredient_repo, [product])
    price = derive_product_price(product, ingredients_by_id, settings)
    if audience is not None:
        resolved = _resolve_or_403(current_user, audience)
        row = _store_row(
            product, ingredients_by_id, settings, resolved, with_stock=True
        )
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Producto no encontrado"
            )
        return {
            "id": product.id,
            "name": product.name,
            "category": product.category,
            "description": product.description,
            "image_url": product.image_url,
            "tags": list(product.tags),
            "price": money_str(row.price),
            "servings": product.servings,
            "prep_time_min": product.prep_time_min,
            # Only the audience's own price per flavor: no extras, costs or the
            # other list. "available" is stock for one unit (PS6).
            "variants": [
                {
                    "id": flavor.variant.id,
                    "name": flavor.variant.name,
                    "price": money_str(flavor.price),
                    "available": bool(flavor.in_stock),
                }
                for flavor in row.variants
            ],
        }
    return _detail_response(product, price, ingredients_by_id, settings)


@router.post(
    "", response_model=ProductDetailResponse, status_code=status.HTTP_201_CREATED
)
async def create_product(
    payload: ProductCreate,
    repo: ProductRepository = Depends(get_product_repository),
    ingredient_repo: IngredientRepository = Depends(get_ingredient_repository),
    settings_repo: SettingsRepository = Depends(get_settings_repository),
    _admin: User = Depends(require_admin),
):
    try:
        product = await CreateProduct(repo, ingredient_repo, settings_repo).execute(
            name=payload.name,
            category=payload.category,
            description=payload.description,
            prep_time_min=payload.prep_time_min,
            servings=payload.servings,
            difficulty=payload.difficulty,
            recipe=_to_recipe_items(payload.recipe),
            tags=list(payload.tags),
            variants=_to_variant_drafts(payload.variants),
        )
    except ProductValidationError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e))
    settings = await GetSettings(settings_repo).execute()
    ingredients_by_id = await _load_ingredients(ingredient_repo, [product])
    return _detail_response(
        product, derive_product_price(product, ingredients_by_id, settings),
        ingredients_by_id, settings,
    )


@router.patch("/{product_id}", response_model=ProductDetailResponse)
async def update_product(
    product_id: str,
    payload: ProductUpdate,
    repo: ProductRepository = Depends(get_product_repository),
    ingredient_repo: IngredientRepository = Depends(get_ingredient_repository),
    settings_repo: SettingsRepository = Depends(get_settings_repository),
    _admin: User = Depends(require_admin),
):
    provided = payload.model_dump(exclude_unset=True)
    try:
        saved = await UpdateProduct(repo, ingredient_repo, settings_repo).execute(
            product_id,
            name=provided.get("name"),
            category=provided.get("category"),
            description=provided.get("description"),
            prep_time_min=provided.get("prep_time_min"),
            servings=provided.get("servings"),
            difficulty=provided.get("difficulty"),
            recipe=(
                _to_recipe_items(payload.recipe) if "recipe" in provided else None
            ),
            available=provided.get("available"),
            tags=provided.get("tags"),
            variants=(
                _to_variant_drafts(payload.variants)
                if payload.variants is not None
                else None
            ),
        )
    except ProductValidationError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e))
    except ProductPublishBlockedError as e:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": str(e), "missing_ingredients": e.missing},
        )
    if saved is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Producto no encontrado"
        )
    settings = await GetSettings(settings_repo).execute()
    ingredients_by_id = await _load_ingredients(ingredient_repo, [saved])
    return _detail_response(
        saved, derive_product_price(saved, ingredients_by_id, settings),
        ingredients_by_id, settings,
    )


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product(
    product_id: str,
    repo: ProductRepository = Depends(get_product_repository),
    _admin: User = Depends(require_admin),
):
    existing = await repo.get(product_id)
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Producto no encontrado"
        )
    impacted = await repo.count_orders(product_id)
    await repo.soft_delete(product_id)
    if impacted > 0:
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={"impacted_orders": impacted},
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _stored_image_path(media_root: Path, image_url: str) -> Path:
    name = PurePosixPath(image_url).name
    return media_root / "products" / name


@router.post(
    "/{product_id}/image", status_code=status.HTTP_201_CREATED
)
async def upload_product_image(
    product_id: str,
    file: UploadFile = File(...),
    repo: ProductRepository = Depends(get_product_repository),
    media_root: Path = Depends(get_media_root),
    _admin: User = Depends(require_admin),
):
    product = await repo.get(product_id)
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Producto no encontrado"
        )
    data = await read_upload_capped(file, MAX_IMAGE_BYTES)
    try:
        image_type = validate_image(data)
    except ImageValidationError as e:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"code": e.code, "detail": e.detail},
        )
    products_dir = media_root / "products"
    products_dir.mkdir(parents=True, exist_ok=True)
    if product.image_url is not None:
        _stored_image_path(media_root, product.image_url).unlink(missing_ok=True)
    target = products_dir / f"{product_id}.{image_type}"
    target.write_bytes(data)
    saved = replace_domain(
        product, image_url=f"/media/products/{product_id}.{image_type}"
    )
    await repo.update(saved)
    return {"image_url": saved.image_url}


@router.delete("/{product_id}/image", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product_image(
    product_id: str,
    repo: ProductRepository = Depends(get_product_repository),
    media_root: Path = Depends(get_media_root),
    _admin: User = Depends(require_admin),
):
    product = await repo.get(product_id)
    if product is None or product.image_url is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El producto no tiene imagen",
        )
    _stored_image_path(media_root, product.image_url).unlink(missing_ok=True)
    await repo.update(replace_domain(product, image_url=None))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/pricelist/csv")
async def pricelist_csv(
    audience: Audience = Query(..., description="Audiencia de precios"),
    current_user: User = Depends(
        require_role(UserRole.ADMIN, UserRole.NEGOCIO, UserRole.CUSTOMER)
    ),
    repo: ProductRepository = Depends(get_product_repository),
    ingredient_repo: IngredientRepository = Depends(get_ingredient_repository),
    settings_repo: SettingsRepository = Depends(get_settings_repository),
):
    resolved = _resolve_or_403(current_user, audience)
    store_rows, _, _ = await _build_store_rows(
        repo, ingredient_repo, settings_repo, resolved
    )

    rows = [
        {
            "name": name,
            "category": row.product.category,
            "price": f"${price}",
        }
        for row, name, price in _pricelist_rows(store_rows)
    ]

    csv_content = _build_csv(rows)
    return Response(
        content=csv_content.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="pricelist_{resolved}.csv"'
        },
    )


@router.get("/pricelist/pdf")
async def pricelist_pdf(
    audience: Audience = Query(..., description="Audiencia de precios"),
    current_user: User = Depends(
        require_role(UserRole.ADMIN, UserRole.NEGOCIO, UserRole.CUSTOMER)
    ),
    repo: ProductRepository = Depends(get_product_repository),
    ingredient_repo: IngredientRepository = Depends(get_ingredient_repository),
    settings_repo: SettingsRepository = Depends(get_settings_repository),
    pdf: PdfClient = Depends(get_pdf_client),
):
    resolved = _resolve_or_403(current_user, audience)
    store_rows, _, _ = await _build_store_rows(
        repo, ingredient_repo, settings_repo, resolved
    )

    audience_label = "Revendedores" if resolved == "revendedores" else "Consumidor final"
    settings = await GetSettings(settings_repo).execute()
    rows = [
        {
            "name": name,
            "category": row.product.category,
            "price": format_money_cents(decimal_to_cents(price)),
        }
        for row, name, price in _pricelist_rows(store_rows)
    ]
    pdf_bytes = await asyncio.to_thread(
        pdf.render_pricelist,
        rows,
        audience_label,
        settings.business_name or "",
        settings.footer_text or "",
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="pricelist_{resolved}.pdf"'
        },
    )
