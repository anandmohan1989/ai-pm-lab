"""Cost of a model call in US$. Prices per million tokens, checked 2026-12-13.

Claude Haiku 5.5 has two rate cards: prompts up to 100K tokens are cheaper than longer ones.
"""

# model: (input, output, cache read) US$ per million tokens
PRICES = {
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "scripted-v1": (0.0, 0.0, 0.0),  # the free rule-based fake
    "scripted-judge": (0.0, 0.0, 0.0),  # the free fake judge used in tests
    # Gemini (Stage 3 judges), paid tier, checked 2026-12-16 on Google's pricing page.
    # Cache-read price is not listed for these, so cached tokens are charged at the input price
    # (an over-estimate). Gemini bills thinking tokens as output.
    "gemini-4-carbon": (4.00, 20.00, 4.00),
    "gemini-4-hydrogen": (1.50, 7.50, 1.50),
}
HAIKU_LONG_PROMPT = (0.50, 2.50, 0.05)  # Haiku 5.5 when the prompt is over 100K tokens
CACHE_WRITE_MULTIPLIER = 1.25            # 5-minute cache writes cost 1.25x input


def cost_usd(model: str, input_tokens: int, output_tokens: int,
             cache_write_tokens: int = 0, cache_read_tokens: int = 0) -> float:
    """input_tokens = uncached input only (the API reports cache writes/reads separately).
    Output tokens include thinking tokens: they are billed as output."""
    # Unknown model: use Opus prices, so cost is over- rather than under-estimated.
    price_in, price_out, price_cache = PRICES.get(model, PRICES["claude-opus-5-5"])
    prompt = input_tokens + cache_write_tokens + cache_read_tokens
    if model == "claude-haiku-5-5" and prompt > 100_000:
        price_in, price_out, price_cache = HAIKU_LONG_PROMPT
    return (input_tokens * price_in + cache_write_tokens * price_in * CACHE_WRITE_MULTIPLIER
            + cache_read_tokens * price_cache + output_tokens * price_out) / 1_000_000
