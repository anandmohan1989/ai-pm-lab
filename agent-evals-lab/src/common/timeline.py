"""Print a trajectory as a readable timeline: who said what, which tools ran, what changed."""

import json


def _short(obj, n: int = 160) -> str:
    s = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)
    return s if len(s) <= n else s[: n - 1] + "…"


def format_timeline(traj: dict, width: int = 160) -> str:
    a = traj["agent"]
    lines = [f"Run {traj['run_id']}  task={traj.get('task_id') or '-'}  customer={traj['customer_id']}",
             f"Agent: {a['provider']}/{a['model']}  prompt={a['prompt_version']}  "
             f"world={traj['world_version']}", ""]
    for turn in traj["turns"]:
        lines.append(f"[turn {turn['turn']}] CUSTOMER: {_short(turn['user'], width)}")
        for s in turn["steps"]:
            if s["type"] == "llm":
                calls = ", ".join(s["tool_calls"]) or "reply"
                lines.append(f"   · model call {s['index']}: {s['input_tokens']} in / "
                             f"{s['output_tokens']} out tokens, {s['latency_ms']:.0f} ms -> {calls}")
            else:
                flag = "ERROR " if s["is_error"] else ""
                bad = " (args failed schema)" if not s["schema_valid"] else ""
                lines.append(f"   → {s['name']}({_short(s['args'], 80)}){bad}")
                lines.append(f"     ← {flag}{_short(s['result'], width - 8)}")
        lines.append(f"   AGENT: {_short(turn['reply'] or '', width * 2)}")
        lines.append("")
    d = traj["db_diff"]
    lines.append(f"DB changes: {d['n_changes']}")
    for table, ch in d["tables"].items():
        for row in ch["added"]:
            lines.append(f"   + {table}: {_short(row, width)}")
        for row in ch["changed"]:
            lines.append(f"   ~ {table} {row['id']}: {_short(row['fields'], width)}")
    t = traj["totals"]
    lines.append(f"Totals: {t['llm_calls']} model calls, {t['tool_calls']} tool calls, "
                 f"{t['input_tokens']:,} in / {t['output_tokens']:,} out tokens, "
                 f"${t['cost_usd']:.5f}, {t['latency_ms'] / 1000:.1f} s")
    return "\n".join(lines)
