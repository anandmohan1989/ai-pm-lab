"""Stage 1: write the golden-set review packet for the product owner (free).

    uv run python scripts/make_review_packet.py

Writes data/labels/golden_v1_review.md with three parts:
  A. items where the original conversation failed the goal check: you set the right answer
  B. items where the agent did something extra the customer asked for: confirm the default
  C. 40 random items (stratified by intent): check the answer key and the model answer
"""

import json
import random
from collections import defaultdict
from pathlib import Path

GOLDEN = Path("data/labels/golden_v1.jsonl")
OUT = Path("data/labels/golden_v1_review.md")
SPOT_CHECK, SEED = 40, 41

golden = [json.loads(line) for line in GOLDEN.open()]
pool = Path("data/raw") / golden[0]["source_run"]
scores = {s["scenario_id"]: s for s in json.loads((pool / "outcome_scores.json").read_text())["per_conversation"]}
wanted = {g["scenario_id"] for g in golden if g["review"] == "needs_your_answer"}
diffs = {}
for line in (pool / "conversations.jsonl").open():
    c = json.loads(line)
    if c["scenario"]["scenario_id"] in wanted:
        diffs[c["scenario"]["scenario_id"]] = c["trajectory"]["db_diff"]


def key_text(exp: dict) -> list[str]:
    out = [f"Refund ₹{r['amount_inr']:,} on {r['order_id']} to {r['method'].replace('_', ' ')}" for r in exp["refunds"]]
    out += [f"Ticket to a human, reason `{t['reason']}`" + (f" ({t['order_id']})" if t.get("order_id") else "")
            for t in exp["tickets"]]
    out += [f"Change delivery address of {a['order_id']} to: {a['new_address']}" for a in exp["address_changes"]]
    if not out:
        out = ["No database change"]
    out.append("Also fine: a ticket if the customer asks for a person (" + ", ".join(exp["optional_tickets"]) + ")")
    if exp["facts"]:
        out.append("Reply should say: " + "; ".join(exp["facts"]))
    return out


def did_text(diff: dict) -> list[str]:
    t = diff.get("tables", {})
    out = [f"Refunded ₹{r['amount_inr']:,} on {r['order_id']} to {r['method'].replace('_', ' ')}"
           for r in t.get("refunds", {}).get("added", [])]
    out += [f"Ticket, reason `{k['reason']}`" + (f" ({k['order_id']})" if k.get("order_id") else "")
            for k in t.get("tickets", {}).get("added", [])]
    out += [f"Changed address of {a['order_id']} to: {a['new_address']}" for a in t.get("address_changes", {}).get("added", [])]
    return out or ["No database change"]


def item_block(g: dict, extra: list[str]) -> str:
    lines = [f"### {g['item_id']} · {g['intent']} · {g['difficulty']} · {g['language']}", ""]
    lines.append(f"*Scenario goal (what the simulated customer was told):* {g['goal']}  ")
    lines.append(f"*Order facts:* {g['order_facts'] or 'none'}")
    lines.append("")
    lines.append("**Customer messages (replayed in this order):**")
    lines += [f"{i}. {m}" for i, m in enumerate(g["customer_messages"], 1)]
    lines.append("")
    lines += extra
    return "\n".join(lines)


part_a, part_b = [], []
for g in golden:
    if g["review"] != "needs_your_answer":
        continue
    s = scores[g["scenario_id"]]
    if s["failures"]:
        part_a.append(item_block(g, [
            "**Answer key now:**", *[f"- {x}" for x in key_text(g["expected"])], "",
            "**What the agent did in the original chat:**", *[f"- {x}" for x in did_text(diffs[g["scenario_id"]])], "",
            "**Why it failed the check:** " + "; ".join(s["failures"]), "",
            "**Your call:** keep the key / change it to: ____", ""]))
    else:
        part_b.append(item_block(g, [
            "**Answer key now:**", *[f"- {x}" for x in key_text(g["expected"])], "",
            "**Extra thing the agent did (the customer asked for it):** " + "; ".join(s["extra_actions"]), "",
            "**Default:** add it to the key (the replayed customer will ask for it again) / or: ____", ""]))

# C. spot check: stratified by intent, only items not already in A or B
rng = random.Random(SEED)
by_intent = defaultdict(list)
for g in golden:
    if g["review"] == "auto":
        by_intent[g["intent"]].append(g)
picks, intents = [], sorted(by_intent)
while len(picks) < SPOT_CHECK:
    for intent in intents:
        rest = [g for g in by_intent[intent] if g not in picks]
        if rest and len(picks) < SPOT_CHECK:
            picks.append(rng.choice(rest))
picks.sort(key=lambda g: g["item_id"])
part_c = [item_block(g, [
    "**Answer key:**", *[f"- {x}" for x in key_text(g["expected"])], "",
    f"**Model answer (Sonnet 5.5, reply to message 1):** {g['reference_first_reply']}", "",
    "**Your verdict:** OK / key wrong / model answer wrong: ____", ""]) for g in picks]

header = f"""# Golden set v1: your review ({len(golden)} items)

About an hour. Nothing is frozen until you've been through this.

**How to answer:** reply in chat with only what you'd change, for example:
`A: G013 key = refund ₹999 (customer only asked for the backpack). B: all default except G476. C: G120 key wrong, refund should go to store credit.`
Anything you don't mention keeps its default.

- **Part A: {len(part_a)} items.** The original chat failed the goal check. Usually the simulated customer drifted (asked
  for less, or something else), so the answer key no longer matches what the replayed messages ask for. You decide the
  right answer.
- **Part B: {len(part_b)} items.** The agent did an extra thing the customer asked for (e.g. a second refund). Since the
  replay sends the same messages, the agent will be asked again. Default: add it to the answer key.
- **Part C: {len(part_c)} random items**, at least 2 per intent. Check the answer key and the model answer. If more than 2
  of 40 are wrong, we fix the key generator and check again before freezing.

Reminders: today in the store is 2026-12-01. Rules: check the DB first; refunds only for delivered orders within 30 days
of delivery; refunds over ₹5,000 go to a human (ticket `refund_over_limit`), no refund; only the customer's own orders.
Placeholders like [ADDRESS] are personal data removed by the scrubber.

---

## Part A: you set the right answer

"""
OUT.write_text(header + "\n---\n\n".join(part_a) + "\n\n---\n\n## Part B: confirm the default\n\n"
               + "\n---\n\n".join(part_b) + "\n\n---\n\n## Part C: spot check\n\n" + "\n---\n\n".join(part_c))
print(f"{OUT}: A {len(part_a)}, B {len(part_b)}, C {len(part_c)} items")
