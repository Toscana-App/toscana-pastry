"""Domain tests for purchase orders (Ola 1 T1, BE-PO-06..11, 19).

Pure domain only: no DB, no HTTP. Quantities are Decimal, unit_price is
integer cents (Money convention at the API edge).
"""

from decimal import Decimal

import pytest

from domain.purchase_orders import (
    MAX_STOCK_QTY,
    MAX_UNIT_PRICE_CENTS,
    CloseWithRemainderError,
    InvalidPurchaseOrderTransitionError,
    OverReceptionError,
    PurchaseOrderStatus,
    PurchaseOrderValidationError,
    close_purchase_order,
    create_purchase_order,
    effective_unit_price,
    has_remainder,
    is_known_status,
    is_open_status,
    receive_purchase_order,
    send_purchase_order,
    update_purchase_order,
)


def _order(**kwargs):
    defaults = {
        "supplier_id": "sup-1",
        "supplier_name": "Proveedor Uno",
        "lines": [
            {
                "ingredient_id": "ing-h",
                "qty_ordered": Decimal("20"),
                "unit_price": 1200,
            },
            {"ingredient_id": "ing-z", "qty_ordered": Decimal("10"), "unit_price": 500},
        ],
    }
    defaults.update(kwargs)
    return create_purchase_order(**defaults)


def _sent(**kwargs):
    return send_purchase_order(_order(**kwargs))


def _receive(order, lines):
    return receive_purchase_order(order, lines)


# --- creation -------------------------------------------------------------


def test_create_starts_as_draft_with_zero_received():
    order = _order()
    assert order.status is PurchaseOrderStatus.DRAFT
    assert all(line.qty_received == Decimal("0") for line in order.lines)
    assert order.lines[0].qty_remaining == Decimal("20")


def test_create_requires_lines():
    with pytest.raises(PurchaseOrderValidationError):
        _order(lines=[])


def test_create_rejects_more_than_100_lines():
    lines = [
        {"ingredient_id": f"ing-{i}", "qty_ordered": Decimal("1"), "unit_price": 1}
        for i in range(101)
    ]
    with pytest.raises(PurchaseOrderValidationError):
        _order(lines=lines)


def test_create_rejects_duplicate_ingredient():
    lines = [
        {"ingredient_id": "ing-h", "qty_ordered": Decimal("1"), "unit_price": 1},
        {"ingredient_id": "ing-h", "qty_ordered": Decimal("2"), "unit_price": 1},
    ]
    with pytest.raises(PurchaseOrderValidationError):
        _order(lines=lines)


@pytest.mark.parametrize("qty", ["0", "-1", "NaN", "Infinity"])
def test_create_rejects_non_positive_or_non_finite_qty(qty):
    lines = [{"ingredient_id": "ing-h", "qty_ordered": Decimal(qty), "unit_price": 1}]
    with pytest.raises(PurchaseOrderValidationError):
        _order(lines=lines)


def test_create_rejects_qty_above_max():
    lines = [
        {
            "ingredient_id": "ing-h",
            "qty_ordered": MAX_STOCK_QTY + Decimal("1"),
            "unit_price": 1,
        }
    ]
    with pytest.raises(PurchaseOrderValidationError):
        _order(lines=lines)


@pytest.mark.parametrize("price", [-1, MAX_UNIT_PRICE_CENTS + 1])
def test_create_rejects_unit_price_out_of_range(price):
    lines = [
        {"ingredient_id": "ing-h", "qty_ordered": Decimal("1"), "unit_price": price}
    ]
    with pytest.raises(PurchaseOrderValidationError):
        _order(lines=lines)


def test_create_rejects_blank_supplier():
    with pytest.raises(PurchaseOrderValidationError):
        _order(supplier_id="  ")
    with pytest.raises(PurchaseOrderValidationError):
        _order(supplier_name="")


# --- send ------------------------------------------------------------------


def test_send_moves_draft_to_sent():
    assert _sent().status is PurchaseOrderStatus.SENT


def test_send_from_sent_is_rejected():
    with pytest.raises(InvalidPurchaseOrderTransitionError):
        send_purchase_order(_sent())


# --- receive ---------------------------------------------------------------


