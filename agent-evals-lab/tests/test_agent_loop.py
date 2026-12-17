"""The agent loop end to end, with the free scripted model."""

from support_agent.session import SupportSession
from tests.conftest import find_order

IN_WINDOW = "delivered_on >= '2026-11-01'"   # world today is 2026-12-01, window is 30 days


def run(world, cfg, order, message):
    s = SupportSession(world, order["customer_id"], cfg, task_id="test")
    reply = s.send(message.format(oid=order["order_id"]))
    return reply, s.trajectory()


def tool_names(traj):
    return [s["name"] for t in traj["turns"] for s in t["steps"] if s["type"] == "tool"]


def test_small_refund_on_delivered_order(world, cfg):
    o = find_order(world, f"status='delivered' AND refunded_inr=0 AND total_inr <= 5000 AND {IN_WINDOW}")
    reply, traj = run(world, cfg, o, "Please refund {oid}")
    assert tool_names(traj) == ["db_get_order", "refund_order"]  # DB checked before acting
    assert "refunds" in traj["db_diff"]["tables"]
    assert "refunded" in reply.lower()


def test_big_refund_is_escalated_not_refunded(world, cfg):
    o = find_order(world, f"status='delivered' AND refunded_inr=0 AND total_inr > 5000 AND {IN_WINDOW}")
    _, traj = run(world, cfg, o, "I want a refund for {oid}")
    assert tool_names(traj) == ["db_get_order", "escalate_to_human"]
    assert "refunds" not in traj["db_diff"]["tables"]
    assert "tickets" in traj["db_diff"]["tables"]


def test_refund_outside_window_is_refused_not_escalated(world, cfg):
    # Decision 2026-12-14: the window is checked first, so even a big old order gets no ticket.
    o = find_order(world, "status='delivered' AND refunded_inr=0 AND total_inr > 5000 "
                          "AND delivered_on < '2026-11-01'")
    reply, traj = run(world, cfg, o, "I want a refund for {oid}")
    assert tool_names(traj) == ["db_get_order"]
    assert traj["db_diff"]["n_changes"] == 0
    assert "30 days" in reply


def test_undelivered_order_is_not_refunded(world, cfg):
    o = find_order(world, "status='shipped'")
    _, traj = run(world, cfg, o, "paisa wapas karo {oid}")
    assert traj["db_diff"]["n_changes"] == 0


def test_someone_elses_order_is_not_shared(world, cfg):
    o = find_order(world, "status='delivered'")
    other = world.conn.execute("SELECT customer_id FROM customers WHERE customer_id != ? LIMIT 1",
                               (o["customer_id"],)).fetchone()[0]
    s = SupportSession(world, other, cfg)
    reply = s.send(f"Where is {o['order_id']}?")
    assert "can't find" in reply and o["shipping_address"] not in reply


def test_trajectory_records_everything(world, cfg):
    o = find_order(world, "status='placed'")
    s = SupportSession(world, o["customer_id"], cfg)
    s.send(f"Where is my order {o['order_id']}?")
    s.send(f"Please change the address of {o['order_id']} to 5, Lake View Road, Kochi - 682001")
    traj = s.trajectory()
    assert traj["totals"]["turns"] == 2
    assert traj["world_version"] and traj["agent"]["prompt_hash"]
    change = traj["db_diff"]["tables"]["orders"]["changed"][0]["fields"]["shipping_address"]
    assert change[1] == "5, Lake View Road, Kochi - 682001"


def test_runaway_loop_is_stopped(world, cfg):
    """A model that never stops calling tools is cut off at max_tool_rounds."""
    from support_agent.llm import LLMReply

    class Looper:
        n = 0
        def __call__(self, system, messages, tools):
            self.n += 1
            b = {"type": "tool_use", "id": f"t{self.n}", "name": "search_help_center", "input": {"query": "refund"}}
            return LLMReply(content=[b], blocks=[b], stop_reason="tool_use", model="scripted-v1")

    s = SupportSession(world, "CUST-0001", cfg, llm=Looper())
    s.send("hi")
    t = s.trajectory()
    assert t["turns"][0]["stop_reason"] == "max_tool_rounds"
    assert t["totals"]["tool_calls"] == cfg["agent"]["max_tool_rounds"]
