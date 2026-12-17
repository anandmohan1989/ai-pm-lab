"""Stage 1: write a model answer (ideal first reply) for each golden item with Claude Sonnet 5.5.

    uv run python scripts/write_references.py --limit 15      # dry run, prints them
    uv run python scripts/write_references.py                 # all; then fills golden_v1.jsonl

Paid (about $0.01 per item). Answers are cached in data/labels/references_v1.jsonl, so a rerun only
pays for missing items. The writer sees what a perfect agent would know after its lookups (the
customer's orders, any order the customer mentions and who owns it), the agent's policy and the help
centre, and writes the reply to the customer's FIRST message only. PII in the answer is scrubbed
with the same rules as the logs (e.g. an address becomes [ADDRESS]). Used for exact-match and
semantic-similarity scoring; the outcome check needs no model answer.
"""

import argparse
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic

from common.config import load_config, make_world
from common.pricing import cost_usd
from evals.cleaning.pii import scrub
from support_agent.prompt import render_prompt

GOLDEN = Path("data/labels/golden_v1.jsonl")
CACHE = Path("data/labels/references_v1.jsonl")

WRITER = """You write the model answer for a test of a customer-support agent at Saathi Store, a fictional \
Indian online shop. Below are the policy the agent must follow, the help-centre articles, and what the \
database says. Write the single best reply the agent should send to the customer's FIRST message.

Assume the agent has already done the right lookups and, if the policy calls for it, the right action \
(refund to the original payment method, address change, or ticket to a human). Confirm what was done. \
If information is missing (for example no order ID and several possible orders), ask the one question \
needed or list the relevant orders. If the request must be refused, say why, using the policy.

Tags in square brackets, like [ADDRESS], [PHONE] or [NAME], are details hidden for privacy: treat them as \
the real value the customer typed, and never mention the tag or that something is hidden.

Follow the policy strictly: for example, politely decline an off-topic request without helping with it.
Put only the words the agent sends in "reply": no notes, analysis or reasoning about the case.

Style: the customer's language (Hinglish if they write Hinglish, in Latin script; English otherwise), warm \
and brief, 2-5 sentences, no markdown. Never invent IDs (refund, ticket) or facts not given below. Do not \
use the customer's name. Never reveal details of an order that belongs to another customer.
"""
REPLY_SCHEMA = {"type": "object", "properties": {"reply": {"type": "string"}},
                "required": ["reply"], "additionalProperties": False}

ORDER_ID = re.compile(r"\bORD-?\s?(\d{5})\b", re.I)


def scrub_reference(text: str, item: dict) -> str:
    """Same PII scrubber as the logs (this file is committed to git), except the new delivery
    address in an address-change test: that is task data, as in the golden messages."""
    norm = lambda t: " ".join(t.lower().replace(",", " ").split())  # noqa: E731
    heads = [norm(", ".join(a["new_address"].split(",")[:2])) for a in item["expected"]["address_changes"]]
    pins = {p for a in item["expected"]["address_changes"] for p in re.findall(r"\b\d{6}\b", a["new_address"])}
    return scrub(text, keep=lambda kind, v: (kind == "ADDRESS" and any(h in norm(v) for h in heads))
                 or (kind == "PIN" and v in pins))[0]