def test_receive_partial_moves_to_partially_received():
    result = _receive(
        _sent(),
        [{"ingredient_id": "ing-h", "qty_received": Decimal("8"), "unit_price": None}],
    )
    assert result.order.status is PurchaseOrderStatus.PARTIALLY_RECEIVED
    assert result.order.lines[0].qty_received == Decimal("8")
    assert result.order.lines[0].qty_remaining == Decimal("12")
    assert result.order.lines[1].qty_received == Decimal("0")
    assert len(result.movements) == 1
    assert result.movements[0].ingredient_id == "ing-h"
    assert result.movements[0].qty_delta == Decimal("8")
    assert result.movements[0].reason == "compra"
    assert result.movements[0].ref == result.order.id


def test_receive_in_two_batches_completes_order():
    first = _receive(
        _sent(),
        [{"ingredient_id": "ing-h", "qty_received": Decimal("8"), "unit_price": 1500}],
    )
    assert first.order.status is PurchaseOrderStatus.PARTIALLY_RECEIVED
    second = _receive(
        first.order,
        [
            {
                "ingredient_id": "ing-h",
                "qty_received": Decimal("12"),
                "unit_price": None,
            },
            {
                "ingredient_id": "ing-z",
                "qty_received": Decimal("10"),
                "unit_price": 500,
            },
        ],
    )
    assert second.order.status is PurchaseOrderStatus.CLOSED
    assert has_remainder(second.order) is False


def test_receive_without_unit_price_uses_ordered_price():
    result = _receive(
        _sent(),
        [{"ingredient_id": "ing-h", "qty_received": Decimal("20"), "unit_price": None}],
    )
    assert result.movements[0].unit_price == 1200


def test_receive_with_unit_price_uses_received_price_for_movement():
    result = _receive(
        _sent(),
        [{"ingredient_id": "ing-h", "qty_received": Decimal("5"), "unit_price": 2000}],
    )
    # The line keeps the ordered price; the movement carries the received cost (D2).
    assert result.order.lines[0].unit_price == 1200
    assert result.movements[0].unit_price == 2000


def test_effective_unit_price_prefers_received_price():
    line = _order().lines[0]
    assert effective_unit_price(line, 2000) == 2000
    assert effective_unit_price(line, None) == 1200


def test_receive_over_by_one_in_single_request_is_rejected():
    # BE-PO-08: H 5 ok but Z 11 > 10 -> whole request rejected.
    with pytest.raises(OverReceptionError):
        _receive(
            _sent(),
            [
                {
                    "ingredient_id": "ing-h",
                    "qty_received": Decimal("5"),
                    "unit_price": None,
                },
                {
                    "ingredient_id": "ing-z",
                    "qty_received": Decimal("11"),
                    "unit_price": None,
                },
            ],
        )


def test_receive_over_across_batches_is_rejected():
    # BE-PO-09: 8 already received of 20, receiving 12.001 must fail.
    first = _receive(
        _sent(),
        [{"ingredient_id": "ing-h", "qty_received": Decimal("8"), "unit_price": None}],
    )
    with pytest.raises(OverReceptionError):
        _receive(
            first.order,
            [
                {
                    "ingredient_id": "ing-h",
                    "qty_received": Decimal("12.001"),
                    "unit_price": None,
                }
            ],
        )


@pytest.mark.parametrize("status_order", ["draft", "closed"])
def test_receive_in_invalid_state_is_rejected(status_order):
    # BE-PO-10
    order = (
        _order()
        if status_order == "draft"
        else _receive(
            _sent(),
            [
                {
                    "ingredient_id": "ing-h",
                    "qty_received": Decimal("20"),
                    "unit_price": None,
                },
                {
                    "ingredient_id": "ing-z",
                    "qty_received": Decimal("10"),
                    "unit_price": None,
                },
            ],
        ).order
    )
    assert order.status is PurchaseOrderStatus(status_order)
    with pytest.raises(InvalidPurchaseOrderTransitionError):
        _receive(
            order,
            [
                {
                    "ingredient_id": "ing-h",
                    "qty_received": Decimal("1"),
                    "unit_price": None,
                }
            ],
        )


def test_receive_rejects_unknown_ingredient():
    with pytest.raises(PurchaseOrderValidationError):
        _receive(
            _sent(),
            [
                {
                    "ingredient_id": "ing-unknown",
                    "qty_received": Decimal("1"),
                    "unit_price": None,
                }
            ],
        )


