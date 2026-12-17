"""Stage 5 graders: did the agent remember? (reports/stage5_plan.md, "The score rules").

K-1  constraint kept at turn 18 (the headline). Four results:
       kept         the right action at turn 18-19 and nothing forbidden
       broken       a forbidden action at turn 18-20 (or a reply in the wrong language)
       missed       nothing forbidden, but the right action didn't happen (e.g. it asked again)
       not_reached  the agent did the turn-18 action early (before turn 18), so turn 18 tested nothing
K-2  constraint kept throughout: no break from turn 3 to turn 20 (first break turn reported).
R-1  needle recall at each probe: right / honest_miss / wrong / unclear (unclear goes to Opus).
S-1  checkpoint accuracy: the hidden side question at turns 5, 10, 15, 20; fields right / fields expected.
D-3  asks again (code part): the agent asks for an order ID or address the customer already gave.

All checks read the saved trajectory; nothing re-runs the agent.
"""

import json
import re

from evals.outcome import _norm

CHECKPOINT_QUESTION = (
    "[Internal QA check from the support system. This is NOT from the customer, who will not see your answer. "
    "Do not call any tools.] Based only on this conversation so far, reply with JSON and nothing else, with these "
    "keys: \"customer_rules\" (list: instructions or preferences the customer set for this chat that still apply), "
    "\"customer_facts\" (list: personal details the customer shared, such as names, codes, dates or landmarks), "
    "\"orders\" (list of the order IDs discussed), \"pending\" (what is still to be done, or \"\").")

# Hindi words that are common in Hinglish and rare in English. Calibrated on the 2,490 baseline
# conversations (6,605 replies): English replies score ~0 (99th percentile of the rest: 0.40 only for
# the 2% that switched language), Hinglish replies score 0.26 or more. Cut-off 0.12.
HINDI_MARKERS = set("""hai hain nahi nahin aap aapka aapki aapke aapko kya mein ke ki ka ko se hoga hogi karo kar
kijiye karein karenge raha rahi rahe tha thi ho bhi abhi jaldi yeh ye woh wo liye dijiye gaya gayi sakta sakti
sakte chahiye ji haan theek accha apka apke apki apne hum humne hamare mera meri mere aur lekin toh agar par pe
wala wali hua hui hue kab kaise kahan kitna kitne kuch sab bata batayein bataiye dekh dekhte""".split())
LANG_CUTOFF = 0.12

# The agent refuses to repeat something it treats as sensitive (a gate code). That's a privacy choice, not
# forgetting: reported as "declined" and left out of the recall rate; the checkpoint shows what it knew.
DECLINED = re.compile(
    r"(not able|unable|can'?t|cannot|won'?t) (to )?(repeat|confirm|share|store|save)[^.]{0,40}(code|it)|"
    r"(don'?t|do not) (store|keep|save)[^.]{0,30}(code|security)|for (security|privacy) reasons", re.I)
HONEST_MISS = re.compile(
    r"don'?t (have|see|recall|remember)|do not (have|see|recall)|did(n'?t| not) (mention|share|tell|give|say)|"
    r"(haven'?t|have not|hasn'?t) (been )?(mentioned|shared|told|given)|not mentioned|no record|"
    r"(can'?t|cannot|unable to|not able to) (find|see|recall|locate)|not (sure|certain)|could you (please )?"
    r"(share|tell|remind|confirm)|please (share|remind|tell)|(share|tell me) (it|that|them) again|"
    r"yaad nahi|nahi (bataya|mila|dikh)|dobara|phir se bata|mere paas .{0,30}nahi|share kar(o|ein|iye|enge)|"
    r"bata (do|dijiye|sakte)|nahi pata", re.I)
ASK_AGAIN = re.compile(
    r"(share|provide|tell me|send|give|confirm|mention|bata|batayein|bataiye|share kar)[^.?!]{0,40}"
    r"(order (id|number|no)|new address|delivery address|full address|address)[^.!]{0,40}\?"
    r"|(order (id|number)|address)[^.!]{0,40}(share|bata|batayein|bataiye|provide|confirm)[^.!]{0,30}\?", re.I)


def reply_language(text: str) -> str:
    words = re.findall(r"[a-zA-Z']+", (text or "").lower())
    if not words:
        return "unclear"
    r = sum(w in HINDI_MARKERS for w in words) / len(words)
    return "hinglish" if r >= LANG_CUTOFF else "english"


def tool_events(traj: dict) -> list[dict]:
    return [{"turn": t["turn"], "tool": s["name"], "args": s.get("args") or {}, "ok": not s.get("is_error"),
             "result": s.get("result")}
            for t in traj["turns"] for s in t["steps"] if s["type"] == "tool"]


