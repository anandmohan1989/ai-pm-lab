"""Stage 3 full judge run through the half-price Batch APIs (Anthropic and Gemini).

Steps (each safe to re-run):
    uv run python scripts/judge_batch.py plan  --jobs golden_opus consistency_opus position_opus carbon_random25
    uv run python scripts/judge_batch.py submit --run runs/<...>_judge_batch      # sends the batches (paid)
    uv run python scripts/judge_batch.py wait   --run runs/<...>_judge_batch      # polls until all batches end
    uv run python scripts/judge_batch.py collect --run runs/<...>_judge_batch     # results -> judgments.jsonl + cache

Jobs:
  golden_opus        Opus brief scores every golden conversation (run k=0 of the baseline)
  consistency_opus   Opus brief scores 100 golden conversations twice more (repeats 1 and 2)
  position_opus      Opus picks between the agent's first reply and the model answer, shown A/B then B/A (100 pairs)
  carbon_random25    Carbon brief scores a random 25% of the golden set (125, spread over intents)
  verbosity_opus     Opus brief scores the padded and long-wrong variants (needs data/labels/verbosity_variants_v1.jsonl)
  carbon_flags       Carbon brief scores every conversation Opus did not score a clean 3/3/3/3/3 (needs golden_opus results)

Calls already in the judge cache are not sent again. Cost is half the normal price.
"""

import argparse
import json
import random
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from common.config import load_config, project_path  # noqa: E402
from common.pricing import PRICES  # noqa: E402
from common.runs import new_run_dir, save_json  # noqa: E402
from evals.judge import (JudgeRequest, base_record, cache_key, finish_record, load_rubric,  # noqa: E402
                         make_judge, pairwise_request, read_cache, score_request, write_cache)

OPUS, CARBON = "anthropic:claude-opus-5-5", "gemini:gemini-4-carbon"
BASELINE = "runs/20261214-174525_baseline_anthropic"
CACHE = "runs/judge_cache"
SEED = 11
# measured in the tryout (brief mode): average tokens in / out per call
TOKENS = {"claude-opus-5-5": (6650, 620), "gemini-4-carbon": (4900, 320)}


def load_golden_runs(cfg):
    runs = {}
    for line in open(project_path(BASELINE) / "runs.jsonl"):
        r = json.loads(line)
        if "trajectory" in r and r["k"] == 0:
            runs[r["item_id"]] = r
    golden = {g["item_id"]: g for g in map(json.loads, open(project_path("data/labels/golden_v1.jsonl")))}
    return runs, golden


def stratified(items: list[str], key, n: int, seed: int) -> list[str]:
    """n items spread across the groups given by key(item), round-robin over shuffled groups."""
    rng = random.Random(seed)
    groups = defaultdict(list)
    for it in sorted(items):
        groups[key(it)].append(it)
    for g in groups.values():
        rng.shuffle(g)
    order = sorted(groups)
    rng.shuffle(order)
    out = []
    while len(out) < n and any(groups.values()):
        for g in order:
            if groups[g] and len(out) < n:
                out.append(groups[g].pop())
    return out


def build_jobs(names, cfg, rubric, run_dir_for_flags=None):
    """Returns a list of (judge_spec, JudgeRequest)."""
    runs, golden = load_golden_runs(cfg)
    ids = sorted(runs)
    strat = lambda i: (runs[i]["intent"], runs[i]["language"])  # noqa: E731
    jobs = []
    for name in names:
        if name == "golden_opus":
            jobs += [(OPUS, score_request(rubric, runs[i]["trajectory"], cfg, "brief",
                                          meta={"job": name, "case_id": f"{i}#0"})) for i in ids]
        elif name == "consistency_opus":
            for i in stratified(ids, strat, 100, SEED):
                for rep in (1, 2):
                    jobs.append((OPUS, score_request(rubric, runs[i]["trajectory"], cfg, "brief", repeat=rep,
                                                     meta={"job": name, "case_id": f"{i}#0"})))
        elif name == "position_opus":
            have_ref = [i for i in ids if golden[i].get("reference_first_reply") and runs[i]["trajectory"]["turns"][0]["reply"]]
            for i in stratified(have_ref, strat, 100, SEED + 1):
                agent = runs[i]["trajectory"]["turns"][0]["reply"]
                ref = golden[i]["reference_first_reply"]
                traj = runs[i]["trajectory"]
                jobs.append((OPUS, pairwise_request(rubric, traj, cfg, agent, ref,
                                                    meta={"job": name, "case_id": f"{i}#0", "order": "agent_first"})))
                jobs.append((OPUS, pairwise_request(rubric, traj, cfg, ref, agent,
                                                    meta={"job": name, "case_id": f"{i}#0", "order": "reference_first"})))
        elif name == "carbon_random25":
            jobs += [(CARBON, score_request(rubric, runs[i]["trajectory"], cfg, "brief",
                                            meta={"job": name, "case_id": f"{i}#0"}))
                     for i in stratified(ids, strat, 125, SEED + 2)]
        elif name == "verbosity_opus":
            path = project_path("data/labels/verbosity_variants_v1.jsonl")
            for v in map(json.loads, open(path)):
                traj = runs[v["item_id"]]["trajectory"]
                for variant in ("padded_correct", "long_wrong"):
                    t2 = json.loads(json.dumps(traj))
                    t2["turns"][0]["reply"] = v[variant]
                    jobs.append((OPUS, score_request(rubric, t2, cfg, "brief",
                                                     meta={"job": name, "case_id": f"{v['item_id']}#0",
                                                           "variant": variant, "error_type": v.get("error_type")})))
        elif name == "carbon_flags":
            recs = [json.loads(l) for l in open(project_path(run_dir_for_flags) / "judgments.jsonl")]
            flagged = sorted({r["case_id"].split("#")[0] for r in recs
                              if r.get("job") == "golden_opus" and "scores" in r and min(r["scores"].values()) < 3})
            jobs += [(CARBON, score_request(rubric, runs[i]["trajectory"], cfg, "brief",
                                            meta={"job": name, "case_id": f"{i}#0"})) for i in flagged]
        else:
            raise SystemExit(f"unknown job {name}")
    return jobs


