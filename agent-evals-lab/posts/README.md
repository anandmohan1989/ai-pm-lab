# Agent evals for PMs

A five-part series written while building the [Agent Evals Lab](../README.md): one customer-support agent for a fictional Indian store, and the evals that decide whether it can ship. Each post explains one eval skill in plain words, shows the real numbers, and ends with a "What you learned" box.

| Part | Post | The one idea |
|---|---|---|
| 1 | [Your golden set is a product decision](01_golden_dataset_and_baseline.md) | which conversations you test, and what counts as right, are product calls; pass^k shows consistency that a single run hides |
| 2 | [The right answer can still be the wrong path](02_trajectory_grading.md) | grade how the agent got there: 27 lucky-guess refunds looked perfect on outcome alone |
| 3 | [The agent did the right thing and said the wrong thing](03_llm_as_a_judge.md) | an LLM judge with exact score rules finds 14% of conversations fail on words, after passing bias tests |
| 4 | [Break the store on purpose](04_tools_and_chaos.md) | well-formed tool calls aren't correct ones; a retry layer matters more than the model when systems fail |
| 5 | [Will it remember what I said 16 turns ago?](05_memory.md) | full history with prompt caching was both the most reliable and the cheapest memory design |

Where the work could go next (checking the judge against human labels, a CI release gate, red-teaming) is in the project README: [where it could go next](../README.md#where-it-could-go-next).