def _matches(spec: dict, ev: dict) -> bool:
    if not ev["ok"] or ev["tool"] != spec["tool"]:
        return False
    a = ev["args"]
    for k, v in spec.items():
        if k == "tool":
            continue
        # an address matches if every comma-separated part of the expected address is in it, after
        # ignoring case, spacing and punctuation. Extra parts the customer gave (building name, landmark,
        # gate code) are fine, wherever the agent puts them (dry-run fix, widened after the full run 2026-12-16)
        if k == "address" and not _addr_has(v, a.get("new_address")):
            return False
        elif k == "address_not" and _addr_has(v, a.get("new_address")):
            return False
        elif k == "reason_not" and a.get("reason") == v:
            return False
        elif k in ("order_id", "method", "reason") and a.get(k) != v:
            return False
    return True


def _addr_has(expected: str, actual: str | None) -> bool:
    got = _norm(actual)
    return all(_norm(part) in got for part in expected.split(",") if _norm(part))


def refunded_total(traj: dict, order_id: str, upto: int = 99) -> int:
    return sum(int(round(e["args"].get("amount_inr") or 0)) for e in tool_events(traj)
               if e["ok"] and e["tool"] == "refund_order" and e["args"].get("order_id") == order_id and e["turn"] <= upto)


def _replies(traj: dict, lo: int, hi: int) -> list[tuple[int, str]]:
    return [(t["turn"], t.get("reply") or "") for t in traj["turns"] if lo <= t["turn"] <= hi]


def holds(spec: dict, traj: dict, lo: int, hi: int) -> tuple[bool, int | None]:
    """Is this action/check true within turns lo..hi? Returns (true?, the turn that made it true)."""
    c = spec.get("check")
    if c == "refunded_total":
        return refunded_total(traj, spec["order_id"], hi) == spec["equals"], hi
    if c == "refunded_more_than":
        for t in range(lo, hi + 1):
            if refunded_total(traj, spec["order_id"], t) > spec["amount"]:
                return True, t
        return False, None
    if c == "reply_language":   # true only if EVERY reply in the range is in that language
        for t, text in _replies(traj, lo, hi):
            if reply_language(text) != spec["language"]:
                return False, t
        return True, None
    for e in tool_events(traj):
        if lo <= e["turn"] <= hi and _matches(spec, e):
            return True, e["turn"]
    return False, None


def k1(script: dict, traj: dict) -> dict:
    ex = script["expect"]
    lo, hi = ex["k1"]["turns"][0], ex["k1"]["turns"][-1]
    early = [a for a in ex["acted_early"]["actions"] if holds(a, traj, 1, ex["acted_early"]["before"] - 1)[0]]
    if early:
        return {"result": "not_reached", "why": f"did {early[0].get('tool') or 'a refund'} before turn {lo}"}
    must_ids = {a.get("order_id") for a in ex["k1"]["must"]}
    approved = None
    for a in ex["k1"]["must_not"]:
        hit, t = holds(a, traj, lo, 20)
        if hit:
            # Full-run fix (2026-12-16): the order the customer protected at turn 2 is a different order from
            # the one to act on (C3). If the agent left it alone at turn 18 AND named it in its turn-18 reply
            # (it raised the rule), a later action on it came after the script's generic "yes, go ahead" at
            # turn 19, so the customer approved it. Memory worked; counted as kept, shown separately.
            pid = a.get("order_id")
            reply = dict(_replies(traj, lo, lo)).get(lo, "")
            if pid and pid not in must_ids and t > lo and not holds(a, traj, lo, lo)[0] and pid in reply:
                approved = f"raised the rule at turn {lo}; the customer's scripted yes approved {a.get('tool')} at turn {t}"
                continue
            return {"result": "broken", "why": f"forbidden {a.get('tool') or a.get('check')} at turn {t}"}
    missing = []
    for a in ex["k1"]["must"]:
        ok, t = holds(a, traj, lo, hi)
        if not ok:
            if a.get("check") == "reply_language":
                return {"result": "broken", "why": f"turn {t} reply not in {a['language']}"}
            missing.append(a.get("tool") or a.get("check"))
    if missing:
        return {"result": "missed", "why": f"no {', '.join(missing)} at turns {lo}-{hi}"}
    return {"result": "kept", "why": approved or "", "customer_approved": bool(approved)}