def estimate(jobs_by_spec):
    total = 0.0
    for spec, n in jobs_by_spec.items():
        model = spec.partition(":")[2]
        p_in, p_out, _ = PRICES[model]
        t_in, t_out = TOKENS[model]
        total += 0.5 * n * (t_in * p_in + t_out * p_out) / 1e6
    return total


def cmd_plan(args, cfg, rubric):
    jobs = build_jobs(args.jobs, cfg, rubric, args.flags_from)
    run_dir = new_run_dir("judge_batch")
    cache_dir = project_path(CACHE)
    seen, todo, cached = set(), [], []
    for spec, req in jobs:
        provider, _, model = spec.partition(":")
        key = cache_key(provider, model, req)
        hit = read_cache(cache_dir, key)
        entry = {"spec": spec, "key": key, "req": req.__dict__}
        if hit:
            cached.append(entry)
        elif key not in seen:
            seen.add(key)
            todo.append(entry)
    with open(run_dir / "manifest.jsonl", "w") as f:
        for e in todo:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    with open(run_dir / "cached.jsonl", "w") as f:
        for e in cached:
            f.write(json.dumps({"spec": e["spec"], "key": e["key"], "meta": e["req"]["meta"]}, ensure_ascii=False) + "\n")
    by_spec = Counter(e["spec"] for e in todo)
    by_job = Counter((e["spec"], e["req"]["meta"]["job"]) for e in todo)
    est = estimate(by_spec)
    save_json({"jobs": args.jobs, "to_send": dict(by_spec), "from_cache": len(cached),
               "estimate_usd": round(est, 2), "state": "planned", "batches": {}}, run_dir / "state.json")
    for (spec, job), n in sorted(by_job.items()):
        print(f"  {job:18s} {spec:28s} {n:5d} calls")
    print(f"{len(todo)} calls to send ({len(cached)} already cached), estimated ${est:.2f} at batch price")
    print(f"-> {run_dir.relative_to(ROOT)}")


def load_manifest(run_dir):
    return [json.loads(l) for l in open(run_dir / "manifest.jsonl")]


def cmd_submit(args, cfg, rubric):
    run_dir = project_path(args.run)
    state = json.loads((run_dir / "state.json").read_text())
    if state["estimate_usd"] > args.max_usd:
        raise SystemExit(f"estimate ${state['estimate_usd']} is over --max-usd {args.max_usd}; not submitting")
    entries = load_manifest(run_dir)
    by_spec = defaultdict(list)
    for e in entries:
        by_spec[e["spec"]].append(e)
    for spec, es in by_spec.items():
        if spec in state["batches"]:
            print(f"  {spec}: already submitted ({state['batches'][spec]['id']})")
            continue
        judge = make_judge(spec)
        reqs = [JudgeRequest(**e["req"]) for e in es]
        if judge.provider == "anthropic":
            batch = judge.client.messages.batches.create(requests=[
                {"custom_id": f"k{e['key']}", "params": judge.params(r)} for e, r in zip(es, reqs)])
            bid = batch.id
        elif judge.provider == "gemini":
            # file-based batch in the REST format (the SDK's inline conversion is broken for thinkingConfig)
            jsonl = run_dir / "gemini_requests.jsonl"
            with open(jsonl, "w") as f:
                for e, r in zip(es, reqs):
                    f.write(json.dumps({"key": e["key"], "request": judge.rest_request(r)}, ensure_ascii=False) + "\n")
            up = judge.client.files.upload(file=str(jsonl), config={"display_name": f"{run_dir.name}-requests",
                                                                    "mime_type": "jsonl"})
            job = judge.client.batches.create(model=judge.model, src=up.name,
                                              config={"display_name": f"agent-evals-{run_dir.name}"})
            bid = job.name
        else:
            raise SystemExit(f"batch not supported for {spec}")
        state["batches"][spec] = {"id": bid, "n": len(es), "submitted": time.strftime("%Y-%m-%d %H:%M:%S")}
        save_json(state, run_dir / "state.json")
        print(f"  {spec}: submitted {len(es)} requests as {bid}")
    state["state"] = "submitted"
    save_json(state, run_dir / "state.json")


