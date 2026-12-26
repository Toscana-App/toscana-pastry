"""US-SAB-06: the cart repository works per line (product, variant)."""

import pytest
import pytest_asyncio
from sqlalchemy import select

from data.models import CartItemORM, ProductORM, ProductVariantORM, UserORM
from data.repositories.sql_cart_repository import CartLineRow, SQLCartRepository
from domain.cart import MAX_QTY


@pytest_asyncio.fixture
async def seeded(db_session):
    db_session.add_all(
        [
            UserORM(id="u1", email="u1@example.com", role="customer"),
            UserORM(id="u2", email="u2@example.com", role="customer"),
        ]
    )
    db_session.add(ProductORM(id="p1", name="Budín", category="Budines"))
    await db_session.flush()
    db_session.add_all(
        [
            ProductVariantORM(id="v-choco", product_id="p1", name="Chocolate"),
            ProductVariantORM(id="v-limon", product_id="p1", name="Limón"),
        ]
    )
    await db_session.commit()


@pytest.fixture
def repo(db_session, seeded):
    return SQLCartRepository(db_session)


async def test_line_without_variant_reads_like_today(repo):
    await repo.set_qty("u1", "p1", None, 2)
    await repo.commit()
    lines, coupon = await repo.get_state("u1")
    assert coupon is None
    assert len(lines) == 1
    line = lines[0]
    assert isinstance(line, CartLineRow)
    assert (line.product_id, line.variant_id, line.qty) == ("p1", None, 2)
    assert line.line_id


async def test_two_variants_of_the_same_product_are_two_lines(repo):
    await repo.set_qty("u1", "p1", "v-choco", 1)
    await repo.set_qty("u1", "p1", "v-limon", 3)
    await repo.commit()
    lines, _ = await repo.get_state("u1")
    assert sorted((line.variant_id, line.qty) for line in lines) == [
        ("v-choco", 1),
        ("v-limon", 3),
    ]
    assert await repo.count_items("u1") == 2


async def test_set_qty_replaces(repo):
    await repo.set_qty("u1", "p1", "v-choco", 4)
    await repo.set_qty("u1", "p1", "v-choco", 2)
    await repo.commit()
    line = await repo.get_line("u1", "p1", "v-choco")
    assert line is not None
    assert line.qty == 2
    assert await repo.count_items("u1") == 1


async def test_add_qty_sums_and_caps(repo):
    assert await repo.add_qty("u1", "p1", "v-choco", 2) == 2
    assert await repo.add_qty("u1", "p1", "v-choco", 3) == 5
    assert await repo.add_qty("u1", "p1", "v-choco", MAX_QTY) == MAX_QTY
    await repo.commit()
    line = await repo.get_line("u1", "p1", "v-choco")
    assert line is not None
    assert line.qty == MAX_QTY


async def test_add_qty_without_variant_is_its_own_line(repo):
    await repo.add_qty("u1", "p1", None, 1)
    await repo.add_qty("u1", "p1", None, 1)
    await repo.add_qty("u1", "p1", "v-choco", 1)
    await repo.commit()
    plain = await repo.get_line("u1", "p1", None)
    assert plain is not None
    assert plain.qty == 2
    assert await repo.count_items("u1") == 2


async def test_get_line_is_scoped_to_the_user(repo):
    await repo.set_qty("u1", "p1", None, 1)
    await repo.commit()
    assert await repo.get_line("u2", "p1", None) is None


async def test_remove_line_by_id(repo):
    await repo.set_qty("u1", "p1", "v-choco", 1)
    await repo.set_qty("u1", "p1", "v-limon", 1)
    await repo.commit()
    choco = await repo.get_line("u1", "p1", "v-choco")
    assert choco is not None
    assert await repo.remove_line("u1", choco.line_id) is True
    await repo.commit()
    lines, _ = await repo.get_state("u1")
    assert [line.variant_id for line in lines] == ["v-limon"]


async def test_remove_line_of_another_user_is_refused(repo):
    await repo.set_qty("u1", "p1", None, 1)
    await repo.commit()
    line = await repo.get_line("u1", "p1", None)
    assert line is not None
    assert await repo.remove_line("u2", line.line_id) is False
    assert await repo.get_line("u1", "p1", None) is not None


async def test_removing_the_last_line_clears_the_coupon(repo):
    await repo.set_qty("u1", "p1", None, 1)
    await repo.set_coupon_code("u1", "PROMO")
    await repo.commit()
    line = await repo.get_line("u1", "p1", None)
    assert line is not None
    await repo.remove_line("u1", line.line_id)
    await repo.commit()
    _, coupon = await repo.get_state("u1")
    assert coupon is None


async def test_delete_lines_drops_every_variant_of_the_product(repo, db_session):
    await repo.set_qty("u1", "p1", None, 1)
    await repo.set_qty("u1", "p1", "v-choco", 1)
    await repo.commit()
    assert await repo.delete_lines("u1", ["p1"]) == 2
    await repo.commit()
    rows = (await db_session.execute(select(CartItemORM))).scalars().all()
    assert rows == []


async def test_writes_do_not_commit(repo, db_session):
    await repo.set_qty("u1", "p1", "v-choco", 1)
    await db_session.rollback()
    assert await repo.get_line("u1", "p1", "v-choco") is None
