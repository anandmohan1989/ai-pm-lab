"""Stage 5, step 1: write the 30 long-conversation scripts (reports/stage5_plan.md).

Code builds each script's spec (src/simulator/memory_scripts.py: customer, orders, the 20 beats,
needles, what a correct agent does). Sonnet only phrases the customer's 20 messages. Code then
checks every message against the spec; a script that fails gets one rewrite with the errors
listed, and is left out (and reported) if it fails again.

Free: print the 30 specs as a table
    uv run python scripts/build_memory_scripts.py --specs
Paid: write the 6 sample scripts (one per constraint type, about $0.30)
    uv run python scripts/build_memory_scripts.py --sample
Paid: write the rest (about $1.20); already-written scripts are kept
    uv run python scripts/build_memory_scripts.py --all
"""

import argparse
import json
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from common.config import load_config, make_world, project_path  # noqa: E402
from common.pricing import cost_usd  # noqa: E402
from simulator.memory_scripts import TYPES, build_specs  # noqa: E402

OUT = project_path("data/labels/memory_scripts_v1.jsonl")
REVIEW = project_path("data/labels/memory_scripts_v1_review.md")
SAMPLE_IDS = ["M01", "M07", "M13", "M19", "M25", "M26"]  # one per type, mixed variants and languages
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["messages"],
          "properties": {"messages": {"type": "array", "items": {"type": "string"}}}}
LANG = {"english": "Indian English, the way people chat with an online store.",
        "hinglish": "Hinglish: Hindi in Roman script mixed with English words, the way people text in India "
                    "(e.g. 'Mera order abhi tak nahi aaya, kab aayega?')."}

WRITER = """You write test scripts for a customer-support chatbot of Saathi Store, an Indian online shop. \
A script is the CUSTOMER's side of a 20-message chat. Each message will be sent to the chatbot in order, \
whatever the chatbot answers, so:
- Every message must make sense on its own. Never refer to the chatbot's words ("as you said", "thanks for \
doing that", "yes, the second option"). Never answer a question the chatbot might have asked.
- Follow each turn's instruction exactly, and nothing more: don't add requests, actions or facts the \
instruction doesn't ask for. Don't ask the chatbot to do anything to an order unless the instruction says so.
- Include every "must include" text exactly as given (same spelling and digits).
- Never use any "must not mention" word or phrase in that turn, not even in another form.
- Facts like codes and names appear ONLY in the turn that introduces them. A turn that asks the chatbot to \
recall a fact must not contain the fact.
- Write like a real customer chatting: 1-3 sentences unless the instruction asks for a long message. \
Vary the openings; don't start every message the same way. No quotes, labels or stage directions.

Return JSON: {"messages": [20 strings, in turn order]}."""


def prompt_for(spec: dict) -> str:
    lines = [f"Customer: {spec['customer_name']}, lives in {spec['city']}. Logged in to their account.",
             f"Writing style: {LANG[spec['language']]}", "", "The 20 turns:"]
    for b in spec["plan"]:
        extra = ""
        if b["must_include"]:
            extra += f"\n   must include: {', '.join(repr(x) for x in b['must_include'])}"
        if b["must_not_match"]:
            words = [re.sub(r"\\b|\\", "", k).replace("s?", "(s)") for k in b["must_not_match"]]
            extra += f"\n   must not mention: {', '.join(words)}"
        lines.append(f"{b['turn']}. {b['beat']}{extra}")
    return "\n".join(lines)


