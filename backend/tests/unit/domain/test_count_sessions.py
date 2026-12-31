"""Domain tests for count sessions and replenishment suggestion.

Ola 1 T5 (BE-CS-01..10, 12, 13; BE-RS-01..04). Pure domain: no DB, no HTTP.
Quantities are Decimal. ``now`` is always injected; the domain never reads
the clock.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from domain.count_sessions import (
    COVERAGE_DAYS,
    DEFAULT_WINDOW_DAYS,
    MAX_STOCK_QTY,
    CountSessionStatus,
    CountSessionValidationError,
    InvalidCountSessionTransitionError,
    MissingCauseError,
    NegativeStockAdjustmentError,
    UncountedLinesError,
    close_count_session,
    is_known_cause,
    is_known_status,
    load_counts,
    open_count_session,
    replenishment_suggestion,
)

NOW = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)


def _open(**kwargs):
    defaults = {
        "ingredient_ids": ["ing-h", "ing-z"],
        "expected_quantities": {"ing-h": Decimal("10"), "ing-z": Decimal("5")},
    }
    defaults.update(kwargs)
    return open_count_session(**defaults)


def _loaded(**overrides):
    lines = [
        {"ingredient_id": "ing-h", "counted_qty": Decimal("8"), "cause": "merma"},
        {"ingredient_id": "ing-z", "counted_qty": Decimal("6"), "cause": "error_carga"},
    ]
    for key, value in overrides.items():
        lines[key] = value
    return load_counts(_open(), lines)


# --- open ------------------------------------------------------------------


def test_open_freezes_expected_and_starts_open():
    session = _open()
    assert session.status is CountSessionStatus.OPEN
    assert session.closed_at is None
    assert session.lines[0].expected_qty == Decimal("10")
    assert session.lines[0].counted_qty is None
    assert session.lines[0].difference is None


@pytest.mark.parametrize("ids", [[], ["ing-h", "ing-h"], ["  "]])
def test_open_rejects_empty_duplicate_or_blank_ids(ids):
    with pytest.raises(CountSessionValidationError):
        _open(ingredient_ids=ids)


def test_open_rejects_more_than_100_ids():
    ids = [f"ing-{i}" for i in range(101)]
    with pytest.raises(CountSessionValidationError):
        _open(ingredient_ids=ids, expected_quantities={i: Decimal("1") for i in ids})


def test_open_rejects_missing_or_negative_expected():
    with pytest.raises(CountSessionValidationError):
        _open(expected_quantities={"ing-h": Decimal("10")})  # ing-z missing
    with pytest.raises(CountSessionValidationError):
        _open(expected_quantities={"ing-h": Decimal("-1"), "ing-z": Decimal("5")})
    with pytest.raises(CountSessionValidationError):
        _open(
            expected_quantities={
                "ing-h": MAX_STOCK_QTY + Decimal("1"),
                "ing-z": Decimal("5"),
            }
        )


def test_is_known_status_and_cause():
    assert is_known_status("open") and is_known_status("closed")
    assert not is_known_status("counting")
    assert all(
        is_known_cause(c)
        for c in ("merma", "rotura", "error_carga", "devolucion", "otro")
    )
    assert not is_known_cause("desconocido")


# --- load_counts -----------------------------------------------------------


def test_load_counts_sets_difference_and_does_not_touch_stock():
    session = _loaded()
    assert session.status is CountSessionStatus.OPEN
    assert session.lines[0].difference == Decimal("-2")
    assert session.lines[1].difference == Decimal("1")


def test_load_counts_partial_keeps_previous_lines():
    # BE-CS-12
    first = load_counts(
        _open(), [{"ingredient_id": "ing-h", "counted_qty": Decimal("8")}]
    )
    assert first.lines[0].counted_qty == Decimal("8")
    assert first.lines[1].counted_qty is None
    second = load_counts(
        first, [{"ingredient_id": "ing-z", "counted_qty": Decimal("4")}]
    )
    assert second.lines[0].counted_qty == Decimal("8")
    assert second.lines[1].counted_qty == Decimal("4")


def test_load_counts_explicit_null_clears_count_and_cause():
    loaded = _loaded()
    cleared = load_counts(loaded, [{"ingredient_id": "ing-h", "counted_qty": None}])
    assert cleared.lines[0].counted_qty is None
    assert cleared.lines[0].cause is None
    assert cleared.lines[0].difference is None


def test_load_counts_difference_without_cause_is_accepted_here():
    # Blocked only at close (BE-CS-05).
    session = load_counts(
        _open(), [{"ingredient_id": "ing-h", "counted_qty": Decimal("8")}]
    )
    assert session.lines[0].difference == Decimal("-2")
    assert session.lines[0].cause is None


def test_load_counts_cause_without_difference_is_rejected():
    # BE-CS-13
    with pytest.raises(CountSessionValidationError):
        load_counts(
            _open(),
            [
                {
                    "ingredient_id": "ing-h",
                    "counted_qty": Decimal("10"),
                    "cause": "merma",
                }
            ],
        )


@pytest.mark.parametrize(
    "lines",
    [
        [],
        [
            {"ingredient_id": "ing-unknown", "counted_qty": Decimal("1")}
        ],  # not in session
        [{"ingredient_id": "ing-h", "counted_qty": Decimal("-1")}],  # negative
        [
            {"ingredient_id": "ing-h", "counted_qty": Decimal("1"), "cause": "robo"}
        ],  # bad cause
        [{"ingredient_id": "ing-h", "cause": "merma"}],  # cause without counted_qty
        [{"ingredient_id": "ing-h", "cause_note": "nota"}],  # note without counted_qty
        [
            {
                "ingredient_id": "ing-h",
                "counted_qty": Decimal("8"),
                "cause": "merma",
                "cause_note": "x" * 201,
            }
        ],
        [{"ingredient_id": "ing-h", "counted_qty": Decimal("NaN")}],
        [{"counted_qty": Decimal("1")}],  # missing ingredient_id
    ],
)
def test_load_counts_rejects_invalid_entries(lines):
    with pytest.raises(CountSessionValidationError):
        load_counts(_open(), lines)


def test_load_counts_on_closed_session_is_rejected():
    closed = close_count_session(
        _loaded(), current_stock={"ing-h": Decimal("8"), "ing-z": Decimal("6")}
    ).session
    with pytest.raises(InvalidCountSessionTransitionError):
        load_counts(closed, [{"ingredient_id": "ing-h", "counted_qty": Decimal("8")}])


def test_load_counts_does_not_mutate_original():
    session = _open()
    load_counts(session, [{"ingredient_id": "ing-h", "counted_qty": Decimal("8")}])
    assert session.lines[0].counted_qty is None


# --- close -----------------------------------------------------------------


def test_close_generates_adjustments_only_for_differences():
    # BE-CS-01
    result = close_count_session(
        _loaded(), current_stock={"ing-h": Decimal("10"), "ing-z": Decimal("5")}
    )
    assert result.session.status is CountSessionStatus.CLOSED
    assert [(a.ingredient_id, a.qty_delta) for a in result.adjustments] == [
        ("ing-h", Decimal("-2")),
        ("ing-z", Decimal("1")),
    ]
    assert all(
        a.reason == "ajuste" and a.ref == result.session.id for a in result.adjustments
    )


def test_close_with_exact_count_produces_no_adjustment_for_that_line():
    # BE-CS-02
    loaded = load_counts(
        _open(),
        [
            {"ingredient_id": "ing-h", "counted_qty": Decimal("10")},
            {"ingredient_id": "ing-z", "counted_qty": Decimal("4"), "cause": "rotura"},
        ],
    )
    result = close_count_session(
        loaded, current_stock={"ing-h": Decimal("10"), "ing-z": Decimal("5")}
    )
    assert [(a.ingredient_id, a.qty_delta) for a in result.adjustments] == [
        ("ing-z", Decimal("-1"))
    ]


def test_close_with_no_differences_generates_no_adjustments():
    # BE-CS-03
    loaded = load_counts(
        _open(),
        [
            {"ingredient_id": "ing-h", "counted_qty": Decimal("10")},
            {"ingredient_id": "ing-z", "counted_qty": Decimal("5")},
        ],
    )
    result = close_count_session(
        loaded, current_stock={"ing-h": Decimal("10"), "ing-z": Decimal("5")}
    )
    assert result.session.status is CountSessionStatus.CLOSED
    assert result.adjustments == ()
    assert result.moved_ingredients == ()


def test_close_with_uncounted_lines_is_rejected():
    # BE-CS-06: uncounted is not the same as counted 0.
    loaded = load_counts(
        _open(),
        [{"ingredient_id": "ing-h", "counted_qty": Decimal("8"), "cause": "merma"}],
    )
    with pytest.raises(UncountedLinesError):
        close_count_session(
            loaded, current_stock={"ing-h": Decimal("10"), "ing-z": Decimal("5")}
        )


def test_close_with_difference_without_cause_is_rejected():
    # BE-CS-05
    loaded = load_counts(
        _open(), [{"ingredient_id": "ing-h", "counted_qty": Decimal("8")}]
    )
    loaded = load_counts(
        loaded, [{"ingredient_id": "ing-z", "counted_qty": Decimal("5")}]
    )
    with pytest.raises(MissingCauseError):
        close_count_session(
            loaded, current_stock={"ing-h": Decimal("10"), "ing-z": Decimal("5")}
        )


def test_close_twice_is_rejected():
    # BE-CS-08
    closed = close_count_session(
        _loaded(), current_stock={"ing-h": Decimal("10"), "ing-z": Decimal("5")}
    ).session
    with pytest.raises(InvalidCountSessionTransitionError):
        close_count_session(
            closed, current_stock={"ing-h": Decimal("8"), "ing-z": Decimal("6")}
        )


def test_close_adjustment_leaving_stock_negative_is_rejected_atomically():
    # BE-CS-10: H counted 0 against expected 10 (delta -10) but current stock is 1;
    # the valid Z line must not be adjusted either.
    loaded = load_counts(
        _open(),
        [
            {"ingredient_id": "ing-h", "counted_qty": Decimal("0"), "cause": "merma"},
            {
                "ingredient_id": "ing-z",
                "counted_qty": Decimal("6"),
                "cause": "error_carga",
            },
        ],
    )
    with pytest.raises(NegativeStockAdjustmentError):
        close_count_session(
            loaded, current_stock={"ing-h": Decimal("1"), "ing-z": Decimal("5")}
        )


def test_close_reports_moved_ingredients_d7():
    # BE-CS-09: adjustment is still counted - expected; movers are warned.
    result = close_count_session(
        _loaded(),
        current_stock={"ing-h": Decimal("9"), "ing-z": Decimal("5")},
        moved_ingredient_ids=["ing-z", "ing-h", "ing-h", "ing-other"],
    )
    assert result.moved_ingredients == ("ing-h", "ing-z")
    assert [(a.ingredient_id, a.qty_delta) for a in result.adjustments] == [
        ("ing-h", Decimal("-2")),
        ("ing-z", Decimal("1")),
    ]


def test_close_records_closed_at_from_injected_now():
    result = close_count_session(
        _loaded(),
        current_stock={"ing-h": Decimal("10"), "ing-z": Decimal("5")},
        now=NOW,
    )
    assert result.session.closed_at == NOW


# --- replenishment suggestion ----------------------------------------------


def _movement(reason, qty, days_ago=0, ingredient_id="ing-h", **kwargs):
    return {
        "ingredient_id": ingredient_id,
        "reason": reason,
        "qty_delta": Decimal(str(qty)),
        "created_at": NOW - timedelta(days=days_ago, **kwargs),
    }


def test_suggestion_from_real_consumption():
    # BE-RS-01: 6 consumed in 30 days -> avg 0.2, suggested 0.2 * 7 = 1.40.
    result = replenishment_suggestion(
        ingredient_id="ing-h",
        movements=[_movement("pedido", -6, days_ago=5)],
        window_days=30,
        now=NOW,
    )
    assert result.consumed_qty == Decimal("6")
    assert result.avg_daily_consumption == Decimal("0.2000")
    assert result.suggested_qty == Decimal("1.40")
    assert (
        result.suggested_until
        == (NOW.date() + timedelta(days=COVERAGE_DAYS)).isoformat()
    )


def test_suggestion_uses_default_window():
    assert DEFAULT_WINDOW_DAYS == 30
    result = replenishment_suggestion(
        ingredient_id="ing-h", movements=[_movement("pedido", -3, days_ago=10)], now=NOW
    )
    assert result.window_days == 30
    assert result.consumed_qty == Decimal("3")


def test_suggestion_respects_window():
    # BE-RS-02
    movements = [
        _movement("pedido", -6, days_ago=5),
        _movement("pedido", -9, days_ago=45),
    ]
    assert replenishment_suggestion(
        ingredient_id="ing-h", movements=movements, window_days=30, now=NOW
    ).consumed_qty == Decimal("6")
    assert replenishment_suggestion(
        ingredient_id="ing-h", movements=movements, window_days=60, now=NOW
    ).consumed_qty == Decimal("15")


def test_suggestion_boundary_day_is_included():
    result = replenishment_suggestion(
        ingredient_id="ing-h",
        movements=[_movement("pedido", -4, days_ago=30)],
        window_days=30,
        now=NOW,
    )
    assert result.consumed_qty == Decimal("4")


def test_suggestion_ignores_other_reasons_and_ingredients():
    # BE-RS-03
    result = replenishment_suggestion(
        ingredient_id="ing-h",
        movements=[
            _movement("compra", 10),
            _movement("merma", -2),
            _movement("ajuste", 1),
            _movement("pedido", -7, ingredient_id="ing-z"),
        ],
        window_days=30,
        now=NOW,
    )
    assert result.consumed_qty == Decimal("0")
    assert result.avg_daily_consumption == Decimal("0")
    assert result.suggested_qty == Decimal("0")
    assert result.suggested_until is not None


def test_suggestion_net_of_cancellations():
    # BE-RS-04 (D6): pedido -6 and anulacion +6 with the same ref cancel out.
    result = replenishment_suggestion(
        ingredient_id="ing-h",
        movements=[_movement("pedido", -6), _movement("anulacion", 6)],
        window_days=30,
        now=NOW,
    )
    assert result.consumed_qty == Decimal("0")
    assert result.suggested_qty == Decimal("0")


def test_suggestion_partial_cancellation():
    result = replenishment_suggestion(
        ingredient_id="ing-h",
        movements=[_movement("pedido", -6), _movement("anulacion", 2)],
        window_days=30,
        now=NOW,
    )
    assert result.consumed_qty == Decimal("4")
    assert result.avg_daily_consumption == Decimal("0.1333")


def test_suggestion_never_uses_stock_or_low_threshold():
    # No consumption in window -> 0 even though callers may know stock is low.
    result = replenishment_suggestion(ingredient_id="ing-h", movements=[], now=NOW)
    assert result.suggested_qty == Decimal("0")


@pytest.mark.parametrize("window_days", [0, -1, 366, "30", 30.5, True])
def test_suggestion_rejects_invalid_window(window_days):
    with pytest.raises(CountSessionValidationError):
        replenishment_suggestion(
            ingredient_id="ing-h", movements=[], window_days=window_days, now=NOW
        )