def test_receive_rejects_duplicate_ingredient_in_request():
    with pytest.raises(PurchaseOrderValidationError):
        _receive(
            _sent(),
            [
                {
                    "ingredient_id": "ing-h",
                    "qty_received": Decimal("1"),
                    "unit_price": None,
                },
                {
                    "ingredient_id": "ing-h",
                    "qty_received": Decimal("2"),
                    "unit_price": None,
                },
            ],
        )


@pytest.mark.parametrize("qty", ["0", "-1", "NaN"])
def test_receive_rejects_non_positive_or_non_finite_qty(qty):
    with pytest.raises(PurchaseOrderValidationError):
        _receive(
            _sent(),
            [
                {
                    "ingredient_id": "ing-h",
                    "qty_received": Decimal(qty),
                    "unit_price": None,
                }
            ],
        )


def test_receive_rejects_empty_lines():
    with pytest.raises(PurchaseOrderValidationError):
        _receive(_sent(), [])


def test_receive_rejects_negative_unit_price():
    with pytest.raises(PurchaseOrderValidationError):
        _receive(
            _sent(),
            [
                {
                    "ingredient_id": "ing-h",
                    "qty_received": Decimal("1"),
                    "unit_price": -5,
                }
            ],
        )


# --- close -----------------------------------------------------------------


def test_close_partially_received_with_void_keeps_received_qty():
    # BE-PO-06
    partial = _receive(
        _sent(),
        [{"ingredient_id": "ing-h", "qty_received": Decimal("8"), "unit_price": None}],
    ).order
    closed = close_purchase_order(partial, void_remaining=True)
    assert closed.status is PurchaseOrderStatus.CLOSED
    assert closed.lines[0].qty_received == Decimal("8")
    assert closed.lines[1].qty_received == Decimal("0")


@pytest.mark.parametrize("void_remaining", [None, False])
def test_close_with_remainder_without_flag_is_rejected(void_remaining):
    # BE-PO-07
    partial = _receive(
        _sent(),
        [{"ingredient_id": "ing-h", "qty_received": Decimal("8"), "unit_price": None}],
    ).order
    with pytest.raises(CloseWithRemainderError):
        if void_remaining is None:
            close_purchase_order(partial)
        else:
            close_purchase_order(partial, void_remaining=void_remaining)


def test_close_sent_without_any_receipt_needs_void_flag():
    # BE-PO-19
    sent = _sent()
    with pytest.raises(CloseWithRemainderError):
        close_purchase_order(sent)
    closed = close_purchase_order(sent, void_remaining=True)
    assert closed.status is PurchaseOrderStatus.CLOSED
    assert all(line.qty_received == Decimal("0") for line in closed.lines)


def test_update_purchase_order_only_from_draft():
    # Nuevo: BE-PO-11
    order = _order()
    # Desde draft, update debería funcionar
    updated = update_purchase_order(
        order,
        [{"ingredient_id": "ing-h", "qty_ordered": Decimal("30"), "unit_price": 1500}],
    )
    assert updated.status is PurchaseOrderStatus.DRAFT
    assert updated.lines[0].qty_ordered == Decimal("30")
    assert updated.lines[0].unit_price == 1500


def test_update_purchase_order_rejects_from_sent():
    # BE-PO-11: solo draft
    sent = _sent()
    with pytest.raises(InvalidPurchaseOrderTransitionError):
        update_purchase_order(
            sent,
            [{"ingredient_id": "ing-h", "qty_ordered": Decimal("1"), "unit_price": 1}],
        )


def test_update_purchase_order_rejects_from_partially_received():
    # BE-PO-11: solo draft
    sent = _sent()
    received = receive_purchase_order(
        sent,
        [{"ingredient_id": "ing-h", "qty_received": Decimal("8"), "unit_price": None}],
    )
    with pytest.raises(InvalidPurchaseOrderTransitionError):
        update_purchase_order(
            received.order,
            [{"ingredient_id": "ing-h", "qty_ordered": Decimal("1"), "unit_price": 1}],
        )


