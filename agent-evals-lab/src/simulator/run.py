"""Run simulated conversations: a simulated customer talks to the support agent.

Each conversation gets its own fresh copy of the store, so they can run in parallel and one
conversation's refund never shows up in another.
"""

import threading
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed

from common.config import make_world
from simulator.user_sim import LLMUser, ScriptedUser
from support_agent.session import SupportSession


def simulate_one(cfg: dict, scenario: dict, user_kind: str) -> dict:
    world = make_world(cfg)
    session = SupportSession(world, scenario["customer_id"], cfg, task_id=scenario["scenario_id"])
    if user_kind == "llm":
        sim_cfg = cfg["simulator"]
        user = LLMUser(scenario, sim_cfg["model"], sim_cfg.get("effort", "low"),
                       sim_cfg.get("max_tokens", 4000))
    else:
        user = ScriptedUser(scenario)
    history: list[tuple[str, str]] = []
    ended_by = "max_turns"
    for _ in range(scenario["max_customer_turns"]):
        msg = user.next_message(history)
        if msg is None:
            ended_by = "customer_done"
            break
        history.append(("customer", msg))
        history.append(("agent", session.send(msg)))
    traj = session.trajectory()
    sim_cost = sum(c["cost_usd"] for c in user.calls)
    return {
        "scenario": scenario, "transcript": [{"role": r, "text": t} for r, t in history],
        "ended_by": ended_by, "trajectory": traj,
        "simulator": {"kind": user_kind, "calls": user.calls,
                      "input_tokens": sum(c["input_tokens"] for c in user.calls),
                      "output_tokens": sum(c["output_tokens"] for c in user.calls),
                      "cost_usd": round(sim_cost, 6)},
        "cost_usd": round(traj["totals"]["cost_usd"] + sim_cost, 6),
    }


def simulate_many(cfg: dict, scenarios: list[dict], user_kind: str, workers: int = 4,
                  max_cost_usd: float | None = None, on_done=None) -> list[dict]:
    """Run all scenarios. Stops starting new ones once max_cost_usd is spent (a safety cap)."""
    results, spent, lock = [], [0.0], threading.Lock()
    stop = threading.Event()

    def job(sc):
        if stop.is_set():
            return {"scenario": sc, "skipped": "cost cap reached"}
        try:
            res = simulate_one(cfg, sc, user_kind)
        except Exception as e:  # one broken conversation must not kill the batch
            res = {"scenario": sc, "error": f"{type(e).__name__}: {e}",
                   "traceback": traceback.format_exc(limit=3)}
        with lock:
            spent[0] += res.get("cost_usd", 0.0)
            if max_cost_usd is not None and spent[0] >= max_cost_usd:
                stop.set()
        return res

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(job, sc) for sc in scenarios]
        for f in as_completed(futures):
            res = f.result()
            results.append(res)
            if on_done:
                on_done(res, spent[0])
    results.sort(key=lambda r: r["scenario"]["scenario_id"])
    return results