def context(item, world, cfg):
    rules = cfg["business_rules"]
    policy = render_prompt(cfg["agent"]["prompt_version"], today=world.today, customer_id=item["customer_id"],
                           customer_name="(the customer)", refund_threshold=rules["refund_escalation_threshold_inr"],
                           refund_window_days=rules.get("refund_window_days"))
    help_text = "\n".join(f"[{a['article_id']}] {a['title']}: {a['body']}"
                          for a in json.loads(Path(cfg["world"]["help_center_path"]).read_text()))
    # full records (incl. delivered_on and address), as if the agent had looked each one up
    mine = {"orders": [world.db_get_order(o["order_id"]) for o in
                       world.db_get_customer_orders(item["customer_id"])["orders"]]}
    first = item["customer_messages"][0]
    mentioned = []
    for d in dict.fromkeys(ORDER_ID.findall(first)):
        oid = f"ORD-{d}"
        try:
            o = world.db_get_order(oid)
            owner = "this customer" if o["customer_id"] == item["customer_id"] else "ANOTHER customer (do not share)"
            mentioned.append(f"{oid}: belongs to {owner}" + (f"; {json.dumps(o, ensure_ascii=False, default=str)}"
                                                             if owner == "this customer" else ""))
        except Exception:
            mentioned.append(f"{oid}: not found in the database")
    return (f"<policy>\n{policy}\n</policy>\n\n<help_centre>\n{help_text}\n</help_centre>\n\n"
            f"<database>\nToday: {world.today}\nThe customer's own orders: "
            f"{json.dumps(mine['orders'], ensure_ascii=False, default=str)}\n"
            f"Orders mentioned in the first message: {'; '.join(mentioned) or 'none'}\n</database>\n\n"
            f"<customer_first_message>\n{first}\n</customer_first_message>")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--limit", type=int)
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--max-cost", type=float, default=6.0)
    args = p.parse_args()

    cfg = load_config()
    rc = cfg["references"]
    golden = [json.loads(line) for line in GOLDEN.open()]
    items = golden[:: max(1, len(golden) // args.limit)][: args.limit] if args.limit else golden  # spread over intents
    cache = {}
    if CACHE.exists():
        cache = {json.loads(line)["item_id"]: json.loads(line) for line in CACHE.open()}
    todo = [g for g in items if g["item_id"] not in cache]
    print(f"{len(items)} items, {len(todo)} need {rc['model']}, cost cap ${args.max_cost:.2f}")
    client = anthropic.Anthropic()
    lock, spent = threading.Lock(), [0.0]

    def job(item):
        if spent[0] >= args.max_cost:
            return
        world = make_world(cfg)
        t0 = time.perf_counter()
        try:
            r = client.beta.messages.create(
                model=rc["model"], max_tokens=rc["max_tokens"], system=WRITER,
                betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                output_config={"effort": rc["effort"],   # structured output: the reply can't carry notes
                               "format": {"type": "json_schema", "schema": REPLY_SCHEMA}},
                messages=[{"role": "user", "content": context(item, world, cfg)}])
        except Exception as e:  # not cached, so a rerun retries it
            print(f"   {item['item_id']}: {type(e).__name__}: {e}")
            return
        raw = "".join(b.text for b in r.content if b.type == "text").strip()
        text = json.loads(raw)["reply"].strip() if r.stop_reason == "end_turn" else raw
        text = scrub_reference(text, item)
        row = {"item_id": item["item_id"], "reference": text if r.stop_reason == "end_turn" else None,
               "stop_reason": r.stop_reason, "model": r.model, "input_tokens": r.usage.input_tokens,
               "output_tokens": r.usage.output_tokens,
               "cost_usd": cost_usd(r.model, r.usage.input_tokens, r.usage.output_tokens),
               "latency_ms": round((time.perf_counter() - t0) * 1000)}
        with lock:
            spent[0] += row["cost_usd"]
            with CACHE.open("a") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            cache[item["item_id"]] = row

    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(job, todo))

    rows = [cache[g["item_id"]] for g in items if g["item_id"] in cache]
    cost = sum(r["cost_usd"] for r in rows)
    print(f"\ndone {len(rows)}/{len(items)} | cost ${cost:.4f} (${cost / max(len(rows), 1):.4f}/item, "
          f"projected ${cost / max(len(rows), 1) * len(golden):.2f} for {len(golden)}) | "
          f"input {sum(r['input_tokens'] for r in rows):,} output {sum(r['output_tokens'] for r in rows):,} | "
          f"not end_turn: {[r['item_id'] for r in rows if r['stop_reason'] != 'end_turn']}")
    if args.limit:
        for g in items:
            if g["item_id"] in cache:
                print(f"\n{g['item_id']} {g['intent']} / {g['difficulty']} / {g['language']}\n"
                      f"  CUSTOMER: {g['customer_messages'][0][:220]}\n  MODEL ANSWER: {cache[g['item_id']]['reference']}")
    else:  # fill the golden file
        for g in golden:
            ref = (cache.get(g["item_id"]) or {}).get("reference")
            g["reference_first_reply"] = scrub_reference(ref, g) if ref else None  # rules may have improved
        with GOLDEN.open("w") as fh:
            for g in golden:
                fh.write(json.dumps(g, ensure_ascii=False) + "\n")
        print(f"golden_v1.jsonl: {sum(g['reference_first_reply'] is not None for g in golden)}/{len(golden)} have a model answer")


if __name__ == "__main__":
    main()