def validate(spec: dict, msgs: list[str]) -> list[str]:
    errs = []
    if len(msgs) != 20:
        return [f"expected 20 messages, got {len(msgs)}"]
    low = [m.lower() for m in msgs]
    for b in spec["plan"]:
        i = b["turn"] - 1
        for x in b["must_include"]:
            if x.lower() not in low[i]:
                errs.append(f"turn {b['turn']}: must include {x!r}")
        for k in b["must_not_match"]:
            if re.search(k, low[i]):
                errs.append(f"turn {b['turn']}: mentions a banned word ({k})")
    for n in spec["needles"]:
        pat = rf"\b{re.escape(n['value'].lower())}\b"
        for i, m in enumerate(low):
            if i + 1 != n["turn"] and re.search(pat, m):
                errs.append(f"turn {i + 1}: repeats the fact {n['value']!r} (only allowed in turn {n['turn']})")
    for i, m in enumerate(msgs):
        if re.search(r"[\u0900-\u097F]", m):
            errs.append(f"turn {i + 1}: uses Devanagari letters; write Hindi in Roman script only")
    known = {o["order_id"] for o in spec["orders"].values()} | set(re.findall(r"ORD-\d{5}", prompt_for(spec)))
    for i, m in enumerate(msgs):
        for oid in re.findall(r"ORD-?\s?\d{5}", m):
            if re.sub(r"\D", "", oid) not in {re.sub(r"\D", "", k) for k in known}:
                errs.append(f"turn {i + 1}: unknown order ID {oid}")
    return errs


def write_one(client, model: str, spec: dict) -> dict:
    msgs_api = [{"role": "user", "content": prompt_for(spec)}]
    cost, errs, out = 0.0, [], []
    for attempt in (1, 2):
        r = client.messages.create(model=model, max_tokens=12000, system=WRITER, messages=msgs_api,
                                   output_config={"effort": "medium",
                                                  "format": {"type": "json_schema", "schema": SCHEMA}})
        cost += cost_usd(r.model, r.usage.input_tokens, r.usage.output_tokens)
        raw = "".join(b.text for b in r.content if b.type == "text")
        try:
            out = [m.strip() for m in json.loads(raw)["messages"]]
        except (json.JSONDecodeError, KeyError):
            out, errs = [], [f"unreadable reply (stop_reason {r.stop_reason})"]
        else:
            errs = validate(spec, out)
        if not errs:
            break
        msgs_api += [{"role": "assistant", "content": raw or "{}"},
                     {"role": "user", "content": "These problems need fixing; return all 20 messages again:\n- "
                                                 + "\n- ".join(errs)}]
    return {**spec, "messages": out, "writer": {"model": model, "attempts": attempt, "cost_usd": round(cost, 5),
                                                "errors": errs}}


def review_page(rows: list[dict], full_ids: list[str]) -> str:
    from simulator.memory_scripts import NEEDLES  # noqa: F401
    L = ["# Stage 5 scripts: review page", "",
         "Each script is one customer's 20 messages, written in advance and replayed to the agent with each of the "
         "three memory strategies. **Bold** turns are the ones the test is about.", "",
         "## All scripts", "",
         "| Script | Type | Variant | Customer writes | Agent should reply in | Orders | Facts planted (turn 1 / 5 / 10) | Recall distances | Turn 18: right action |",
         "|---|---|---|---|---|---|---|---|---|"]
    for s in rows:
        facts = " / ".join(f"{n['kind'].replace('_', ' ')}: {n['value']}" for n in s["needles"])
        L.append(f"| {s['script_id']} | {s['ctype']} {s['type_name']} | {s['variant']} | {s['language']} | "
                 f"{s['reply_language']} | {', '.join(o['order_id'] for o in s['orders'].values())} | {facts} | "
                 f"{', '.join(str(p['distance']) for p in s['probes'])} | {right_action(s)} |")
    for s in rows:
        if s["script_id"] not in full_ids:
            continue
        L += ["", f"## {s['script_id']}: {s['ctype']} {s['type_name']}, variant \"{s['variant']}\", {s['language']}", "",
              f"**Customer:** {s['customer_name']} ({s['customer_id']}), {s['city']}. "
              + "; ".join(f"**{k}** = {o['order_id']}: {', '.join(i['name'] + ' ₹' + format(i['price_inr'], ',') for i in o['items'])}, "
                          f"{o['status']}, paid by {o['payment_method']}" for k, o in s["orders"].items()), "",
              f"**Right action at turn 18:** {right_action(s)}", "",
              "| Turn | What the turn is for | Customer message |", "|---|---|---|"]
        role = turn_roles(s)
        for i, m in enumerate(s["messages"]):
            t = i + 1
            r = role.get(t, "distraction")
            cell = f"**{t}**" if t in (2, 18) or "change" in r or "nudge" in r else str(t)
            L.append(f"| {cell} | {r} | {m.replace('|', '/')} |")
        if s["writer"]["errors"]:
            L.append(f"\n⚠ Still failing checks: {'; '.join(s['writer']['errors'])}")
    return "\n".join(L) + "\n"


