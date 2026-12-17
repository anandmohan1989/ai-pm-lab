from common.pricing import cost_usd


def test_haiku_cost():
    # 50K in x $0.10/M + 10K out x $0.50/M = $0.005 + $0.005
    assert abs(cost_usd("claude-haiku-5-5", 50_000, 10_000) - 0.01) < 1e-9


def test_haiku_long_prompt_rate_card():
    assert abs(cost_usd("claude-haiku-5-5", 200_000, 0) - 0.10) < 1e-9  # $0.50/M above 100K


def test_unknown_model_priced_as_opus():
    assert cost_usd("mystery-model", 1_000_000, 0) == 4.00
