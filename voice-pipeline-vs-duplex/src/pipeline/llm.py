"""LLM stage: streams reply text, runs the order-status tool, splits sentences for TTS."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Callable, Iterator

ORDER_TOOL = {
    "name": "get_order_status",
    "description": "Look up the current status of a customer's order by its order number.",
    "input_schema": {
        "type": "object",
        "properties": {"order_id": {"type": "string", "description": "Order number, digits only, e.g. 1234"}},
        "required": ["order_id"],
        "additionalProperties": False,
    },
    "strict": True,
}

_SENT_END = re.compile(r"(.+?[.!?…])(\s+)", re.S)


def split_sentences(buf: str, max_chars: int = 160) -> tuple[list[str], str]:
    """Pull complete sentences off the front of `buf`; return (sentences, remainder).

    Speaking sentence-by-sentence is what lets TTS start before the LLM finishes.
    """
    out = []
    while True:
        m = _SENT_END.match(buf)
        if not m:
            break
        out.append(m.group(1).strip())
        buf = buf[m.end():]
    if len(buf) > max_chars and "," in buf:  # very long clause: cut at the last comma
        cut = buf.rfind(",") + 1
        out.append(buf[:cut].strip())
        buf = buf[cut:].lstrip()
    return out, buf


def lookup_order(orders_file: Path, order_id: str) -> dict:
    orders = json.loads(orders_file.read_text())
    oid = re.sub(r"\D", "", str(order_id))
    return {"order_id": oid, **orders[oid]} if oid in orders else {"order_id": oid, "error": "order not found"}


class AnthropicLLM:
    def __init__(self, cfg: dict, system: str, orders_file: Path):
        import anthropic
        self.anthropic = anthropic
        if cfg.get("force_ipv4", True):
            # Some networks advertise IPv6 but can't route it: Python then waits ~5 s for the
            # IPv6 connect to time out before trying IPv4 (curl races both, so it looks fine).
            # Binding to 0.0.0.0 makes every connection IPv4. Measured 2026-12-12: 5.7 s -> 0.6 s.
            import httpx2
            self.client = anthropic.Anthropic(http_client=anthropic.DefaultHttpxClient(
                transport=httpx2.HTTPTransport(local_address="0.0.0.0")))
        else:
            self.client = anthropic.Anthropic()
        self.cfg, self.system, self.orders_file = cfg, system, orders_file

    def stream(self, messages: list[dict], cancelled: Callable[[], bool],
               on_event: Callable[..., None], tool_msgs: list | None = None) -> Iterator[str]:
        """Yield reply text. Tool-use rounds are appended to `tool_msgs` so the caller can
        keep them in history (otherwise the model later thinks it invented the results)."""
        msgs = list(messages)
        for _round in range(3):  # at most 2 tool rounds
            try:
                with self.client.messages.stream(
                    model=self.cfg["model"],
                    max_tokens=self.cfg["max_tokens"],
                    system=self.system,
                    tools=[ORDER_TOOL],
                    thinking={"type": "disabled"},
                    output_config={"effort": self.cfg.get("effort", "low")},
                    messages=msgs,
                ) as stream:
                    for event in stream:
                        if cancelled():
                            return
                        if event.type == "content_block_delta" and event.delta.type == "text_delta":
                            yield event.delta.text
                    msg = stream.get_final_message()
            except self.anthropic.APIConnectionError as e:
                on_event("llm_error", kind="connection", detail=str(e)[:200])
                yield "Sorry, I'm having trouble connecting right now."
                return
            except self.anthropic.RateLimitError as e:
                on_event("llm_error", kind="rate_limit", detail=str(e)[:200])
                yield "Sorry, one moment please."
                return
            except self.anthropic.APIStatusError as e:
                on_event("llm_error", kind=f"status_{e.status_code}", detail=str(e)[:200])
                yield "Sorry, something went wrong."
                return

            on_event("llm_usage", input_tokens=msg.usage.input_tokens, output_tokens=msg.usage.output_tokens)
            if msg.stop_reason != "tool_use":
                return
            msgs.append({"role": "assistant", "content": msg.content})
            results = []
            for block in msg.content:
                if block.type == "tool_use":
                    res = lookup_order(self.orders_file, block.input.get("order_id", ""))
                    on_event("tool_call", name=block.name, input=block.input, result=res)
                    results.append({"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(res)})
            msgs.append({"role": "user", "content": results})
            if tool_msgs is not None:
                tool_msgs += msgs[-2:]


class FakeLLM:
    """No-cost stand-in with a fixed 0.35 s "time to first token", for testing the plumbing."""

    def __init__(self, *_a, **_k):
        pass

    def stream(self, messages, cancelled, on_event, tool_msgs=None):
        last = messages[-1]["content"]
        time.sleep(0.35)
        reply = f"Okay. You said: {last} This is a test reply from the fake model, so nothing was billed."
        for word in reply.split(" "):
            if cancelled():
                return
            yield word + " "
            time.sleep(0.01)


def make_llm(cfg: dict, orders_file: Path):
    llm_cfg = cfg["pipeline"]["llm"]
    system = cfg["personas"][llm_cfg.get("persona", "default")]
    if llm_cfg["provider"] == "fake":
        return FakeLLM()
    if llm_cfg["provider"] == "anthropic":
        return AnthropicLLM(llm_cfg, system, orders_file)
    raise ValueError(f"unknown llm provider {llm_cfg['provider']}")
