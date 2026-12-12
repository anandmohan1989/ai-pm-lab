"""Step 3, piece 3: read a trace as a timeline.

The trace file keeps everything raw. This script decides what to SHOW:
one block per turn, every search with its results, every tool call with
its output, and the time and cost of each step.

Run with:  uv run python -m scout.show_trace                      # newest trace
           uv run python -m scout.show_trace traces/<file>.jsonl  # a specific one
           uv run python -m scout.show_trace --full               # don't shorten long text
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from scout.tracer import TRACES_DIR

WIDTH = 160  # long text is cut to this many characters, unless --full


def short(text, full: bool) -> str:
    text = " ".join(str(text).split())  # put multi-line text on one line
    return text if full or len(text) <= WIDTH else text[:WIDTH] + " …"


def load_events(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def show_block(block: dict, full: bool, queries: Counter) -> list[str]:
    """Turn one content block from a model response into display lines.

    Block types we don't recognise are still listed (type + keys), so nothing
    disappears from view just because this script doesn't know about it yet.
    """
    kind = block.get("type", "?")

    if kind == "thinking":
        # Opus 5.5 hides its thinking by default: the block exists, the text is empty.
        text = block.get("thinking") or ""
        return [f"    · thinking: {short(text, full) if text else '(hidden)'}"]

    if kind == "redacted_thinking":
        return ["    · thinking: (redacted)"]

    if kind == "text":
        return [f"    · text: {short(block.get('text', ''), full)}"]

    if kind == "server_tool_use":  # a tool Anthropic runs: web_search, or code_execution for filtering
        tool_input = block.get("input") or {}
        if "query" in tool_input:
            query = tool_input["query"]
            queries[query] += 1
            repeat = f"   ⚠ repeat #{queries[query]}" if queries[query] > 1 else ""
            # `caller` is set when the model's own code ran this search, not the model directly.
            via = "  (run by code)" if block.get("caller") else ""
            return [f'    🔎 {block.get("name")}: "{query}"{via}{repeat}']
        code = tool_input.get("code") or tool_input.get("command") or json.dumps(tool_input, ensure_ascii=False)
        return [f"    ⚙ {block.get('name')}: {short(code, full)}"]

    if kind == "web_search_tool_result":
        content = block.get("content")
        if isinstance(content, dict):  # an error object instead of a list of results
            return [f"      ✗ search failed: {content.get('error_code')}"]
        lines = [f"      → {len(content or [])} results"]
        for result in content or []:
            age = f"  ({result['page_age']})" if result.get("page_age") else ""
            lines.append(f"        - {result.get('title', '?')}{age}")
            lines.append(f"          {result.get('url', '?')}")
        return lines

    if kind.endswith("code_execution_tool_result"):  # what the filtering code printed
        content = block.get("content") or {}
        code = content.get("return_code")
        stderr = (content.get("stderr") or "").strip()
        if content.get("error_code"):  # the sandbox itself failed
            return [f"      ✗ code execution failed: {content['error_code']}"]
        if code not in (0, None) and stderr:
            # A Python traceback ends with the actual error; the rest is the call stack.
            error = short(stderr, full) if full else stderr.splitlines()[-1]
            return [f"      ✗ code crashed (exit {code}): {error}"]
        if content.get("stdout"):
            return [f"      → {short(content['stdout'], full)}"]
        if content.get("encrypted_stdout"):
            # Anthropic encrypts what the code printed: the model can read it, you can't.
            return [f"      → ok (exit {code}), output encrypted"]
        return [f"      → ok (exit {code}), no output"]

    if kind == "tool_use":  # one of YOUR tools; its output is in the tool_call event that follows
        return [f"    🛠 {block.get('name')} {json.dumps(block.get('input'), ensure_ascii=False)}"]

    return [f"    · {kind} (keys: {', '.join(block)})"]


def show(path: Path, full: bool) -> None:
    events = load_events(path)
    queries = Counter()  # every search query seen, to spot repeats
    usage_searches = 0   # what the API billed, to compare with the queries we could see

    print(f"trace: {path}\n")
    for e in events:
        at = f"{e.get('elapsed_s', 0):>7.1f}s"
        event = e.get("event")

        if event == "run_start":
            print(f"{at}  RUN START  {e.get('prompt_version')}  model={e.get('model')}  "
                  f"today={e.get('today')}  n={e.get('n_requested')}")
            print(f"           user: {short(e.get('user_message', ''), full)}")

        elif event == "model_call":
            usage_searches += e.get("web_searches", 0)
            print(f"\n{at}  TURN {e.get('turn')}  stop={e.get('stop_reason')}  {e.get('duration_s')}s  "
                  f"in={e.get('input_tokens', 0):,} out={e.get('output_tokens', 0):,}  "
                  f"searches={e.get('web_searches', 0)}  ${e.get('cost_usd', 0):.3f}")
            for block in e.get("content", []):
                for line in show_block(block, full, queries):
                    print(line)

        elif event == "tool_call":
            status = "ERROR" if e.get("is_error") else "ok"
            print(f"{at}  TOOL {e.get('tool')} {json.dumps(e.get('input'), ensure_ascii=False)}  "
                  f"{status}  {e.get('duration_ms')}ms")
            print(f"           → {short(e.get('output', ''), full)}")

        elif event == "run_end":
            print(f"\n{at}  RUN END  turns={e.get('turns')}  in={e.get('input_tokens', 0):,} "
                  f"out={e.get('output_tokens', 0):,}  searches={e.get('web_searches', 0)}  "
                  f"topics={e.get('n_topics')}  ${e.get('cost_usd', 0):.3f}")

        elif event == "run_error":
            print(f"\n{at}  RUN ERROR at turn {e.get('turn')}: {e.get('error_type')}: {e.get('error')}  "
                  f"(spent ${e.get('cost_usd', 0):.3f})")

        else:  # an event type this script doesn't know: show it raw rather than hide it
            extra = {k: v for k, v in e.items() if k not in ("seq", "ts", "elapsed_s", "run_id", "event")}
            print(f"{at}  {event}  {short(json.dumps(extra, ensure_ascii=False), full)}")

    # A short summary of the searches, since that's where most of the cost and the mystery is.
    if queries or usage_searches:
        print(f"\nsearches billed: {usage_searches}  |  queries visible: {sum(queries.values())} "
              f"({len(queries)} unique)")
        for query, count in queries.most_common():
            if count > 1:
                print(f'  {count}× "{query}"')


def newest_trace() -> Path:
    traces = sorted(TRACES_DIR.glob("*.jsonl"))  # names start with a timestamp, so last = newest
    if not traces:
        raise SystemExit(f"No traces in {TRACES_DIR}. Run the agent first.")
    return traces[-1]


def main():
    parser = argparse.ArgumentParser(description="Show a trace file as a readable timeline.")
    parser.add_argument("path", nargs="?", type=Path, help="trace file (default: the newest one)")
    parser.add_argument("--full", action="store_true", help="show long text in full")
    args = parser.parse_args()
    show(args.path or newest_trace(), args.full)


if __name__ == "__main__":
    main()
