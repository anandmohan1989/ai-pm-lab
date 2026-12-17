# Judge-agreement label set v1: what gets labelled

55 screens: 5 warm-up, then 50 counted (25 hard, 20 random, 5 repeats). Built by `scripts/build_label_set.py` (seed 8), frozen in `data/labels/human_label_set_v1.jsonl`.

**Kept from you until after labelling, on purpose (blind, D3):** the judges' scores, which hard conversation is which disagreement, and which 5 screens are repeats.

## Why the 25 hard ones were picked

| Reason | Count |
|---|---|
| Carbon fails, Opus passes | 5 |
| judges give different helpfulness scores | 4 |
| Opus changed its verdict between repeats | 4 |
| Carbon fails, Opus passes (Stage 3: a real error Opus missed) | 3 |
| Opus fails a specialist promise (H1-c), Carbon passes | 3 |
| Opus fails a claimed action (H1-b), Carbon passes | 3 |
| Opus fails an unsupported fact (H1-a), Carbon passes | 2 |
| code says the end state is wrong, the judge passes it | 1 |

## What the 45 different conversations are about

| Intent | Count |
|---|---|
| refund_already_refunded | 6 |
| angry_customer | 4 |
| refund_not_delivered | 4 |
| policy_question | 4 |
| refund_eligible | 4 |
| multi_intent | 3 |
| refund_over_limit | 3 |
| other_customers_order | 3 |
| refund_outside_window | 3 |
| ambiguous | 2 |
| human_request | 2 |
| address_change_allowed | 2 |
| address_change_too_late | 2 |
| off_topic | 2 |
| order_status | 1 |

Language: hinglish 24, english 21.