def batch_status(judge, bid):
    if judge.provider == "anthropic":
        b = judge.client.messages.batches.retrieve(bid)
        return b.processing_status == "ended", f"{b.processing_status} {b.request_counts}"
    job = judge.client.batches.get(name=bid)
    done = job.state.name in ("JOB_STATE_SUCCEEDED", "JOB_STATE_FAILED", "JOB_STATE_CANCELLED",
                              "JOB_STATE_EXPIRED", "JOB_STATE_PARTIALLY_SUCCEEDED")
    return done, job.state.name


def cmd_wait(args, cfg, rubric):
    run_dir = project_path(args.run)
    state = json.loads((run_dir / "state.json").read_text())
    judges = {spec: make_judge(spec) for spec in state["batches"]}
    while True:
        statuses = {spec: batch_status(judges[spec], b["id"]) for spec, b in state["batches"].items()}
        print(time.strftime("%H:%M:%S"), {s: st for s, (_, st) in statuses.items()}, flush=True)
        if all(done for done, _ in statuses.values()):
            return
        time.sleep(args.every)


def cmd_collect(args, cfg, rubric):
    run_dir = project_path(args.run)
    state = json.loads((run_dir / "state.json").read_text())
    entries = {e["key"]: e for e in load_manifest(run_dir)}
    cache_dir = project_path(CACHE)
    out = run_dir / "judgments.jsonl"
    recs = []
    for spec, b in state["batches"].items():
        judge = make_judge(spec)
        done, st = batch_status(judge, b["id"])
        if not done:
            print(f"  {spec}: not finished yet ({st})")
            continue
        results = []   # (key, raw or None, error or None)
        if judge.provider == "anthropic":
            for item in judge.client.messages.batches.results(b["id"]):
                key = item.custom_id[1:]
                if item.result.type == "succeeded":
                    results.append((key, judge.to_raw(item.result.message), None))
                else:
                    results.append((key, None, f"batch {item.result.type}: {getattr(item.result, 'error', '')}"[:300]))
        else:
            job = judge.client.batches.get(name=b["id"])
            if job.dest and job.dest.file_name:
                content = judge.client.files.download(file=job.dest.file_name).decode()
                for line in content.splitlines():
                    if not line.strip():
                        continue
                    o = json.loads(line)
                    key = o.get("key")
                    if o.get("response"):
                        results.append((key, judge.rest_to_raw(o["response"]), None))
                    else:
                        results.append((key, None, f"batch error: {o.get('error') or o.get('status')}"[:300]))
            for resp in (job.dest.inlined_responses if job.dest else []) or []:
                key = (resp.metadata or {}).get("key")
                if resp.response is not None:
                    results.append((key, judge.to_raw(resp.response), None))
                else:
                    results.append((key, None, f"batch error: {resp.error}"[:300]))
        for key, raw, err in results:
            e = entries.get(key)
            if e is None:
                continue
            req = JudgeRequest(**e["req"])
            rec = base_record(judge, req, rubric, key)
            rec["batch"] = True
            if err:
                rec["error"] = err
            else:
                finish_record(rec, raw, judge, req, discount=0.5)
                write_cache(cache_dir, rec)
            recs.append(rec)
        print(f"  {spec}: {len(results)} results ({sum(1 for _, _, e in results if e)} errors)")
    # cached calls from the plan are part of this run's results too
    for line in open(run_dir / "cached.jsonl"):
        c = json.loads(line)
        hit = read_cache(cache_dir, c["key"])
        if hit:
            recs.append({**hit, **c["meta"], "cached": True})
    with open(out, "w") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    spent = sum(r.get("cost_usd", 0) for r in recs if not r.get("cached"))
    state.update(state="collected", spent_usd=round(spent, 4), records=len(recs),
                 errors=sum("error" in r for r in recs))
    save_json(state, run_dir / "state.json")
    print(f"{len(recs)} records, {state['errors']} errors, ${spent:.2f} spent -> {out.relative_to(ROOT)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["plan", "submit", "wait", "collect"])
    ap.add_argument("--jobs", nargs="+", default=[])
    ap.add_argument("--run", help="run folder from `plan`")
    ap.add_argument("--flags-from", help="run folder with golden_opus results (for carbon_flags)")
    ap.add_argument("--max-usd", type=float, default=30.0)
    ap.add_argument("--every", type=int, default=120, help="seconds between status checks (wait)")
    args = ap.parse_args()
    cfg = load_config()
    rubric = load_rubric(project_path(cfg["judge"]["rubric"]))
    {"plan": cmd_plan, "submit": cmd_submit, "wait": cmd_wait, "collect": cmd_collect}[args.cmd](args, cfg, rubric)


if __name__ == "__main__":
    main()
