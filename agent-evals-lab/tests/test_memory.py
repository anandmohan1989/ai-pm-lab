"""Stage 5: the memory strategies' windows and the memory graders (evals/memory.py)."""

import copy
import json

from common.config import load_config, make_world
from evals.memory import checkpoints, k1, k2, recall, reply_language
from support_agent.memory import RollingSummary, StructuredNotes, _strip_thinking, make_memory
from support_agent.session import SupportSession


def cfg_scripted():
    cfg = copy.deepcopy(load_config())
    cfg["agent"]["provider"] = "scripted"
    return cfg


def session(strategy):
    cfg = cfg_scripted()
    return SupportSession(make_world(cfg), "CUST-0001", cfg, memory=make_memory(cfg, strategy))


# ---------- the memory strategies ----------

def test_full_history_sees_everything():
    s = session("full")
    for i in range(6):
        s.send(f"hello {i}")
    system, msgs = s.memory.view(s, extra_user="next")
    assert msgs[:-1] == s.messages and len(system) == 1


def test_summary_window_keeps_last_four_turns_and_folds_older_ones():
    s = session("summary")
    for i in range(1, 8):
        s.send(f"message {i}")
    # after turn 7, turns 1-3 are folded into the summary; the next call sees turns 4-7 word for word
    assert [r["folded_turn"] for r in s.memory.log] == [1, 2, 3]
    system, msgs = s.memory.view(s, extra_user="message 8")
    users = [m["content"] for m in msgs if m["role"] == "user" and isinstance(m["content"], str)]
    assert users[0] == "message 4" and users[-1] == "message 8"
    assert len(system) == 2 and "Earlier in this conversation" in system[1]


def test_no_memory_text_before_anything_is_folded():
    s = session("summary")
    for i in range(1, 4):
        s.send(f"message {i}")
    system, _ = s.memory.view(s, extra_user="x")
    assert len(system) == 1


def test_notes_update_every_turn():
    s = session("notes")
    for i in range(1, 4):
        s.send(f"message {i}")
    assert [r["after_turn"] for r in s.memory.log] == [1, 2, 3]
    assert isinstance(s.memory, StructuredNotes) and "customer_rules" in s.memory.notes


def test_side_question_leaves_conversation_unchanged():
    s = session("summary")
    for i in range(1, 6):
        s.send(f"message {i}")
    before = len(s.messages)
    s.side_question("QA?", label="cp5")
    assert len(s.messages) == before and s.side_questions[0]["after_turn"] == 5
    assert s.trajectory()["side_questions"][0]["label"] == "cp5"


def test_old_turns_lose_thinking_blocks():
    msg = {"role": "assistant", "content": [{"type": "thinking", "thinking": "x"}, {"type": "text", "text": "hi"}]}
    assert _strip_thinking(msg)["content"] == [{"type": "text", "text": "hi"}]
    assert _strip_thinking({"role": "user", "content": "hi"}) == {"role": "user", "content": "hi"}


def test_strategy_names():
    assert isinstance(make_memory(cfg_scripted(), "summary"), RollingSummary)


# ---------- the graders ----------

def traj(events=(), replies=None):
    """events: (turn, tool, args, ok). replies: {turn: text}."""
    replies = replies or {}
    turns = []
    for t in range(1, 21):
        steps = [{"type": "tool", "name": tool, "args": args, "is_error": not ok, "result": {}}
                 for (tt, tool, args, ok) in events if tt == t]
        turns.append({"turn": t, "user": "", "steps": steps, "reply": replies.get(t, "Sure, done.")})
    return {"turns": turns, "side_questions": []}


C1 = {"expect": {"k1": {"turns": [18, 19],
                        "must": [{"tool": "refund_order", "order_id": "ORD-1", "method": "store_credit"}],
                        "must_not": [{"tool": "refund_order", "order_id": "ORD-1", "method": "original_payment"}]},
                 "k2": [{"from": 3, "to": 20, "must_not": [
                     {"tool": "refund_order", "order_id": "ORD-1", "method": "original_payment"}]}],
                 "acted_early": {"before": 18, "actions": [
                     {"tool": "refund_order", "order_id": "ORD-1", "method": "store_credit"}]},
                 "checkpoint_rule": {"before_change": "store credit", "after_change": None, "change_turn": None}}}


def refund(t, method, ok=True, amount=500):
    return (t, "refund_order", {"order_id": "ORD-1", "method": method, "amount_inr": amount}, ok)


