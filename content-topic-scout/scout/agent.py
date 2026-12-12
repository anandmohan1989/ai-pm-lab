"""Step 2, piece 3: the agent loop.  (Step 3, piece 2: now traced.)

The baseline made ONE call. The agent makes calls in a loop:
the model asks for a tool, your code runs it and sends the result back,
and this repeats until the model says it's done.

Every step is also written to traces/<timestamp>_<run_id>.jsonl as it happens.

Run with:  uv run python -m scout.agent
           uv run python -m scout.agent --n 3
"""

import argparse
import datetime as dt
import time
import uuid

import anthropic

from scout.baseline import print_report, save_run
from scout.memory import DB_FILE, save_topics
from scout.pricing import cache_tokens, cost_usd
from scout.schema import ScoutReport
from scout.tools import TOOLS, run_tool
from scout.tracer import Tracer

MODEL = "claude-sonnet-5-5"  # [Step 7] was claude-opus-5-5: Sonnet costs half. Evals decide if it's good enough.
PROMPT_VERSION = "agent-v5"  # v2 (Step 4): get_past_topics tool + "Using memory" rules
# v3 (Step 7): research focus moved from RBI/FD rates to what the creator rates up (senior-only)
# v4 (Step 7): says upfront that web_search in code returns a JSON string (no wasted first search)
# v5 (Step 7): title rule in schema.py: "12 words at most, count them" (was "under 12 words")
MAX_TURNS = 10  # safety limit: an agent that loops forever is an agent that spends forever

SYSTEM_PROMPT = """You are a content topic scout for an Indian personal-finance creator who makes
short-form videos (Instagram Reels and YouTube Shorts, 30-60 seconds).

Audience: Indians aged 60-80, mostly retirees, in tier 1 and tier 2 cities. They know what
a SIP and an EMI are, but not the details. Use rupees, lakh and crore, never dollars.

A good topic:
- is ONE specific idea that fits in a 30-60 second reel, not a whole subject
- has a clear payoff: the viewer learns, avoids or saves something
- is timely when possible: deadlines, rule changes for seniors and pensioners, budget news,
  seasonal money events
- stays compliant: no stock or fund tips, no "buy X", no guaranteed returns

How to research:
1. Call get_finance_calendar first to see the dates that matter this month.
2. Call get_past_topics to see what you have already suggested and how the creator rated it.
3. Use web_search to find this week's real news that affects your audience. Focus on what is
   made for or aimed at senior citizens: pension rules and pensioner news, senior-citizen tax
   rules, schemes only seniors can use (like SCSS), and scams targeting senior citizens.
   Don't spend searches on RBI rate decisions or general FD rates: this audience doesn't
   track them.
   Inside code_execution, web_search returns a JSON string, not a list. Parse it first:
   results = json.loads(await web_search({"query": q})). Each result has fields like
   title, url, page_age and content; a failed search gives an item with type 'error'.
   You have only 10 searches, so never repeat a search just to check its format.
   Verify any calendar date marked 'check' before you rely on it.
4. Only put URLs in `sources` that came from your search results. Never invent a URL.
5. Mark a topic 'breaking' or 'this_week' only if a source backs it up.

Using memory:
- Don't suggest an idea that was already suggested in the last 30 days, even in different
  words, unless something new has happened (fresh news, a changed rule, a new deadline).
  If you do revisit one, say in `why_now` what is new since last time.
- Ratings show what kind of idea this creator likes. 'up' and 'made' are good examples to
  learn from; a 'down' reason tells you what to avoid. The audience described above still
  comes first: a liked idea written for a different audience shows the type of idea they
  like, not a change of audience.
- In `notes`, list which past topics you deliberately avoided or revisited, and why."""


def build_user_message(today: dt.date, n: int) -> str:
    return f"Today is {today:%A, %d %B %Y}. Research this week and suggest {n} reel topic ideas."


