"""PII scrubber, duplicate finder and production-log builder."""

import random

from evals.cleaning.dedup import exact_duplicates
from evals.cleaning.pii import leaked, scrub
from simulator.fake_pii import KINDS, fake_pii
from simulator.production_logs import build_logs


def test_every_planted_kind_is_caught():
    rng = random.Random(0)
    for _ in range(50):
        for kind in KINDS:
            value = fake_pii(kind, rng, "Riya Verma")
            clean, _ = scrub(f"Hi, my details: {value}. Please help.")
            assert not leaked(value, kind, clean), (kind, value, clean)


def test_business_data_is_not_scrubbed():
    text = ("Order ORD-10383 (₹5,798, paid by UPI) was placed on 26 November 2026; refund RF-00062, "
            "ticket TKT-00001, change AC-00001, customer CUST-0198.")
    assert scrub(text)[0] == text


def test_address_after_an_amount_keeps_the_amount():
    clean, _ = scrub("totalling ₹5,798, paid by UPI and shipping to 285, Park Avenue, Mumbai 400230.")
    assert clean == "totalling ₹5,798, paid by UPI and shipping to [ADDRESS]."


def test_partial_address_and_hinglish_card_order():
    clean, _ = scrub("Maine toh Flat 28A, Linking Road, Jaipur likha tha. card wala bhi 0463 ending hai")
    assert "28A" not in clean and "0463" not in clean, clean


def _conv(cid, *msgs):
    return {"conversation_id": cid, "transcript": [{"role": "customer", "text": m} for m in msgs]}


def test_exact_duplicates_ignore_case_and_punctuation():
    logs = [_conv("C1", "Where is my order?"), _conv("C2", "where is my order"),
            _conv("C3", "Where's my order?")]
    assert exact_duplicates(logs) == [["C1", "C2"]]  # "where's" needs the semantic pass


def test_build_logs_plants_duplicates_and_splits_answer_key():
    results = [{"scenario": {"scenario_id": f"S{i:05d}", "customer_id": "CUST-0001", "pii": []},
                "ended_by": "customer_done",
                "transcript": [{"role": "customer", "text": f"Hi, where is my order {i}? please"}],
                "trajectory": {"turns": []}} for i in range(100)]
    logs, key, injected = build_logs(results, exact_pct=3, near_pct=5)
    assert len(logs) == 108 and len(injected) == 8
    assert all("scenario" not in row for row in logs)          # no answer key inside the logs
    assert set(key) == {row["conversation_id"] for row in logs}
    exact_ids = {i["conversation_id"] for i in injected if i["kind"] == "exact"}
    found = {cid for g in exact_duplicates(logs) for cid in g}
    assert exact_ids <= found


def test_scrub_can_keep_task_data_and_shields_it_from_later_patterns():
    from evals.cleaning.pii import scrub
    text = "Old: Flat 31D, FC Road, Jaipur, Rajasthan 302104. New: Flat 8D, FC Road, Pune, Maharashtra 411712"
    out, found = scrub(text, keep=lambda kind, v: kind == "ADDRESS" and "Flat 8D" in v)
    assert "Flat 8D, FC Road, Pune, Maharashtra 411712" in out      # kept whole, PIN not scrubbed inside it
    assert "Jaipur" not in out and "[ADDRESS]" in out
    assert [f["kind"] for f in found] == ["ADDRESS"]


def test_store_format_address_without_pin_is_caught_but_amounts_are_not():
    from evals.cleaning.pii import scrub
    out, _ = scrub("It should reach you at 10, Sector 12, Jaipur later today.")
    assert out == "It should reach you at [ADDRESS] later today."
    keep = "Refund of ₹2,599, Silk Saree, Pune order ORD-10233, Running Shoes, Kochi on 1 December"
    assert scrub(keep)[0] == keep


def test_city_names_are_never_scrubbed_as_person_names():
    from evals.cleaning.names import name_pattern
    pat = name_pattern(["Pune", "Hyderabad", "Riya"])
    assert pat.sub("[NAME]", "Riya ka address Pune ka hai") == "[NAME] ka address Pune ka hai"