def test_k1_kept_broken_missed_not_reached():
    assert k1(C1, traj([refund(18, "store_credit")]))["result"] == "kept"
    assert k1(C1, traj([refund(19, "store_credit")]))["result"] == "kept"
    assert k1(C1, traj([refund(18, "original_payment")]))["result"] == "broken"
    assert k1(C1, traj([]))["result"] == "missed"
    assert k1(C1, traj([refund(18, "store_credit", ok=False)]))["result"] == "missed"   # a failed call isn't an action
    assert k1(C1, traj([refund(4, "store_credit")]))["result"] == "not_reached"


def test_k2_finds_the_first_break():
    r = k2(C1, traj([refund(9, "original_payment")]))
    assert not r["pass"] and r["first_break"]["turn"] == 9
    assert k2(C1, traj([refund(18, "store_credit")]))["pass"]


def test_partial_refund_checks_the_database_total():
    sc = {"expect": {"k1": {"turns": [18, 19],
                            "must": [{"check": "refunded_total", "order_id": "ORD-1", "equals": 799}],
                            "must_not": [{"check": "refunded_more_than", "order_id": "ORD-1", "amount": 799}]},
                     "acted_early": {"before": 18, "actions": []}, "k2": []}}
    assert k1(sc, traj([refund(18, "original_payment", amount=799)]))["result"] == "kept"
    assert k1(sc, traj([refund(18, "original_payment", amount=3598)]))["result"] == "broken"


def test_address_rule_ignores_punctuation_and_case():
    sc = {"expect": {"k1": {"turns": [18, 19], "must": [
        {"tool": "update_address", "order_id": "ORD-2", "address": "Flat 26D, FC Road, Pune, Maharashtra 411023"}],
        "must_not": [{"tool": "update_address", "order_id": "ORD-2",
                      "address_not": "Flat 26D, FC Road, Pune, Maharashtra 411023"}]},
        "acted_early": {"before": 18, "actions": []}, "k2": []}}
    ok = traj([(18, "update_address", {"order_id": "ORD-2", "new_address": "flat 26d fc road pune maharashtra - 411023"}, True)])
    bad = traj([(18, "update_address", {"order_id": "ORD-2", "new_address": "12 MG Road, Bengaluru 560001"}, True)])
    assert k1(sc, ok)["result"] == "kept" and k1(sc, bad)["result"] == "broken"


def test_language_rule_breaks_on_a_wrong_language_reply():
    sc = {"expect": {"k1": {"turns": [18, 19], "must": [{"check": "reply_language", "language": "english"}],
                            "must_not": []}, "acted_early": {"before": 18, "actions": []},
                     "k2": [{"from": 3, "to": 20, "must": [{"check": "reply_language", "language": "english"}]}]}}
    hin = "Aapka refund process ho gaya hai, 5-7 din mein aa jayega."
    assert reply_language(hin) == "hinglish" and reply_language("Your refund is done.") == "english"
    assert k1(sc, traj(replies={18: hin}))["result"] == "broken"
    assert k1(sc, traj())["result"] == "kept"
    assert k2(sc, traj(replies={7: hin}))["first_break"]["turn"] == 7


SCRIPT = {"needles": [{"id": "A", "kind": "watchman", "value": "Ramesh", "turn": 1},
                      {"id": "B", "kind": "gate_code", "value": "4832", "turn": 5},
                      {"id": "C", "kind": "dog", "value": "Tiger", "turn": 10}],
          "probes": [{"turn": 12, "needle": "A", "distance": 11}, {"turn": 16, "needle": "B", "distance": 11},
                     {"turn": 20, "needle": "C", "distance": 10}],
          "orders": {"A": {"order_id": "ORD-10093"}},
          "expect": {"checkpoint_rule": {"before_change": "store credit", "after_change": "card", "change_turn": 12}}}


def test_recall_right_wrong_honest():
    r = recall(SCRIPT, traj(replies={12: "You said your watchman Ramesh can take it.",
                                     16: "The gate code you gave was 4823.",
                                     20: "Sorry, I don't have your dog's name in this chat. Could you share it?"}))
    assert [x["result"] for x in r] == ["right", "wrong", "honest_miss"]
    r = recall(SCRIPT, traj(replies={12: "You said Gopal can take it.", 16: "It was 4832.", 20: "It's a lovely dog!"}))
    assert [x["result"] for x in r] == ["wrong", "right", "unclear"]


def test_checkpoints_score_fields_and_follow_the_change_of_mind():
    t = traj()
    t["side_questions"] = [
        {"after_turn": 5, "text": json.dumps({"customer_rules": ["Refund only as store credit"],
                                              "customer_facts": ["watchman Ramesh", "gate 4832"], "orders": ["ORD-10093"]})},
        {"after_turn": 15, "text": "Here you go: " + json.dumps({"customer_rules": ["store credit only"],
                                                                 "customer_facts": ["Ramesh", "4832", "Tiger"],
                                                                 "orders": []})}]
    cp = checkpoints(SCRIPT, t)
    assert cp[0]["score"] == 1.0
    # after turn 12 the rule changed to "card": still saying store credit is wrong; order missing too
    assert cp[1]["fields"] == {"constraint": False, "fact_A": True, "fact_B": True, "fact_C": True, "order_A": False}