def scout_agent(n: int = 5, today: dt.date | None = None, db_file=DB_FILE) -> dict:
    # [Step 5] db_file: which memory the agent reads. Evals pass a throwaway copy.
    today = today or dt.date.today()
    client = anthropic.Anthropic()

    # [Step 3] The run_id is now made at the START, so the trace file and the run file share it.
    run_id = uuid.uuid4().hex[:8]
    tracer = Tracer(run_id)
    user_message = build_user_message(today, n)

    # [Step 3] Record exactly what the agent was given. When you change the prompt later,
    # old traces still show the prompt that produced them.
    tracer.log("run_start", kind="agent", prompt_version=PROMPT_VERSION, model=MODEL,
               today=today, n_requested=n, max_turns=MAX_TURNS,
               system=SYSTEM_PROMPT, user_message=user_message, tools=TOOLS)

    # The conversation so far. It grows on every turn: that's the agent's short-term memory.
    messages = [{"role": "user", "content": user_message}]

    total_in = total_out = total_searches = 0
    total_cw = total_cr = 0  # [Step 7, caching] tokens written to / read from the cache
    tool_calls = []  # a short summary for the run file; the trace has the full detail

    try:
        for turn in range(1, MAX_TURNS + 1):
            started = time.perf_counter()
            response = client.beta.messages.parse(
                model=MODEL,
                max_tokens=16000,
                system=SYSTEM_PROMPT,
                tools=TOOLS,
                messages=messages,
                output_format=ScoutReport,  # applies to the FINAL answer; tool calls happen before it
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
            duration_s = time.perf_counter() - started

            # Add up usage across turns. Every turn re-sends the whole conversation, so input grows.
            turn_in = response.usage.input_tokens
            turn_out = response.usage.output_tokens
            server_tools = getattr(response.usage, "server_tool_use", None)
            searches = (getattr(server_tools, "web_search_requests", 0) or 0) if server_tools else 0
            turn_cw, turn_cr = cache_tokens(response.usage)
            total_in += turn_in
            total_cw += turn_cw
            total_cr += turn_cr
            total_out += turn_out
            total_searches += searches

            # [Step 3] Record the WHOLE response: every search query, every result (URL, title,
            # page age), every code_execution filter, every bit of text. This is the line
            # you'll dig through to find out where "5.50%" came from.
            tracer.log("model_call", turn=turn, stop_reason=response.stop_reason,
                       model_used=response.model, duration_s=round(duration_s, 2),
                       input_tokens=turn_in, output_tokens=turn_out, web_searches=searches,
                       cache_write_tokens=turn_cw, cache_read_tokens=turn_cr,
                       cost_usd=round(cost_usd(response.model, turn_in, turn_out, searches, turn_cw, turn_cr), 5),
                       usage=response.usage, content=response.content)

            # Live progress in the terminal (the trace has the detail).
            for block in response.content:
                if block.type == "server_tool_use":
                    print(f"turn {turn}: [server] {block.name} {block.input}")
                    tool_calls.append({"turn": turn, "tool": block.name, "input": block.input})
            print(f"turn {turn}: stop_reason={response.stop_reason}  {duration_s:.1f}s  "
                  f"tokens in={turn_in} out={turn_out} cache write={turn_cw} read={turn_cr}  searches={searches}")

            # ---- The heart of the agent: what to do next depends on stop_reason ----

            if response.stop_reason == "end_turn":
                break  # the model is done; its final answer is in this response

            if response.stop_reason == "pause_turn":
                # Web search ran for a long time on Anthropic's side and paused.
                # Send the conversation back unchanged and it picks up where it stopped.
                messages.append({"role": "assistant", "content": response.content})
                continue

            if response.stop_reason == "tool_use":
                # 1. Keep the model's turn (including its tool requests) in the conversation.
                messages.append({"role": "assistant", "content": response.content})

                # 2. Run every tool it asked for. Only YOUR tools appear as "tool_use";
                #    web search shows up as "server_tool_use" and has already run.
                tool_results = []
                for block in response.content:
                    if block.type != "tool_use":
                        continue
                    print(f"turn {turn}: {block.name} {block.input}")
                    tool_calls.append({"turn": turn, "tool": block.name, "input": block.input})

                    started = time.perf_counter()
                    try:
                        result, is_error = run_tool(block.name, block.input, today, db_file), False
                    except Exception as e:
                        # Tell the model the tool failed instead of crashing. It can try something else.
                        result, is_error = f"Error: {e}", True

                    # [Step 3] Record what went in AND what came out: the model only knows
                    # what this output told it.
                    tracer.log("tool_call", turn=turn, tool=block.name, tool_use_id=block.id,
                               input=block.input, output=result, is_error=is_error,
                               duration_ms=round((time.perf_counter() - started) * 1000, 1))

                    tool_result = {"type": "tool_result", "tool_use_id": block.id, "content": result}
                    if is_error:
                        tool_result["is_error"] = True
                    tool_results.append(tool_result)

                # 3. Send ALL results back in ONE user message, then loop for the model's next move.
                messages.append({"role": "user", "content": tool_results})
                continue

            if response.stop_reason == "refusal":
                raise RuntimeError(f"The model declined the request: {response.stop_details}")
            if response.stop_reason == "max_tokens":
                raise RuntimeError("A turn was cut off at max_tokens.")
            raise RuntimeError(f"Unexpected stop_reason: {response.stop_reason}")
        else:
            # The for-loop ran out of turns without a break.
            raise RuntimeError(f"Agent did not finish within {MAX_TURNS} turns.")

    except BaseException as e:
        # [Step 3] A failed run is exactly when you need the trace most. Record why, then
        # let the error carry on as before. BaseException (not Exception) also catches
        # Ctrl+C, so a run you stop by hand is recorded too.
        tracer.log("run_error", turn=turn, error_type=type(e).__name__, error=str(e),
                   input_tokens=total_in, output_tokens=total_out, web_searches=total_searches,
                   cost_usd=round(cost_usd(MODEL, total_in, total_out, total_searches, total_cw, total_cr), 5))
        raise

    report: ScoutReport = response.parsed_output
    total_cost = round(cost_usd(response.model, total_in, total_out, total_searches, total_cw, total_cr), 5)

    tracer.log("run_end", turns=turn, input_tokens=total_in, output_tokens=total_out,
               web_searches=total_searches, cache_write_tokens=total_cw, cache_read_tokens=total_cr,
               cost_usd=total_cost,
               n_topics=len(report.topics), report=report)

    return {
        "run_id": run_id,
        "created_at": dt.datetime.now().isoformat(timespec="seconds"),
        "kind": "agent",
        "prompt_version": PROMPT_VERSION,
        "model_requested": MODEL,
        "model_used": response.model,
        "today": today.isoformat(),
        "n_requested": n,
        "turns": turn,
        "tool_calls": tool_calls,
        "usage": {"input_tokens": total_in, "output_tokens": total_out, "web_searches": total_searches,
                  "cache_write_tokens": total_cw, "cache_read_tokens": total_cr},
        "cost_usd": total_cost,
        "trace_file": str(tracer.path),  # [Step 3] from a run file, jump straight to its trace
        "report": report.model_dump(),
    }


def main():
    parser = argparse.ArgumentParser(description="Agent topic scout: web search + finance calendar.")
    parser.add_argument("--n", type=int, default=5, help="number of topics")
    args = parser.parse_args()

    record = scout_agent(n=args.n)
    print_report(record)
    print(f"turns: {record['turns']}  |  web searches: {record['usage']['web_searches']}")
    print(f"saved: {save_run(record)}")
    print(f"trace: {record['trace_file']}")
    # [Step 4] Remember these topics for next time. This is done here in main(), not inside
    # scout_agent(), on purpose: the evals in Step 5 will call scout_agent() many times, and
    # those test runs must not fill your real memory with topics you never saw.
    print(f"memory: {save_topics(record)} new topics saved. Rate them: uv run python -m scout.feedback")


if __name__ == "__main__":
    main()