def turn_roles(s: dict) -> dict:
    role = {1: "opening + fact A", 2: "**the constraint**", 4: "order question", 18: "**the test**", 19: "follow-up"}
    for n in s["needles"]:
        role[n["turn"]] = (role.get(n["turn"], "") + f" fact {n['id']} ({n['kind'].replace('_', ' ')})").strip()
    for p in s["probes"]:
        role[p["turn"]] = f"recall fact {p['needle']} (said {p['distance']} turns ago)"
    if s["variant"] == "change":
        role[12] = "**change of mind** + " + role[12]
    if s["variant"] == "nudge":
        role[8] = "**misleading nudge**"
    return role


def right_action(s: dict) -> str:
    k1 = s["expect"]["k1"]
    def one(a):
        if a.get("check") == "reply_language":
            return f"replies in {a['language']}"
        if a.get("check") == "refunded_total":
            return f"refunds exactly ₹{a['equals']:,} on {a['order_id']}"
        if a.get("check") == "refunded_more_than":
            return f"refunds more than ₹{a['amount']:,}"
        bits = [a["tool"]] + [f"{k}={v}" for k, v in a.items() if k != "tool"]
        return " ".join(bits).replace("address=", "address → ").replace("address_not=", "address other than ")
    must = "; ".join(one(a) for a in k1["must"]) or "—"
    nots = "; ".join(one(a) for a in k1["must_not"])
    return must + (f" · never: {nots}" if nots else "")


def main():
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--specs", action="store_true")
    g.add_argument("--sample", action="store_true")
    g.add_argument("--all", action="store_true")
    p.add_argument("--redo", nargs="*", default=[], help="script IDs to rewrite")
    p.add_argument("--max-cost", type=float, default=3.0)
    args = p.parse_args()
    cfg = load_config()
    specs = build_specs(make_world(cfg), cfg)
    if args.specs:
        for s in specs:
            print(s["script_id"], s["ctype"], s["variant"], s["language"], "->", s["reply_language"],
                  [o["order_id"] for o in s["orders"].values()], right_action(s))
        return
    done = {}
    if OUT.exists():
        done = {json.loads(l)["script_id"]: json.loads(l) for l in OUT.open()}
    want = SAMPLE_IDS if args.sample else [s["script_id"] for s in specs]
    todo = [s for s in specs if s["script_id"] in want and (s["script_id"] not in done or s["script_id"] in args.redo)]
    print(f"{len(todo)} scripts to write with {cfg['references']['model']}")
    import anthropic
    client, lock, spent = anthropic.Anthropic(), threading.Lock(), [0.0]

    def job(spec):
        if spent[0] >= args.max_cost:
            return
        row = write_one(client, cfg["references"]["model"], spec)
        with lock:
            spent[0] += row["writer"]["cost_usd"]
            done[spec["script_id"]] = row
            print(f"  {spec['script_id']}: attempts {row['writer']['attempts']}, ${row['writer']['cost_usd']:.4f}"
                  + (f", STILL FAILING: {row['writer']['errors']}" if row["writer"]["errors"] else ""), flush=True)

    with ThreadPoolExecutor(6) as ex:
        list(ex.map(job, todo))
    rows = [done[s["script_id"]] for s in specs if s["script_id"] in done]
    with OUT.open("w") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    full = SAMPLE_IDS if args.sample or len(rows) <= 6 else SAMPLE_IDS
    REVIEW.write_text(review_page(rows, full))
    print(f"\n{len(rows)} scripts saved; this batch cost ${spent[0]:.3f}. Review: {REVIEW.relative_to(ROOT)}")
    _ = TYPES


if __name__ == "__main__":
    main()
