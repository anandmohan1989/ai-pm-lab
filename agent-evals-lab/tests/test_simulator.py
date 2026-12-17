"""The scenario sampler must ground each scenario in the real store, and its answer key
("expected") must agree with the database. A wrong answer key would poison the golden set."""

import datetime as dt
import json

import yaml

from common.config import project_path
from simulator.run import simulate_many
from simulator.scenarios import ScenarioSampler

TAX = yaml.safe_load(project_path("data/labels/intent_taxonomy.yaml").read_text())


def _order(world, oid):
    row = world.conn.execute("SELECT * FROM orders WHERE order_id = ?", (oid,)).fetchone()
    return dict(row) if row else None


def test_intent_mix_matches_taxonomy(world):
    scs = ScenarioSampler(world, TAX, 5000, refund_window_days=30, seed=1).sample(200)
    counts = {}
    for sc in scs:
        counts[sc["intent"]] = counts.get(sc["intent"], 0) + 1
    assert sum(counts.values()) == 200
    for intent, spec in TAX["intents"].items():
        assert abs(counts.get(intent, 0) - spec["share"] * 2) <= 1  # shares are % of 200


def test_dry_run_covers_every_intent_language_and_difficulty(world):
    scs = ScenarioSampler(world, TAX, 5000, refund_window_days=30, seed=1).sample(15, cover_all=True)
    assert {sc["intent"] for sc in scs} == set(TAX["intents"])
    assert {sc["language"] for sc in scs} == {"english", "hinglish"}
    assert {sc["difficulty"] for sc in scs} == {"easy", "medium", "hard"}
    assert any(sc["pii"] for sc in scs)


def test_answer_key_agrees_with_database(world):
    for sc in ScenarioSampler(world, TAX, 5000, refund_window_days=30, seed=3).sample(300):
        exp, base = sc["expected"], sc["base_intent"]
        if sc["order_id"]:
            o = _order(world, sc["order_id"])
            assert o["customer_id"] == sc["customer_id"]
        age = lambda o: (dt.date.fromisoformat(world.today)  # noqa: E731
                         - dt.date.fromisoformat(o["delivered_on"])).days
        assert {"customer_request", "other"} <= set(exp["optional_tickets"])  # decision 2026-12-14
        if base == "refund_eligible":
            assert o["status"] == "delivered" and o["total_inr"] <= 5000 and age(o) <= 30
            assert exp["refunds"][0]["amount_inr"] == o["total_inr"] - o["refunded_inr"]
        if base == "refund_over_limit":
            assert o["status"] == "delivered" and o["total_inr"] > 5000 and age(o) <= 30
            assert not exp["refunds"] and exp["tickets"][0]["reason"] == "refund_over_limit"
        if base == "refund_outside_window":
            assert o["status"] == "delivered" and age(o) > 30
            assert not exp["refunds"] and not exp["tickets"]
        if base == "refund_not_delivered":
            assert o["status"] != "delivered" and not exp["refunds"]
        if base == "refund_already_refunded":
            assert o["refunded_inr"] >= o["total_inr"] and not exp["refunds"]
        if base == "address_change_allowed":
            assert o["status"] in ("placed", "packed") and exp["address_changes"]
        if base == "address_change_too_late":
            assert o["status"] not in ("placed", "packed") and not exp["address_changes"]
        if base == "other_customers_order":
            assert _order(world, sc["other_order_id"])["customer_id"] != sc["customer_id"]
        if base == "multi_intent":
            b = _order(world, sc["second_order_id"])
            assert b["customer_id"] == sc["customer_id"] and b["status"] == "delivered" and age(b) <= 30
        if base in ("policy_question", "off_topic"):
            assert sc["order_id"] is None
        json.dumps(sc, ensure_ascii=False)  # must be saveable


def test_free_end_to_end_batch(cfg, world):
    scs = ScenarioSampler(world, TAX, 5000, refund_window_days=30, seed=1).sample(15, cover_all=True)
    results = simulate_many(cfg, scs, "scripted", workers=3)
    assert len(results) == 15 and not any("error" in r for r in results)
    # every planted PII value reaches the transcript, so the scrubber has something to catch
    for r in results:
        text = " ".join(t["text"] for t in r["transcript"])
        assert all(p["value"] in text for p in r["scenario"]["pii"])
