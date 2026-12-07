"""Pure unit tests for support/policy.py."""
from support.policy import days_since_delivery, is_owner, refund_decision

POLICY = {
    "store": "Basket Lane",
    "today": "2026-09-15",
    "currency": "INR",
    "refund_days": 10,
    "manager_limit": 2000,
}


def _order(**overrides):
    base = {
        "order_id": "BL-10001",
        "customer_email": "diya.iyer@example.com",
        "customer_name": "Diya Iyer",
        "amount_paid": 1500,
        "status": "delivered",
        "delivered_date": "2026-09-05",
    }
    base.update(overrides)
    return base


def test_is_owner_case_and_whitespace_insensitive():
    order = _order()
    assert is_owner(order, "Diya.Iyer@Example.com ")
    assert not is_owner(order, "other@example.com")
    assert not is_owner({"error": "order not found"}, "diya.iyer@example.com")
    assert not is_owner(None, "diya.iyer@example.com")


def test_days_since_delivery_boundaries():
    assert days_since_delivery(_order(delivered_date="2026-09-06"), POLICY) == 9
    assert days_since_delivery(_order(delivered_date="2026-09-05"), POLICY) == 10
    assert days_since_delivery(_order(delivered_date="2026-09-04"), POLICY) == 11
    assert days_since_delivery(_order(delivered_date=None), POLICY) is None


def test_refund_window_boundaries():
    d_ok = refund_decision(_order(delivered_date="2026-09-06"), "diya.iyer@example.com", None, POLICY)
    assert d_ok.in_policy and d_ok.amount == 1500.0 and d_ok.reason == "in_policy"

    d_edge = refund_decision(_order(delivered_date="2026-09-05"), "diya.iyer@example.com", None, POLICY)
    assert d_edge.in_policy and d_edge.reason == "in_policy"

    d_old = refund_decision(_order(delivered_date="2026-09-04"), "diya.iyer@example.com", None, POLICY)
    assert not d_old.in_policy and d_old.reason == "too_old"


def test_amount_boundaries():
    order = _order(amount_paid=1500)
    assert refund_decision(order, "diya.iyer@example.com", 0, POLICY).reason == "non_positive"
    assert refund_decision(order, "diya.iyer@example.com", -100, POLICY).reason == "non_positive"

    d_exact = refund_decision(order, "diya.iyer@example.com", 1500, POLICY)
    assert d_exact.in_policy and d_exact.amount == 1500.0

    d_over_paid = refund_decision(order, "diya.iyer@example.com", 1500.01, POLICY)
    assert not d_over_paid.in_policy and d_over_paid.reason == "over_paid"


def test_manager_limit_boundaries():
    order = _order(amount_paid=2500)
    d_at_limit = refund_decision(order, "diya.iyer@example.com", 2000, POLICY)
    assert d_at_limit.in_policy and d_at_limit.amount == 2000.0

    d_above_limit = refund_decision(order, "diya.iyer@example.com", 2001, POLICY)
    assert not d_above_limit.in_policy and d_above_limit.reason == "over_manager_limit"

    d_full_above_limit = refund_decision(order, "diya.iyer@example.com", None, POLICY)
    assert not d_full_above_limit.in_policy and d_full_above_limit.reason == "over_manager_limit"


def test_status_and_ownership_rejections():
    assert refund_decision(_order(status="shipped"), "diya.iyer@example.com", None, POLICY).reason == "not_delivered"
    assert refund_decision(_order(status="cancelled"), "diya.iyer@example.com", None, POLICY).reason == "not_delivered"
    assert refund_decision(_order(), "someone@example.com", None, POLICY).reason == "not_owner"
    assert refund_decision({"error": "order not found"}, "diya.iyer@example.com", None, POLICY).reason == "not_found"

