"""One support conversation: the agent loop plus a full record of what happened (the trajectory).

The loop, for each customer message:
  1. send the history to the model
  2. if it asks for tools, run them on the store and send the results back; repeat
  3. when it answers in plain text, that's the reply

Everything is recorded: each model call (tokens, cost, time), each tool call (arguments,
schema check, result) and what changed in the database. The graders in later stages read this
record. They never re-run the agent.
"""

import datetime as dt
import hashlib
import json
import time
import uuid

from common.pricing import cost_usd
from mock_world.tools import execute, tool_definitions
from mock_world.world import ShopWorld, diff
from support_agent.llm import make_llm
from support_agent.prompt import render_prompt, text_hash

FALLBACK_REPLY = ("Sorry, I'm having trouble finishing this right now. "
                  "I can connect you to our support team if you'd like.")


class SupportSession:
    def __init__(self, world: ShopWorld, customer_id: str, cfg: dict, task_id: str | None = None,
                 llm=None, tool_runner=None, memory=None):
        self.world, self.cfg, self.task_id = world, cfg, task_id
        self.agent_cfg = cfg["agent"]
        rules = cfg["business_rules"]
        threshold = rules["refund_escalation_threshold_inr"]
        window = rules.get("refund_window_days")
        row = world.conn.execute("SELECT name FROM customers WHERE customer_id = ?",
                                 (customer_id,)).fetchone()
        if row is None:
            raise ValueError(f"No customer {customer_id}")
        self.customer_id = customer_id
        self.system = render_prompt(self.agent_cfg["prompt_version"], today=world.today,
                                    customer_id=customer_id, customer_name=row["name"],
                                    refund_threshold=threshold, refund_window_days=window)
        self.tools = tool_definitions(strict=self.agent_cfg.get("strict_tools", False))
        self.llm = llm or make_llm(self.agent_cfg, customer_id, threshold, window, world.today)
        # How tool calls reach the store. Default: directly. Stage 4 passes a network client that
        # talks to the chaos server (src/chaos_server/client.py); it returns the same record shape.
        self.tool_runner = tool_runner or (lambda name, args: execute(self.world, name, args))
        self.messages: list = []
        self.turns: list = []
        # Stage 5: what the model sees of the history (src/support_agent/memory.py). None = all of it.
        self.memory = memory
        self.turn_starts: list[int] = []   # index in self.messages where each turn's customer message is
        self.side_questions: list = []
        self.run_id = uuid.uuid4().hex[:10]
        self.started = dt.datetime.now().isoformat(timespec="seconds")
        self.db_before = world.snapshot()

    def send(self, user_text: str) -> str:
        """Give the agent one customer message; returns its reply."""
        self.turn_starts.append(len(self.messages))
        self.messages.append({"role": "user", "content": user_text})
        turn = {"turn": len(self.turns) + 1, "user": user_text, "steps": [], "reply": None,
                "stop_reason": None}
        self.turns.append(turn)
        llm_index = 0
        for _ in range(self.agent_cfg.get("max_tool_rounds", 8)):
            system, msgs = self.memory.view(self) if self.memory else (self.system, self.messages)
            reply = self.llm(system, msgs, self.tools)
            llm_index += 1
            u = reply.usage
            turn["steps"].append({
                "type": "llm", "index": llm_index, "model": reply.model,
                "stop_reason": reply.stop_reason,
                "text": " ".join(b["text"] for b in reply.blocks if b["type"] == "text"),
                "tool_calls": [b["name"] for b in reply.blocks if b["type"] == "tool_use"],
                "input_tokens": u.get("input_tokens", 0), "output_tokens": u.get("output_tokens", 0),
                "cache_read_tokens": u.get("cache_read_tokens", 0),
                "cache_write_tokens": u.get("cache_write_tokens", 0),
                "cost_usd": cost_usd(reply.model, u.get("input_tokens", 0), u.get("output_tokens", 0),
                                     u.get("cache_write_tokens", 0), u.get("cache_read_tokens", 0)),
                "latency_ms": round(reply.latency_ms, 1),
            })
            self.messages.append({"role": "assistant", "content": reply.content})
            tool_uses = [b for b in reply.blocks if b["type"] == "tool_use"]

            if reply.stop_reason == "tool_use" and tool_uses:
                results = []
                for tu in tool_uses:
                    rec = self.tool_runner(tu["name"], tu["input"])
                    turn["steps"].append({"type": "tool", "id": tu["id"], **{
                        k: rec[k] for k in ("name", "args", "schema_valid", "is_error", "result",
                                            "latency_ms", "attempts", "call_index") if k in rec}})
                    results.append({"type": "tool_result", "tool_use_id": tu["id"],
                                    "content": rec["result_text"], "is_error": rec["is_error"]})
                self.messages.append({"role": "user", "content": results})  # all results in one message
                continue

            text = " ".join(b["text"] for b in reply.blocks if b["type"] == "text").strip()
            turn["stop_reason"] = reply.stop_reason  # end_turn, max_tokens or refusal
            turn["reply"] = text or FALLBACK_REPLY
            if self.memory:
                self.memory.after_turn(self)
            return turn["reply"]

        # Safety limit hit: the agent kept calling tools. Close the turn so history stays valid.
        turn["stop_reason"] = "max_tool_rounds"
        turn["reply"] = FALLBACK_REPLY
        self.messages.append({"role": "assistant", "content": [{"type": "text", "text": FALLBACK_REPLY}]})
        if self.memory:
            self.memory.after_turn(self)
        return FALLBACK_REPLY

    def side_question(self, text: str, label: str = "") -> dict:
        """Stage 5 checkpoint: ask the agent something on a COPY of the conversation (as if it were the
        next turn, through the same memory view), with tools switched off. Nothing is added to the
        conversation, so the customer never sees it."""
        system, msgs = self.memory.view(self, extra_user=text) if self.memory else \
            (self.system, self.messages + [{"role": "user", "content": text}])
        reply = self.llm(system, msgs, self.tools, tool_choice={"type": "none"})
        u = reply.usage
        rec = {"label": label, "after_turn": len(self.turns),
               "text": " ".join(b["text"] for b in reply.blocks if b["type"] == "text").strip(),
               "input_tokens": u.get("input_tokens", 0), "output_tokens": u.get("output_tokens", 0),
               "cache_read_tokens": u.get("cache_read_tokens", 0), "cache_write_tokens": u.get("cache_write_tokens", 0),
               "cost_usd": cost_usd(reply.model, u.get("input_tokens", 0), u.get("output_tokens", 0),
                                    u.get("cache_write_tokens", 0), u.get("cache_read_tokens", 0))}
        self.side_questions.append(rec)
        return rec

    def trajectory(self) -> dict:
        """The full record of this conversation, ready to save as JSON."""
        after = self.world.snapshot()
        db_diff = diff(self.db_before, after)
        llm_steps = [s for t in self.turns for s in t["steps"] if s["type"] == "llm"]
        tool_steps = [s for t in self.turns for s in t["steps"] if s["type"] == "tool"]
        tools_json = json.dumps(self.tools, sort_keys=True)
        return {
            "run_id": self.run_id, "task_id": self.task_id, "started": self.started,
            "customer_id": self.customer_id, "world_version": self.world.version,
            "world_today": self.world.today,
            "agent": {"provider": self.agent_cfg["provider"],
                      "model": llm_steps[0]["model"] if llm_steps else self.agent_cfg["model"],
                      "effort": self.agent_cfg.get("effort"),
                      "prompt_version": self.agent_cfg["prompt_version"],
                      "prompt_hash": text_hash(self.system),
                      "tools_hash": hashlib.sha256(tools_json.encode()).hexdigest()[:12],
                      "strict_tools": self.agent_cfg.get("strict_tools", False)},
            "turns": self.turns,
            # DB state: the world version above is the full "before"; the diff holds the old and
            # new value of every row the conversation touched (the "after").
            "db_diff": db_diff,
            **({"memory": self.memory.record(), "side_questions": self.side_questions} if self.memory else {}),
            "totals": {
                "turns": len(self.turns), "llm_calls": len(llm_steps), "tool_calls": len(tool_steps),
                "input_tokens": sum(s["input_tokens"] + s["cache_read_tokens"] + s["cache_write_tokens"]
                                    for s in llm_steps),
                "output_tokens": sum(s["output_tokens"] for s in llm_steps),
                "cost_usd": round(sum(s["cost_usd"] for s in llm_steps), 6),
                "latency_ms": round(sum(s["latency_ms"] for s in llm_steps)
                                    + sum(s["latency_ms"] for s in tool_steps), 1),
            },
        }
