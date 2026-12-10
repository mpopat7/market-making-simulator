"""The checker must reject corrupt quantity and book/registry state."""

import pytest

from mmsim import Limit, Market, MatchingEngine, Side, check_invariants
from mmsim.orders import Order


@pytest.mark.parametrize("field", ["filled", "canceled"])
def test_negative_remaining_quantity_is_rejected(field):
    engine = MatchingEngine()
    engine.submit(Market("buy", "buyer", Side.BUY, 1))
    order = engine.orders["buy"]
    order.filled = order.canceled = 0
    setattr(order, field, 2)
    with pytest.raises(AssertionError, match="negative remaining"):
        check_invariants(engine)


def test_unregistered_resting_order_is_rejected():
    engine = MatchingEngine()
    engine.book.add(Order("ghost", "owner", Side.BUY, 99, 1))
    with pytest.raises(AssertionError, match="registry mismatch"):
        check_invariants(engine)


def test_resting_order_cannot_have_a_different_registry_object():
    engine = MatchingEngine()
    engine.submit(Limit("buy", "buyer", Side.BUY, 99, 1))
    engine.orders["buy"] = Order("buy", "buyer", Side.BUY, 99, 1)
    with pytest.raises(AssertionError, match="registry mismatch"):
        check_invariants(engine)