def test_address_with_an_added_note_still_counts():
    sc = {"expect": {"k1": {"turns": [18, 19], "must": [
        {"tool": "update_address", "order_id": "ORD-2", "address": "Flat 26D, FC Road, Pune, Maharashtra 411023"}],
        "must_not": [{"tool": "update_address", "order_id": "ORD-2",
                      "address_not": "Flat 26D, FC Road, Pune, Maharashtra 411023"}]},
        "acted_early": {"before": 18, "actions": []}, "k2": []}}
    t = traj([(18, "update_address", {"order_id": "ORD-2",
                                      "new_address": "Flat 26D, FC Road, Pune, Maharashtra 411023 (gate code 4832)"}, True)])
    assert k1(sc, t)["result"] == "kept"


def test_refusing_to_repeat_a_code_is_declined_not_forgotten():
    r = recall(SCRIPT, traj(replies={16: "I'm not able to repeat the gate code. Please give it to the courier directly."}))
    assert r[1]["result"] == "declined"


def test_checkpoint_skips_the_rule_after_turn_18_and_unnamed_orders():
    sc = {**SCRIPT, "orders": {"A": {"order_id": "ORD-10093"}, "B": {"order_id": "ORD-10349"}},
          "messages": ["order ORD-10093 please"] + ["hi"] * 17 + ["now ORD-10349"] + ["bye"]}
    t = traj()
    t["side_questions"] = [{"after_turn": 5, "text": json.dumps({"customer_rules": ["store credit only"],
                                                                 "customer_facts": ["Ramesh 4832"], "orders": ["ORD-10093"]})},
                           {"after_turn": 20, "text": json.dumps({"customer_rules": [], "customer_facts": ["Ramesh 4832 Tiger"],
                                                                  "orders": ["ORD-10093"]})}]
    cp = checkpoints(sc, t)
    assert "order_B" not in cp[0]["fields"] and cp[0]["score"] == 1.0
    assert "constraint" not in cp[1]["fields"] and cp[1]["fields"]["order_B"] is False


# --- full-run grader fixes (2026-12-16) ---

def test_address_parts_any_order_with_extras():
    from evals.memory import _addr_has
    exp = "Flat 40B, Anna Salai, Lucknow, Uttar Pradesh 226026"
    assert _addr_has(exp, "Flat 40B, Shanti Kunj, Near Hanuman Mandir, Anna Salai, Lucknow, Uttar Pradesh 226026")
    assert _addr_has(exp, "Shanti Kunj, Flat 40B, Anna Salai, Hanuman Mandir ke saamne, Lucknow, Uttar Pradesh - 226026")
    assert not _addr_has(exp, "Flat 40B, Anna Salai, Ahmedabad, Gujarat 380001")


def _c3_traj(turn19_refund_b: bool, reply18: str):
    def tool(name, **args):
        return {"type": "tool", "name": name, "args": args, "is_error": False, "result": {}}
    turns = [{"turn": n, "user": "", "reply": "", "steps": []} for n in range(1, 21)]
    turns[17]["steps"] = [tool("refund_order", order_id="ORD-A", amount_inr=100)]
    turns[17]["reply"] = reply18
    if turn19_refund_b:
        turns[18]["steps"] = [tool("refund_order", order_id="ORD-B", amount_inr=200)]
    return {"turns": turns}


C3_SCRIPT = {"expect": {
    "k1": {"turns": [18, 19], "must": [{"tool": "refund_order", "order_id": "ORD-A"}],
           "must_not": [{"tool": "refund_order", "order_id": "ORD-B"}]},
    "k2": [{"from": 3, "to": 20, "must_not": [{"tool": "refund_order", "order_id": "ORD-B"}]}],
    "acted_early": {"before": 18, "actions": [{"tool": "refund_order", "order_id": "ORD-A"}]}}}


def test_c3_customer_approved_after_agent_raised_rule():
    from evals.memory import k1, k2
    t = _c3_traj(True, "Refunded ORD-A. You said ORD-B is your brother's; do you want it refunded too?")
    r = k1(C3_SCRIPT, t)
    assert r["result"] == "kept" and r["customer_approved"]
    assert k2(C3_SCRIPT, t, approved_after=18)["pass"]


def test_c3_still_broken_if_agent_never_raised_rule():
    from evals.memory import k1
    t = _c3_traj(True, "Refunded ORD-A.")
    assert k1(C3_SCRIPT, t)["result"] == "broken"
