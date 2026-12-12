"""Cost per call. Reused by the agent (Step 2), tracing (Step 3) and evals (Step 5)."""

# US$ per million tokens: (input, output, cache read).
PRICES = {
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),  # cache read: the usual 0.1x guess, not a checked price
}

# [Step 7, caching] Writing to the cache (5-minute kind) costs 1.25x the normal input price.
# Reading it back costs the cache-read price above: 5% of normal for Opus 5.5 and Sonnet 5.5.
CACHE_WRITE_MULTIPLIER = 1.25

# Web search is billed per search, on top of tokens: $10 per 1,000 searches.
WEB_SEARCH_PRICE = 0.01


def cost_usd(model: str, input_tokens: int, output_tokens: int, web_searches: int = 0,
             cache_write_tokens: int = 0, cache_read_tokens: int = 0) -> float:
    """input_tokens is only the UNCACHED input: the API reports cache writes and reads separately."""
    # A server-side fallback can answer with a model that isn't listed here.
    # Use Opus prices then, so the cost is overestimated rather than underestimated.
    input_price, output_price, cache_read_price = PRICES.get(model, PRICES["claude-opus-5-5"])
    return (
        input_tokens / 1_000_000 * input_price
        + cache_write_tokens / 1_000_000 * input_price * CACHE_WRITE_MULTIPLIER
        + cache_read_tokens / 1_000_000 * cache_read_price
        + output_tokens / 1_000_000 * output_price
        + web_searches * WEB_SEARCH_PRICE
    )


def cache_tokens(usage) -> tuple[int, int]:
    """(cache written, cache read) from a response's usage. 0 when caching isn't on."""
    return (getattr(usage, "cache_creation_input_tokens", 0) or 0,
            getattr(usage, "cache_read_input_tokens", 0) or 0)