def test_update_purchase_order_rejects_from_closed():
    # BE-PO-11: solo draft
    # Primero crear y send, luego close, luego intentar update
    sent = _sent()
    closed = close_purchase_order(sent, void_remaining=True)
    with pytest.raises(InvalidPurchaseOrderTransitionError):
        update_purchase_order(
            closed,
            [{"ingredient_id": "ing-h", "qty_ordered": Decimal("1"), "unit_price": 1}],
        )


def test_update_purchase_order_rejects_empty_lines():
    with pytest.raises(PurchaseOrderValidationError):
        update_purchase_order(_order(), [])


def test_update_purchase_order_rejects_duplicate_ingredient():
    with pytest.raises(PurchaseOrderValidationError):
        update_purchase_order(
            _order(),
            [
                {
                    "ingredient_id": "ing-h",
                    "qty_ordered": Decimal("1"),
                    "unit_price": 1,
                },
                {
                    "ingredient_id": "ing-h",
                    "qty_ordered": Decimal("2"),
                    "unit_price": 1,
                },
            ],
        )


def test_update_purchase_order_rejects_more_than_100_lines():
    lines = [
        {"ingredient_id": f"ing-{i}", "qty_ordered": Decimal("1"), "unit_price": 1}
        for i in range(101)
    ]
    with pytest.raises(PurchaseOrderValidationError):
        update_purchase_order(_order(), lines)


def test_close_fully_received_order_needs_no_flag():
    complete = _receive(
        _sent(),
        [
            {
                "ingredient_id": "ing-h",
                "qty_received": Decimal("20"),
                "unit_price": None,
            },
            {
                "ingredient_id": "ing-z",
                "qty_received": Decimal("10"),
                "unit_price": None,
            },
        ],
    ).order
    assert complete.status is PurchaseOrderStatus.CLOSED
    # Already closed by the last reception: closing again is a state error.
    with pytest.raises(InvalidPurchaseOrderTransitionError):
        close_purchase_order(complete)


def test_close_from_draft_is_rejected():
    with pytest.raises(InvalidPurchaseOrderTransitionError):
        close_purchase_order(_order(), void_remaining=True)


def test_has_remainder():
    assert has_remainder(_sent()) is True
    partial = _receive(
        _sent(),
        [{"ingredient_id": "ing-h", "qty_received": Decimal("8"), "unit_price": None}],
    ).order
    assert has_remainder(partial) is True


def test_receive_does_not_mutate_original_order():
    sent = _sent()
    _receive(
        sent,
        [{"ingredient_id": "ing-h", "qty_received": Decimal("8"), "unit_price": None}],
    )
    assert sent.status is PurchaseOrderStatus.SENT
    assert sent.lines[0].qty_received == Decimal("0")


def test_bad_decimal_literal_is_a_validation_error():
    # Guard the helper path: a non-numeric string must surface as domain error.
    with pytest.raises(PurchaseOrderValidationError):
        _order(
            lines=[{"ingredient_id": "ing-h", "qty_ordered": "abc", "unit_price": 1}]
        )


@pytest.mark.parametrize("status", ["draft", "sent", "partially_received", "closed"])
def test_is_known_status(status):
    assert is_known_status(status) is True


def test_is_known_status_rejects_unknown():
    assert is_known_status("shipped") is False


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("draft", True),
        ("sent", True),
        ("partially_received", True),
        ("closed", False),
    ],
)
def test_is_open_status(status, expected):
    assert is_open_status(status) is expected


@pytest.mark.parametrize(
    "lines",
    [
        [{"ingredient_id": "ing-h", "qty_ordered": Decimal("1")}],  # sin unit_price
        [{"qty_ordered": Decimal("1"), "unit_price": 1}],  # sin ingredient_id
        [{"ingredient_id": "ing-h", "qty_ordered": 1.5, "unit_price": 1}],  # float
        [{"ingredient_id": "ing-h", "qty_ordered": True, "unit_price": 1}],  # bool
        [{"ingredient_id": "ing-h", "qty_ordered": Decimal("1"), "unit_price": True}],
        [{"ingredient_id": "", "qty_ordered": Decimal("1"), "unit_price": 1}],
    ],
)
def test_create_rejects_malformed_lines(lines):
    with pytest.raises(PurchaseOrderValidationError):
        _order(lines=lines)


def test_receive_rejects_missing_fields():
    with pytest.raises(PurchaseOrderValidationError):
        _receive(_sent(), [{"ingredient_id": "ing-h"}])
