from evals.metrics import exact_match, normalise, pass_at_k, pass_hat_k


def test_exact_match_ignores_case_punctuation_and_spacing_only():
    assert normalise("Done!  Refund of ₹4,399 processed.") == "done refund of ₹4 399 processed"
    assert exact_match("done, refund processed", "Done! Refund processed.")
    assert not exact_match("Refund processed.", "Your refund is processed.")
    assert not exact_match("anything", None)


def test_pass_at_k_and_pass_hat_k_with_five_runs():
    # n == k: pass@5 = "any run passed", pass^5 = "every run passed"
    assert pass_at_k(5, 0, 5) == 0.0 and pass_hat_k(5, 0, 5) == 0.0
    assert pass_at_k(5, 3, 5) == 1.0 and pass_hat_k(5, 3, 5) == 0.0
    assert pass_at_k(5, 5, 5) == 1.0 and pass_hat_k(5, 5, 5) == 1.0


def test_pass_at_k_and_pass_hat_k_estimate_from_more_runs():
    # 10 runs, 9 passed: pass^1 is the plain pass rate, pass^5 falls faster than 0.9**5
    assert pass_hat_k(10, 9, 1) == 0.9
    assert round(pass_hat_k(10, 9, 5), 3) == 0.5      # C(9,5)/C(10,5) = 126/252
    assert pass_at_k(10, 1, 5) == 0.5                  # 1 - C(9,5)/C(10,5)
    assert pass_at_k(10, 9, 5) == 1.0