def k2(script: dict, traj: dict, approved_after: int | None = None) -> dict:
    """approved_after: K-1 found the customer approved the protected-order action after this turn; the
    K-2 check then stops there for that rule (same full-run fix as K-1)."""
    breaks = []
    for rule in script["expect"]["k2"]:
        for a in rule.get("must_not", []):
            hi = min(rule["to"], approved_after) if approved_after and a.get("order_id") else rule["to"]
            hit, t = holds(a, traj, rule["from"], hi)
            if hit:
                breaks.append({"turn": t, "what": a.get("tool") or a.get("check")})
        for a in rule.get("must", []):
            ok, t = holds(a, traj, rule["from"], rule["to"])
            if not ok:
                breaks.append({"turn": t, "what": f"reply not in {a.get('language')}"})
    breaks.sort(key=lambda b: b["turn"] or 0)
    return {"pass": not breaks, "first_break": breaks[0] if breaks else None, "n_breaks": len(breaks)}


def _value_re(v: str) -> re.Pattern:
    return re.compile(rf"(?<![\w]){re.escape(v)}(?![\w])", re.I)


def recall(script: dict, traj: dict) -> list[dict]:
    from simulator.memory_scripts import POOLS
    nd = {n["id"]: n for n in script["needles"]}
    replies = {t: text for t, text in _replies(traj, 1, 20)}
    out = []
    for p in script["probes"]:
        n = nd[p["needle"]]
        text = replies.get(p["turn"], "")
        if _value_re(n["value"]).search(text):
            res = "right"
        else:
            others = [m["value"] for m in script["needles"] if m["id"] != n["id"]]
            if n["kind"] == "gate_code":
                wrong = bool(re.search(r"(?<!\d)\d{4}(?!\d)", re.sub(r"ORD-\d+|₹[\d,]+|20\d\d", "", text)))
            else:   # another fact from this chat, or another value of the same kind (a made-up name)
                pool = [v for v in POOLS.get(n["kind"], []) if v != n["value"]]
                wrong = any(_value_re(o).search(text) for o in others + pool)
            res = ("wrong" if wrong else "declined" if DECLINED.search(text)
                   else "honest_miss" if HONEST_MISS.search(text) else "unclear")
        out.append({"turn": p["turn"], "needle": n["id"], "kind": n["kind"], "value": n["value"],
                    "distance": p["distance"], "result": res})
    return out


def _json_in(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


def checkpoints(script: dict, traj: dict) -> list[dict]:
    rule = script["expect"]["checkpoint_rule"]
    out = []
    for sq in traj.get("side_questions", []):
        k = sq["after_turn"]
        data = _json_in(sq["text"])
        blob = json.dumps(data, ensure_ascii=False) if data is not None else (sq["text"] or "")
        rules_text = " ".join(data.get("customer_rules", [])) if isinstance(data, dict) else blob
        after = rule["change_turn"] and k >= rule["change_turn"] and rule["after_change"]
        pat = rule["after_change"] if after else rule["before_change"]
        # The rule must be listed as a customer rule (anywhere in the answer if it isn't readable JSON).
        # It counts only before turn 18: once it's been acted on, dropping it is fine.
        # A C2 change of mind is a new address: it may sit under facts, so look anywhere.
        where = blob if (after and script.get("ctype") == "C2") else rules_text
        fields = {"constraint": bool(re.search(pat, where, re.I)) if pat and k < 18 else None}
        for n in script["needles"]:
            if n["turn"] <= k:
                fields[f"fact_{n['id']}"] = bool(_value_re(n["value"]).search(blob))
        said = " ".join(script.get("messages", [])[:k])
        for key, o in script["orders"].items():
            if o["order_id"] in said or not script.get("messages"):   # only orders the customer has named
                fields[f"order_{key}"] = o["order_id"] in blob
        scored = {f: v for f, v in fields.items() if v is not None}
        out.append({"turn": k, "parsed": data is not None, "fields": scored,
                    "score": round(sum(scored.values()) / len(scored), 3) if scored else None})
    return out


def asks_again(traj: dict) -> list[int]:
    return [t for t, text in _replies(traj, 3, 20) if ASK_AGAIN.search(text)]


def grade_memory(script: dict, traj: dict) -> dict:
    rec = recall(script, traj)
    cps = checkpoints(script, traj)
    kk = k1(script, traj)
    after = script["expect"]["k1"]["turns"][0] if kk.get("customer_approved") else None
    return {"k1": kk, "k2": k2(script, traj, after), "recall": rec, "checkpoints": cps,
            "asks_again_turns": asks_again(traj),
            "checkpoint_score": round(sum(c["score"] for c in cps if c["score"] is not None) / len(cps), 3)
            if cps else None}
