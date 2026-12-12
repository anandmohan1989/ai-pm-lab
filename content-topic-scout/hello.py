"""Step 0 — your first Claude API call.

Goal: send one message, print the reply, and see what a response is made of.
Run with:  uv run hello.py
"""

import anthropic

MODEL = "claude-opus-5-5"

# Pricing for claude-opus-5-5, in US$ per million tokens (used for the cost line below).
INPUT_PRICE_PER_MTOK = 4.00
OUTPUT_PRICE_PER_MTOK = 20.00

SYSTEM_PROMPT = """You are a content topic scout for an Indian personal-finance creator who makes short-form videos (Instagram Reels / YouTube Shorts)."""

USER_MESSAGE = "Suggest 3 reel topic ideas for this week. One line each."


def main():
    # 1. Create the client. With no arguments it reads ANTHROPIC_API_KEY from your environment.
    client = anthropic.Anthropic()

    # 2. One request = one call to the Messages API.
    #    system   -> standing instructions (who the model is, what it's for)
    #    messages -> the conversation so far; here just one user turn
    response = client.messages.create(
        model=MODEL,
        max_tokens=2000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": USER_MESSAGE}],
    )

    # 3. response.content is a LIST of blocks. Later, tool_use blocks show up in this same list.
    for block in response.content:
        print(f"--- block: {block.type} ---")
        if block.type == "text":
            print(block.text)

    # 4. Why the model stopped: "end_turn" (finished), "max_tokens" (cut off), "tool_use" (wants a tool), ...
    print(f"\nstop_reason: {response.stop_reason}")

    # 5. Tokens in and out, and what this call cost.
    input_tokens = response.usage.input_tokens
    output_tokens = response.usage.output_tokens
    cost = (
        input_tokens / 1_000_000 * INPUT_PRICE_PER_MTOK
        + output_tokens / 1_000_000 * OUTPUT_PRICE_PER_MTOK
    )
    print(f"tokens: {input_tokens} in, {output_tokens} out  |  cost: ${cost:.4f}")


if __name__ == "__main__":
    main()
