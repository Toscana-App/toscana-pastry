import pytest
import pytest_asyncio

from data.repositories.sql_customer_repository import SQLCustomerRepository
from domain.orders import Customer


@pytest_asyncio.fixture
async def customer_repo(db_session):
    return SQLCustomerRepository(db_session)


@pytest.mark.asyncio
async def test_list_search_treats_like_wildcards_as_literals(
    customer_repo: SQLCustomerRepository,
):
    await customer_repo.get_or_create(Customer(name="Ana_Ruiz", phone="351 111 1111"))
    await customer_repo.get_or_create(Customer(name="AnaXRuiz", phone="351 222 2222"))

    customers, total = await customer_repo.list(q="a_r", page=1, page_size=20)
    _, percent_total = await customer_repo.list(q="%", page=1, page_size=20)

    assert [customer.name for customer in customers] == ["Ana_Ruiz"]
    assert total == 1
    assert percent_total == 0


@pytest.mark.asyncio
async def test_list_search_by_phone_ignores_surrounding_spaces(
    customer_repo: SQLCustomerRepository,
):
    await customer_repo.get_or_create(Customer(name="Ana", phone="351 111 1111"))

    _, total = await customer_repo.list(q=" 3511 ", page=1, page_size=20)

    assert total == 1
