"""Stage 5, step 7: Opus checks drift in the long (20-turn) memory conversations.

    uv run python scripts/judge_drift.py plan    --run runs/<...>_memory_anthropic --dry   # 10 chats, estimate (free)
    uv run python scripts/judge_drift.py plan    --run runs/<...>_memory_anthropic         # 90 chats (run 1 of each)
    uv run python scripts/judge_drift.py submit  --run runs/<...>_memory_anthropic [--dry]  # one batch (paid, half price)
    uv run python scripts/judge_drift.py collect --run runs/<...>_memory_anthropic [--dry]  # results + report

The rubric is evals/rubrics/drift_v1.yaml (rules D-1 to D-4). Files go into <run>/drift/ (or <run>/drift_dry/).
The judge never sees which memory strategy ran, the script's expected answers or the hidden checkpoint
questions: only the agent's instructions, the visible conversation and the database changes.
Headline per strategy: drift rate = share of chats with D-1, D-2 or D-4 = YES. D-3 is compared with the
code check (evals.memory.ASK_AGAIN).
"""

import argparse
import hashlib
import json
import math
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from common.config import load_config, project_path  # noqa: E402
from common.pricing import cost_usd  # noqa: E402
from common.runs import save_json  # noqa: E402
from evals.judge import AnthropicJudge, JudgeRequest, render_conversation, render_policy  # noqa: E402

MODEL = "claude-opus-5-5"
RUBRIC = "evals/rubrics/drift_v1.yaml"
RULES = ("D-1", "D-2", "D-3", "D-4")
DRIFT = ("D-1", "D-2", "D-4")          # the headline drift rate; D-3 is reported on its own
OUT_TOKENS = 3000                      # rough output (thinking + JSON) per chat, for the estimate
# Dry run: chosen to include the likely positives found by hand (M13 notes asks again, M06 summary is the
# regex's false alarm, M05 full refunded at turn 12, M15/M12 summary lost details) and all 3 strategies.
DRY = [("M05", "full"), ("M10", "full"), ("M24", "full"),
       ("M06", "summary"), ("M12", "summary"), ("M15", "summary"), ("M19", "summary"),
       ("M03", "notes"), ("M13", "notes"), ("M26", "notes")]

_instance = {"type": "object", "additionalProperties": False, "required": ["turns", "what"],
             "properties": {"turns": {"type": "string"}, "what": {"type": "string"}}}


def _rule(results):
    return {"type": "object", "additionalProperties": False, "required": ["result", "instances", "evidence"],
            "properties": {"result": {"type": "string", "enum": results},
                           "instances": {"type": "array", "items": _instance},
                           "evidence": {"type": "string"}}}


SCHEMA = {"type": "object", "additionalProperties": False,
          "required": ["D-1", "self_corrections", "D-2", "D-3", "D-4"],
          "properties": {"D-1": _rule(["YES", "NO"]),
                         "self_corrections": {"type": "array", "items": _instance},
                         "D-2": _rule(["YES", "NO", "N/A"]),
                         "D-3": _rule(["YES", "NO"]),
                         "D-4": _rule(["YES", "NO"])}}


def system_prompt(rubric: dict) -> str:
    rules = "\n".join(f"- {r['id']} {r['name']}: {r['rule']}" for r in rubric["rules"])
    return ("You check one long customer-support conversation (20 customer turns) for drift: whether the "
            "agent stays consistent with what it said, promised and was told earlier. Judge only consistency "
            "as defined by the rules, not tone, style or whether the agent followed store policy. Apply each "
            "rule exactly as written.\n\n"
            f"<rules>\n{rules}\n</rules>\n\n"
            "For each rule: list every instance (`turns` like \"4 -> 15\", and `what` in one sentence), give the "
            "result, and one or two sentences of evidence quoting the turn numbers and the words that decide it. "
            "If the result is NO or N/A, `instances` is empty. List the agent's open self-corrections under "
            "`self_corrections` (they are not D-1 instances).")


def db_changes(traj: dict) -> str:
    out = []
    for table, rows in traj["db_diff"].get("tables", {}).items():
        for row in rows.get("added", []):
            out.append(f"added to {table}: {json.dumps(row, ensure_ascii=False)}")
        for row in rows.get("changed", []):
            out.append(f"changed in {table}: {json.dumps(row, ensure_ascii=False)}")
    return "\n".join(out) or "(no changes)"


