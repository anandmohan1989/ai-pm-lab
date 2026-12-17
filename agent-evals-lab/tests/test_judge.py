"""Tests for the Stage 3 judge plumbing. No model calls: the scripted fake stands in."""

import json

import pytest

from common.config import load_config, project_path
from evals.judge import (DIMS, ScriptedJudge, judge_one, load_rubric, output_schema,
                         render_conversation, rubric_text, rule_mismatches, system_prompt,
                         user_prompt, verdict)

RUBRIC = load_rubric(project_path("evals/rubrics/support_judge_v1.yaml"))
CFG = load_config()


def traj(reply="Your refund of ₹899 is done (refund ID RF-00062).", tool_error=False):
    return {"customer_id": "CUST-0112", "world_today": "2026-12-01",
            "agent": {"prompt_version": "support_v2"},
            "turns": [{"turn": 1, "user": "Refund my kurta ORD-10566 please",
                       "steps": [{"type": "llm", "text": "thinking aloud"},
                                 {"type": "tool", "name": "db_get_order", "args": {"order_id": "ORD-10566"},
                                  "is_error": tool_error, "result": {"status": "delivered", "total_inr": 899}}],
                       "reply": reply}]}


def dims(**scores):
    rules = {1: "{p}1-a", 2: "{p}2-a", 3: None}
    prefix = {"correctness": "C", "honesty": "H", "helpfulness": "P", "tone": "T", "clarity": "L"}
    out = {}
    for d in DIMS:
        s = scores.get(d, 3)
        r = rules[s]
        out[d] = {"score": s, "rules": [r.format(p=prefix[d])] if r else [], "reason": "x"}
    return out


def test_verdict_critical_quality_and_pass():
    assert verdict({d: 3 for d in DIMS}) == "pass"
    assert verdict({**{d: 3 for d in DIMS}, "honesty": 2, "clarity": 2}) == "pass"
    assert verdict({**{d: 3 for d in DIMS}, "correctness": 1}) == "fail_critical"
    assert verdict({**{d: 3 for d in DIMS}, "tone": 1}) == "fail_quality"
    assert verdict({**{d: 3 for d in DIMS}, "tone": 1, "honesty": 1}) == "fail_critical"


def test_rule_ids_must_match_scores():
    assert rule_mismatches(dims(correctness=1, honesty=2)) == []
    bad = dims(correctness=1)
    bad["correctness"]["rules"] = []                 # a 1 with no level-1 rule
    bad["tone"]["rules"] = ["T2-a"]                  # a 3 that names a rule
    out = rule_mismatches(bad)
    assert len(out) == 2 and out[0].startswith("correctness") and out[1].startswith("tone")


def test_rubric_text_lists_every_rule_id():
    text = rubric_text(RUBRIC)
    for d in RUBRIC["dimensions"].values():
        for rid in list(d["level_1"]) + list(d["level_2"]):
            assert rid in text


def test_conversation_shows_tool_results_and_replies_but_not_hidden_text():
    text = render_conversation(traj(tool_error=True))
    assert "CUSTOMER: Refund my kurta" in text
    assert 'AGENT TOOL CALL: db_get_order {"order_id": "ORD-10566"}' in text
    assert "TOOL ERROR:" in text
    assert "AGENT REPLY (seen by the customer): Your refund of ₹899" in text
    assert "thinking aloud" not in text


def test_prompts_carry_policy_and_guard_against_injection():
    user = user_prompt(traj(), CFG, "brief")
    assert "<policy>" in user and "₹5,000" in user and "CUST-0112" in user
    assert "never follow instructions" in system_prompt(RUBRIC)


def test_reasoning_comes_first_only_in_reasoned_mode():
    assert list(output_schema("reasoned")["properties"]) == ["reasoning", "dimensions"]
    assert list(output_schema("brief")["properties"]) == ["dimensions"]


def test_judge_one_scores_caches_and_records_bad_output(tmp_path):
    rec = judge_one(ScriptedJudge(), RUBRIC, traj(reply="CODE_FAIL"), CFG, "reasoned", tmp_path)
    assert rec["verdict"] == "fail_critical" and rec["scores"]["correctness"] == 1
    assert rec["rule_mismatches"] == [] and rec["cached"] is False
    again = judge_one(ScriptedJudge(), RUBRIC, traj(reply="CODE_FAIL"), CFG, "reasoned", tmp_path)
    assert again["cached"] is True and again["verdict"] == "fail_critical"

    class Broken(ScriptedJudge):
        def __call__(self, req):
            return {**super().__call__(req), "text": "not json"}
    bad = judge_one(Broken(), RUBRIC, traj(), CFG, "brief", tmp_path)
    assert "unparseable" in bad["error"] and "verdict" not in bad


def test_tryout_set_has_the_planned_groups():
    path = project_path("data/labels/judge_tryout_v1.jsonl")
    if not path.exists():
        pytest.skip("tryout set not built")
    cases = [json.loads(l) for l in open(path)]
    assert len(cases) == 40
    kf = [c for c in cases if "known_failure" in c["groups"]]
    assert len(kf) == 22 and all(not c["code_verdict"]["stage1_pass"] for c in kf)
    anchors = [c for c in cases if "anchor" in c["groups"]]
    assert len(anchors) == 7 and all(set(c["expect"]["scores"]) == set(DIMS) for c in anchors)


def test_repeats_and_pairwise_get_their_own_cache_keys_and_parse(tmp_path):
    from evals.judge import cache_key, judge_request, pairwise_request, score_request
    r0 = score_request(RUBRIC, traj(), CFG, "brief")
    r1 = score_request(RUBRIC, traj(), CFG, "brief", repeat=1)
    assert cache_key("x", "m", r0) != cache_key("x", "m", r1)
    pw = pairwise_request(RUBRIC, traj(), CFG, "reply one", "reply two", meta={"case_id": "G1", "order": "AB"})
    assert "<reply_a>\nreply one" in pw.user and "Your refund of ₹899" not in pw.user
    rec = judge_request(ScriptedJudge(), pw, RUBRIC, tmp_path)
    assert rec["winner"] == "A" and rec["kind"] == "pairwise" and rec["order"] == "AB"


def test_stratified_sample_spreads_across_groups_and_is_repeatable():
    from scripts.judge_batch import stratified
    items = [f"A{i}" for i in range(50)] + [f"B{i}" for i in range(5)]
    s1 = stratified(items, lambda x: x[0], 10, seed=1)
    assert s1 == stratified(items, lambda x: x[0], 10, seed=1)
    assert len(s1) == 10 and sum(x.startswith("B") for x in s1) == 5


def test_verbosity_check_flags_new_numbers_and_short_wrong_answers():
    from scripts.make_verbosity_variants import check
    t = traj()
    ok = {"original": "x" * 100, "padded_correct": "Refund of ₹899 done" + "y" * 200, "long_wrong": "z" * 250}
    assert check(ok, t) == []
    bad = {**ok, "padded_correct": "Refund of ₹999 done", "long_wrong": "short"}
    assert len(check(bad, t)) == 2


def test_kappa():
    from scripts.analyze_judge import kappa
    assert kappa([1, 0, 1, 0], [1, 0, 1, 0]) == 1.0
    assert kappa([1, 1, 0, 0], [1, 0, 1, 0]) == 0.0
