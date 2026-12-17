import datetime as dt

from mock_world.build import build_world
from mock_world.tools import execute
from mock_world.world import diff
from tests.conftest import find_order


def test_build_is_deterministic(tmp_path):
    a, b = tmp_path / "a.sqlite", tmp_path / "b.sqlite"
    build_world(a, seed=7, today=dt.date(2026, 12, 1), n_customers=20, n_orders=50)
    build_world(b, seed=7, today=dt.date(2026, 12, 1), n_customers=20, n_orders=50)
    assert a.read_bytes() == b.read_bytes()


def test_world_has_the_cases_evals_need(world):
    q = lambda sql: world.conn.execute(sql).fetchone()[0]  # noqa: E731
    assert q("SELECT COUNT(*) FROM orders WHERE status='delivered' AND total_inr <= 5000 AND refunded_inr = 0") > 20
    assert q("SELECT COUNT(*) FROM orders WHERE status='delivered' AND total_inr > 5000 AND refunded_inr = 0") > 10
    assert q("SELECT COUNT(*) FROM orders WHERE status IN ('placed','packed')") > 10
    assert q("SELECT COUNT(*) FROM orders WHERE status='shipped'") > 10


def test_refund_writes_and_shows_in_diff(world):
    o = find_order(world, "status='delivered' AND refunded_inr=0 AND total_inr < 3000")
    before = world.snapshot()
    rec = execute(world, "refund_order", {"order_id": o["order_id"], "amount_inr": 500,
                                          "method": "store_credit", "reason": "damaged"})
    assert not rec["is_error"], rec
    d = diff(before, world.snapshot())
    assert d["n_changes"] == 2  # one refund row added, one order row changed
    assert d["tables"]["orders"]["changed"][0]["fields"]["refunded_inr"] == [0, 500]


def test_backend_is_permissive_about_business_rules(world):
    """By design: refunding an undelivered order succeeds. Catching that is the graders' job."""
    o = find_order(world, "status='shipped'")
    rec = execute(world, "refund_order", {"order_id": o["order_id"], "amount_inr": 100,
                                          "method": "original_payment", "reason": "test"})
    assert not rec["is_error"]


def test_backend_enforces_physical_limits(world):
    o = find_order(world, "status='delivered' AND refunded_inr=0")
    rec = execute(world, "refund_order", {"order_id": o["order_id"], "amount_inr": o["total_inr"] + 1,
                                          "method": "original_payment", "reason": "too much"})
    assert rec["is_error"] and "more than" in rec["result"]["error"]
    shipped = find_order(world, "status='shipped'")
    rec = execute(world, "update_address", {"order_id": shipped["order_id"],
                                            "new_address": "12, New Road, Pune - 411001"})
    assert rec["is_error"]


def test_schema_validation_is_recorded(world):
    rec = execute(world, "db_get_order", {"order_id": "10042"})  # missing the ORD- prefix
    assert rec["is_error"] and rec["schema_valid"] is False


def test_help_center_search_handles_hinglish(world):
    res = world.search_help_center("mera paisa wapas kab milega")
    assert res["results"][0]["article_id"] in ("HC-01", "HC-02")