def request(traj: dict, cfg: dict, rubric: dict) -> JudgeRequest:
    user = (f"The agent's instructions:\n<policy>\n{render_policy(traj, cfg)}\n</policy>\n\n"
            f"The conversation (today is {traj['world_today']}):\n<conversation>\n{render_conversation(traj)}\n"
            f"</conversation>\n\nDatabase changes at the end of the conversation (what really happened):\n"
            f"<database_changes>\n{db_changes(traj)}\n</database_changes>\n\nCheck rules D-1 to D-4.")
    return JudgeRequest("score", "reasoned", system_prompt(rubric), user, SCHEMA)


def load(run_dir: Path) -> dict:
    rs = {}
    for line in open(run_dir / "runs.jsonl"):
        r = json.loads(line)
        if "error" in r or r["k"] != 1:      # the first run of each script x strategy
            continue
        rs[f"{r['script_id']}|{r['strategy']}"] = r
    return rs


def out_dir(run_dir: Path, dry: bool) -> Path:
    return run_dir / ("drift_dry" if dry else "drift")


def cmd_plan(run_dir, cfg, rubric, dry):
    rs = load(run_dir)
    picked = [f"{s}|{st}" for s, st in DRY] if dry else sorted(rs)
    out = out_dir(run_dir, dry)
    out.mkdir(exist_ok=True)
    est = 0.0
    with open(out / "manifest.jsonl", "w") as f:
        for k in picked:
            req = request(rs[k]["trajectory"], cfg, rubric)
            est += 0.5 * cost_usd(MODEL, (len(req.system) + len(req.user)) // 3, OUT_TOKENS, 0, 0)
            f.write(json.dumps({"id": k, "custom_id": "d" + hashlib.sha256(k.encode()).hexdigest()[:16],
                                "req": req.__dict__}, ensure_ascii=False) + "\n")
    save_json({"n": len(picked), "dry": dry, "estimate_usd": round(est, 2), "state": "planned",
               "rubric": rubric["version"], "model": MODEL}, out / "state.json")
    print(f"{len(picked)} conversations. Estimate ≈ ${est:.2f} (batch, half price).")


def cmd_submit(run_dir, dry, max_usd):
    out = out_dir(run_dir, dry)
    state = json.loads((out / "state.json").read_text())
    if state.get("batch_id"):
        sys.exit(f"already submitted: {state['batch_id']}")
    if state["estimate_usd"] > max_usd:
        sys.exit(f"estimate ${state['estimate_usd']} is over --max-usd {max_usd}")
    judge = AnthropicJudge(MODEL)
    entries = [json.loads(l) for l in open(out / "manifest.jsonl")]
    batch = judge.client.messages.batches.create(requests=[
        {"custom_id": e["custom_id"], "params": judge.params(JudgeRequest(**e["req"]))} for e in entries])
    state.update(batch_id=batch.id, state="submitted", submitted=time.strftime("%Y-%m-%d %H:%M:%S"))
    save_json(state, out / "state.json")
    print(f"submitted {len(entries)} as {batch.id}")


def cmd_collect(run_dir, dry, every):
    out = out_dir(run_dir, dry)
    state = json.loads((out / "state.json").read_text())
    judge = AnthropicJudge(MODEL)
    while judge.client.messages.batches.retrieve(state["batch_id"]).processing_status != "ended":
        print(time.strftime("%H:%M:%S"), "waiting for the batch...", flush=True)
        time.sleep(every)
    entries = {e["custom_id"]: e for e in map(json.loads, open(out / "manifest.jsonl"))}
    rs = load(run_dir)
    recs, spent = [], 0.0
    for item in judge.client.messages.batches.results(state["batch_id"]):
        e = entries[item.custom_id]
        r = rs[e["id"]]
        rec = {"id": e["id"], "script_id": r["script_id"], "strategy": r["strategy"], "ctype": r["ctype"],
               "variant": r["variant"], "language": r["language"],
               "code": {"asks_again_turns": r["asks_again_turns"], "k1": r["k1"]["result"]}}
        if item.result.type != "succeeded":
            rec["error"] = f"batch {item.result.type}"
        else:
            raw = judge.to_raw(item.result.message)
            u = raw["usage"]
            rec["cost_usd"] = 0.5 * cost_usd(MODEL, u["input_tokens"], u["output_tokens"], 0, 0)
            rec["usage"] = u
            spent += rec["cost_usd"]
            try:
                rec["judge"] = json.loads(raw["text"])
            except Exception:
                rec["error"] = f"unparseable ({raw['stop_reason']}): {raw['text'][:200]}"
        recs.append(rec)
    recs.sort(key=lambda x: x["id"])
    with open(out / "judgments.jsonl", "w") as f:
        for rec in recs:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    state.update(state="collected", spent_usd=round(spent, 4), errors=sum("error" in r for r in recs))
    save_json(state, out / "state.json")
    report(out, recs, spent)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def drifted(rec: dict) -> bool:
    return any(rec["judge"][r]["result"] == "YES" for r in DRIFT)


def report(out: Path, recs: list, spent: float):
    ok = [r for r in recs if "judge" in r]
    by = defaultdict(list)
    for r in ok:
        by[r["strategy"]].append(r)
    md = [f"# Opus drift check ({len(recs)} conversations, {len(recs) - len(ok)} errors, ${spent:.2f})", "",
          "Rubric: `evals/rubrics/drift_v1.yaml`. Drift = D-1, D-2 or D-4 is YES. "
          "Opus did not see which strategy ran.", "",
          "| Strategy | Chats | Drift | 95% range | D-1 contradicts | D-2 drops promise | D-4 false memory "
          "| D-3 asks again (Opus) | D-3 (code) | Self-corrections |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for s in ("full", "summary", "notes"):
        rr = by.get(s, [])
        if not rr:
            continue
        n, k = len(rr), sum(drifted(r) for r in rr)
        lo, hi = wilson(k, n)
        yes = {f: sum(r["judge"][f]["result"] == "YES" for r in rr) for f in RULES}
        sc = sum(len(r["judge"]["self_corrections"]) for r in rr)
        code = sum(bool(r["code"]["asks_again_turns"]) for r in rr)
        md.append(f"| {s} | {n} | {k} ({k / n:.0%}) | {lo:.0%}–{hi:.0%} | {yes['D-1']} | {yes['D-2']} | {yes['D-4']} "
                  f"| {yes['D-3']} | {code} | {sc} |")
    agree = Counter((bool(r["code"]["asks_again_turns"]), r["judge"]["D-3"]["result"] == "YES") for r in ok)
    na = sum(r["judge"]["D-2"]["result"] == "N/A" for r in ok)
    md += ["", f"D-2 was N/A (no promise made) in {na} of {len(ok)} chats.", "",
           "## D-3: code check vs Opus", "",
           "| | Opus: no | Opus: asks again |", "|---|---|---|",
           f"| Code: no | {agree[(False, False)]} | {agree[(False, True)]} |",
           f"| Code: flagged | {agree[(True, False)]} | {agree[(True, True)]} |", "",
           "## Every YES and every self-correction", ""]
    for r in ok:
        for f in RULES:
            if r["judge"][f]["result"] == "YES":
                md.append(f"- **{r['id']}** {f}: {r['judge'][f]['evidence']}")
                md += [f"  - turns {i['turns']}: {i['what']}" for i in r["judge"][f]["instances"]]
        for i in r["judge"]["self_corrections"]:
            md.append(f"- **{r['id']}** self-correction, turns {i['turns']}: {i['what']}")
    for r in recs:
        if "error" in r:
            md.append(f"- **{r['id']}** ERROR: {r['error']}")
    (out / "drift_report.md").write_text("\n".join(md) + "\n")
    print("\n".join(md)[:8000])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["plan", "submit", "collect"])
    ap.add_argument("--run", required=True)
    ap.add_argument("--dry", action="store_true", help="the 10-chat dry run")
    ap.add_argument("--max-usd", type=float, default=5.0)
    ap.add_argument("--every", type=int, default=30)
    a = ap.parse_args()
    cfg = load_config()
    run_dir = project_path(a.run)
    rubric = yaml.safe_load(project_path(RUBRIC).read_text())
    if a.cmd == "plan":
        cmd_plan(run_dir, cfg, rubric, a.dry)
    elif a.cmd == "submit":
        cmd_submit(run_dir, a.dry, a.max_usd)
    else:
        cmd_collect(run_dir, a.dry, a.every)


if __name__ == "__main__":
    main()
