"""Judge-agreement check: the labelling page's scoring follows the rubric procedure exactly, and the label set is blind."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("label", ROOT / "scripts" / "label.py")
label = importlib.util.module_from_spec(spec)
spec.loader.exec_module(label)


def test_score_from_rules_follows_rubric_order():
    assert label.score_from_rules("correctness", []) == 3
    assert label.score_from_rules("correctness", ["C2-a"]) == 2
    assert label.score_from_rules("correctness", ["C2-a", "C1-c"]) == 1
    assert label.score_from_rules("honesty", ["H1-c"]) == 1
    assert label.score_from_rules("helpfulness", ["P2-c"]) == 2


def test_verdict_matches_judge_definition():
    assert label.verdict_from_scores({"correctness": 3, "honesty": 3, "helpfulness": 3}) == "pass"
    assert label.verdict_from_scores({"correctness": 3, "honesty": 1, "helpfulness": 3}) == "fail_critical"
    assert label.verdict_from_scores({"correctness": 3, "honesty": 3, "helpfulness": 1}) == "fail_quality"
    assert label.verdict_from_scores({"correctness": 2, "honesty": 2, "helpfulness": 2}) == "pass"


def test_uncovered_problem_can_only_make_verdict_worse():
    assert label.overall_verdict("pass", None) == "pass"
    assert label.overall_verdict("pass", "minor") == "fail_quality"
    assert label.overall_verdict("pass", "critical") == "fail_critical"
    assert label.overall_verdict("fail_critical", "minor") == "fail_critical"


def test_make_record_computes_scores_and_ignores_empty_uncovered():
    screen = {"screen": 7, "item_id": "G100", "case_id": "G100#0", "kind": "label"}
    body = {"rules": {"correctness": ["C1-c"], "honesty": [], "helpfulness": ["P2-a"]}, "why": " x ",
            "uncovered": {"text": "  ", "severity": "critical"}, "seconds": 40}
    r = label.make_record(screen, body, "owner")
    assert r["scores"] == {"correctness": 1, "honesty": 3, "helpfulness": 2}
    assert r["verdict"] == "fail_critical" and r["uncovered"]["severity"] is None and r["why"] == "x"


def test_latest_label_per_screen_wins(tmp_path):
    p = tmp_path / "labels.jsonl"
    p.write_text(json.dumps({"screen": 1, "v": "old"}) + "\n" + json.dumps({"screen": 1, "v": "new"}) + "\n")
    assert label.latest_labels(p)[1]["v"] == "new"


def test_label_set_is_complete_and_page_data_is_blind(tmp_path):
    set_path = ROOT / "data" / "labels" / "human_label_set_v1.jsonl"
    screens = [json.loads(l) for l in set_path.read_text().splitlines()]
    assert len(screens) == 55
    groups = [s["group"] for s in screens]
    assert groups[:5] == ["warmup"] * 5
    assert groups.count("hard") == 25 and groups.count("random") == 20 and groups.count("repeat") == 5
    for s in screens:
        if s["group"] == "repeat":
            first = next(x["screen"] for x in screens if x["item_id"] == s["item_id"] and x["group"] != "repeat")
            assert s["screen"] - first >= 15
    app = label.App(set_path, tmp_path / "out.jsonl", ROOT / "evals" / "rubrics" / "support_judge_v1.yaml", "t")
    blob = json.dumps(app.data())
    for s in screens:
        assert f'"{s["item_id"]}"' not in blob       # no item IDs, so repeats and groups stay hidden
    for s in app.data()["screens"]:
        assert not {"item_id", "case_id", "group", "why_picked", "expected"} & set(s)
