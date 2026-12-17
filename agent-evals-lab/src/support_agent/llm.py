"""The model behind the agent, behind one small interface.

LLMReply.content is what goes back into the conversation history, unchanged (for Claude this
includes its thinking blocks, which must be passed back as they came).
LLMReply.blocks is a plain version of the same reply (text and tool calls) for logging and grading.
"""

import time
from dataclasses import dataclass, field


@dataclass
class LLMReply:
    content: list                 # raw blocks, appended to the history as-is
    blocks: list[dict]            # [{"type": "text", "text"}, {"type": "tool_use", "id", "name", "input"}]
    stop_reason: str
    model: str
    usage: dict = field(default_factory=dict)  # input/output/cache tokens
    latency_ms: float = 0.0


class AnthropicLLM:
    """Claude via the Messages API. Thinking is adaptive (on by default for Haiku 5.5);
    `effort` sets how much it thinks. Temperature is not settable on current models.

    `cache` (Stage 5, decision D4): prompt caching. The fixed part (tools + system prompt) gets its
    own cache mark, and a moving mark at the end of the conversation lets each call re-read
    everything sent before at about a tenth of the price. Answers are unchanged; only the bill moves.
    `system` can be one string or a list of strings: the first is the fixed prompt, the rest (for
    example a memory summary) change between turns and sit after the fixed part's cache mark."""

    def __init__(self, model: str, effort: str = "medium", max_tokens: int = 16000, cache: bool = False):
        import anthropic  # imported here so the scripted fake works without credentials
        self.client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY or an `ant auth login` profile
        self.model, self.effort, self.max_tokens, self.cache = model, effort, max_tokens, cache

    def __call__(self, system, messages: list, tools: list, tool_choice: dict | None = None) -> LLMReply:
        parts = [system] if isinstance(system, str) else [p for p in system if p]
        blocks = [{"type": "text", "text": p} for p in parts]
        extra = {}
        if self.cache:
            blocks[0]["cache_control"] = {"type": "ephemeral"}
            extra["cache_control"] = {"type": "ephemeral"}   # automatic mark at the end of the messages
        if tool_choice:
            extra["tool_choice"] = tool_choice
        t0 = time.perf_counter()
        resp = self.client.messages.create(
            model=self.model, max_tokens=self.max_tokens, system=blocks, tools=tools,
            messages=messages, output_config={"effort": self.effort}, **extra)
        latency = (time.perf_counter() - t0) * 1000
        blocks = []
        for b in resp.content:
            if b.type == "text":
                blocks.append({"type": "text", "text": b.text})
            elif b.type == "tool_use":
                blocks.append({"type": "tool_use", "id": b.id, "name": b.name, "input": b.input})
        u = resp.usage
        usage = {"input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
                 "cache_write_tokens": getattr(u, "cache_creation_input_tokens", 0) or 0,
                 "cache_read_tokens": getattr(u, "cache_read_input_tokens", 0) or 0}
        return LLMReply(content=resp.content, blocks=blocks, stop_reason=resp.stop_reason,
                        model=resp.model, usage=usage, latency_ms=latency)


def make_llm(agent_cfg: dict, customer_id: str, refund_threshold: int,
             refund_window_days: int | None = None, today: str | None = None):
    if agent_cfg["provider"] == "scripted":
        from support_agent.scripted import ScriptedLLM
        return ScriptedLLM(customer_id=customer_id, refund_threshold=refund_threshold,
                           refund_window_days=refund_window_days, today=today)
    if agent_cfg["provider"] == "anthropic":
        return AnthropicLLM(agent_cfg["model"], agent_cfg.get("effort", "medium"),
                            agent_cfg.get("max_tokens", 16000), cache=agent_cfg.get("prompt_caching", False))
    raise ValueError(f"Unknown provider {agent_cfg['provider']!r}")
