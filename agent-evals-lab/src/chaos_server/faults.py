"""Which fault (if any) hits one attempt of one tool call.

The dice are seeded by (conversation seed, call number, attempt number), so:
- a rerun of the same conversation gets the same faults;
- the naive and the resilient agent get the same dice roll for the same call and attempt.
Fault mix and rates approved 2026-12-16 (reports/stage4_plan.md, D2).
"""

import random
from dataclasses import dataclass, field

WRITE_TOOLS = {"refund_order", "update_address", "escalate_to_human"}
FAULTS = ("server_error", "rate_limit", "timeout", "garbled", "lost_reply")


@dataclass
class ChaosConfig:
    rate: float = 0.0                       # chance that one attempt fails
    seed: str = "0"
    mix: dict = field(default_factory=lambda: {"server_error": 0.30, "rate_limit": 0.25, "timeout": 0.20,
                                                "garbled": 0.15, "lost_reply": 0.10})
    slow_rate: float = 0.10                 # slow but fine; not a failure
    slow_s: float = 1.5
    timeout_s: float = 2.0                  # the client gives up waiting after this
    retry_after_s: tuple = (1, 3)           # 429 says "try again in N seconds", N in this range
    outage_tools: tuple = ()                # these tools fail on every attempt ("full outage")

    @classmethod
    def from_cfg(cls, chaos_cfg: dict, rate: float, seed: str, outage: bool = False) -> "ChaosConfig":
        return cls(rate=rate, seed=seed, mix=dict(chaos_cfg["mix"]), slow_rate=chaos_cfg["slow_rate"],
                   slow_s=chaos_cfg["slow_s"], timeout_s=chaos_cfg["timeout_s"],
                   retry_after_s=tuple(chaos_cfg["retry_after_s"]),
                   outage_tools=tuple(chaos_cfg["outage_tools"]) if outage else ())


def decide(cfg: ChaosConfig, tool: str, call_index: int, attempt: int) -> dict:
    """{"fault": name or None, "slow": bool, "retry_after": seconds or None}"""
    if tool in cfg.outage_tools:
        return {"fault": "outage", "slow": False, "retry_after": None}
    rng = random.Random(f"{cfg.seed}|{call_index}|{attempt}")
    fail, pick, slow, wait = rng.random(), rng.random(), rng.random(), rng.randint(*cfg.retry_after_s)
    if fail < cfg.rate:
        acc, fault = 0.0, FAULTS[-1]
        for name in FAULTS:
            acc += cfg.mix.get(name, 0)
            if pick < acc:
                fault = name
                break
        if fault == "lost_reply" and tool not in WRITE_TOOLS:
            fault = "timeout"  # a look-up can't "succeed silently"; it just times out
        return {"fault": fault, "slow": False, "retry_after": wait if fault == "rate_limit" else None}
    return {"fault": None, "slow": slow < cfg.slow_rate, "retry_after": None}
