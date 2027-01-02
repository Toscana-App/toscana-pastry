"""Paging a list whose sort key repeats must visit every row exactly once.

Postgres sorts ties in no fixed order and may use a different plan per
LIMIT/OFFSET, so a list ordered only by name can repeat or skip rows across
pages when several rows share the name. The id breaks the tie.
"""

import uuid
from collections.abc import Awaitable, Callable

import pytest

from data.models import (
    CalcDefaultCostORM,
    CalcMaterialCategoryORM,
    CalcMaterialORM,
    CalcProductCategoryORM,
    CalcProductORM,
    CalcSupplierORM,
    IngredientORM,
    ProductORM,
    RecipeItemORM,
)
from data.repositories.calc.sql_calc_default_cost_repository import (
    SQLCalcDefaultCostRepository,
)
from data.repositories.calc.sql_calc_material_category_repository import (
    SQLCalcMaterialCategoryRepository,
)
from data.repositories.calc.sql_calc_material_repository import (
    SQLCalcMaterialRepository,
)
from data.repositories.calc.sql_calc_product_category_repository import (
    SQLCalcProductCategoryRepository,
)
from data.repositories.calc.sql_calc_product_repository import (
    SQLCalcProductRepository,
)
from data.repositories.calc.sql_calc_supplier_repository import (
    SQLCalcSupplierRepository,
)
from data.repositories.sql_ingredient_repository import SQLIngredientRepository
from data.repositories.sql_product_repository import SQLProductRepository

_ROWS = 60
_PAGE_SIZE = 7
_NAME = "Igual"

ListPage = Callable[[int], Awaitable[tuple[list, int]]]


def _row_id(item) -> str:
    # The calc product list returns (product, costs) rows.
    return item[0].id if isinstance(item, tuple) else item.id


def _new_id() -> str:
    return str(uuid.uuid4())


def _product() -> ProductORM:
    product_id = _new_id()
    return ProductORM(
        id=product_id,
        name=_NAME,
        category="Tortas",
        recipe_items=[
            RecipeItemORM(
                id=_new_id(),
                product_id=product_id,
                ingredient_id=_new_id(),
                qty="1",
                unit="g",
            )
        ],
    )


_CASES = {
    "products": (
        _product,
        lambda s: (
            lambda page: SQLProductRepository(s).list(
                q=None, category=None, page=page, page_size=_PAGE_SIZE
            )
        ),
    ),
    "ingredients": (
        lambda: IngredientORM(id=_new_id(), name=_NAME, unit="g", price_per_unit="1"),
        lambda s: (
            lambda page: SQLIngredientRepository(s).list(
                q=None, status=None, page=page, page_size=_PAGE_SIZE
            )
        ),
    ),
    "calc_materials": (
        lambda: CalcMaterialORM(id=_new_id(), name=_NAME),
        lambda s: (
            lambda page: SQLCalcMaterialRepository(s).list(
                q=None,
                category_id=None,
                supplier_id=None,
                status_filter=None,
                page=page,
                page_size=_PAGE_SIZE,
            )
        ),
    ),
    "calc_suppliers": (
        lambda: CalcSupplierORM(id=_new_id(), name=_NAME),
        lambda s: (
            lambda page: SQLCalcSupplierRepository(s).list(
                q=None, page=page, page_size=_PAGE_SIZE
            )
        ),
    ),
    "calc_material_categories": (
        lambda: CalcMaterialCategoryORM(id=_new_id(), name=_NAME),
        lambda s: (
            lambda page: SQLCalcMaterialCategoryRepository(s).list(
                q=None, page=page, page_size=_PAGE_SIZE
            )
        ),
    ),
    "calc_product_categories": (
        lambda: CalcProductCategoryORM(id=_new_id(), name=_NAME),
        lambda s: (
            lambda page: SQLCalcProductCategoryRepository(s).list(
                q=None, page=page, page_size=_PAGE_SIZE
            )
        ),
    ),
    "calc_default_costs": (
        lambda: CalcDefaultCostORM(
            id=_new_id(),
            name=_NAME,
            type="labor",
            default_unit_cost_or_rate="100",
            default_quantity_or_minutes="1",
        ),
        lambda s: (
            lambda page: SQLCalcDefaultCostRepository(s).list(
                q=None, type_filter=None, page=page, page_size=_PAGE_SIZE
            )
        ),
    ),
    "calc_products_asc": (
        lambda: CalcProductORM(
            id=_new_id(),
            name=_NAME,
            margin_percent="0",
            discount_percent="0",
            tax_percent="0",
        ),
        lambda s: (
            lambda page: SQLCalcProductRepository(s).list(
                q=None,
                category_id=None,
                status_filter=None,
                page=page,
                page_size=_PAGE_SIZE,
            )
        ),
    ),
    "calc_products_desc": (
        lambda: CalcProductORM(
            id=_new_id(),
            name=_NAME,
            margin_percent="0",
            discount_percent="0",
            tax_percent="0",
        ),
        lambda s: (
            lambda page: SQLCalcProductRepository(s).list(
                q=None,
                category_id=None,
                status_filter=None,
                page=page,
                page_size=_PAGE_SIZE,
                dir="desc",
            )
        ),
    ),
}


async def _page_ids(list_page: ListPage) -> list[str]:
    ids: list[str] = []
    page = 1
    while True:
        items, total = await list_page(page)
        ids.extend(_row_id(item) for item in items)
        if page * _PAGE_SIZE >= total:
            return ids
        page += 1


@pytest.mark.asyncio
@pytest.mark.parametrize("case", sorted(_CASES))
async def test_pages_cover_every_row_once_when_names_repeat(db_session, case):
    make_row, make_list_page = _CASES[case]
    db_session.add_all(make_row() for _ in range(_ROWS))
    await db_session.commit()

    ids = await _page_ids(make_list_page(db_session))

    assert len(ids) == _ROWS
    assert len(set(ids)) == _ROWS
