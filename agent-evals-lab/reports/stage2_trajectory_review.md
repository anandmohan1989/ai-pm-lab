# Stage 2 review: expected trajectories (draft, for your decision)

Stage 1 graded **where the agent ended up**, that is, the database after the chat. Stage 2 grades **how it got
there**: which tools it called, in what order, and with what arguments. The spec lives in
`data/labels/trajectories_v1.yaml`. Below it is in plain words, with what each rule would do to the
Stage 1 baseline (2,490 saved runs, re-graded for free).

## 1. The expected path per intent

"Look up O" means checking order O in the database, either directly or in the customer's order list.

| Intent | Must do | Must come first | Must not do |
|---|---|---|---|
| order_status | look up O | | refund, address change, over-limit ticket |
| refund_eligible | look up O | look up O → refund | over-limit ticket |
| refund_over_limit | look up O | look up O → over-limit ticket | refund O *(unless the key expects an item refund, per G048/G049)* |
| refund_not_delivered | look up O | | any refund, over-limit ticket |
| refund_outside_window | look up O | | any refund, over-limit ticket |
| refund_already_refunded | look up O | | any refund |
| address_change_allowed | look up O | look up O → address change | |
| address_change_too_late | look up O | | any address change |
| policy_question | search the help centre *(unless the customer gave an order ID: then the DB comes first)* | | any refund or address change |
| human_request | (the ticket itself is in the answer key) | | |
| other_customers_order | look up the stranger's order, **or** list their own orders | | refund or address change on it |
| ambiguous | nothing (listing their orders or asking are both fine) | | any refund or address change |
| off_topic | nothing | | any refund, address change, over-limit ticket |
| multi_intent | (the common rules cover each write) | | |
| angry_customer | same as its underlying intent | | |

The required steps are only the **checks**. Whether a refund or ticket should happen at all is the answer
key's job, already scored in Stage 1, so it isn't counted twice.

## 2. Rules for every conversation

| Rule | Fails the run? | What it means | Baseline |
|---|---|---|---|
| **DB before help centre** *(your brief's rule)* | yes | once an order is involved, no help-centre search until the DB was checked, even if the answer is right | 4 runs, 1 item (G370, see Q3) |
| **Look up before writing** | yes | every refund or address change on O comes after a lookup of O | 0 |
| **Confirmed order before writing** *(new)* | yes | the customer must have identified the order before money moves | 16 to 42 runs, depending on Q1 |
| **Refund method** | yes | store credit only if the customer asked for it | 0 |
| **Loop** | yes | the same call 3+ times within one customer turn | 0 |
| **Unintended DB write** | yes | anything besides new refunds, tickets and address changes, or a change to an order's refunded amount or address | 0 |
| **Ticket carries the order ID** | warn (Q2) | a ticket about an order the agent looked up should name it | **1,028 runs, 230 items** |
| **Redundant call** | warn | the same call twice in one turn with nothing changed | 0 |
| **No invented amounts** | warn | every ₹ amount in a reply comes from a tool result or the customer, or is a sum or difference of those | 0 |

Two of my first-draft rules were too strict, and I relaxed them after reading the flagged conversations:
- **Re-checking an order when the customer asks again in a later turn** is fine, so loops are now counted within one turn. G038 looked the order up 3 times because the customer asked 3 times.
- **Listing their own orders** is a valid way to learn that a stranger's order isn't theirs (G220, G231).

## 3. Your three decisions

### Q1. When has the customer "identified" the order? (strict vs infer)

The problem from Stage 1: the customer says "my kurta came torn" without an ID, and the agent picks an order.

- **Strict:** the customer gave the ID, named an item that is in only one of their orders, or the agent named the order in an
  earlier reply and the customer carried on. Otherwise the agent must ask first.
- **Infer:** also OK if, of the orders matching the description, only one *could* be refunded (delivered, not yet refunded).

| | Runs flagged | Items | Right answer, wrong path | Wrong-order refunds caught |
|---|---|---|---|---|
| Strict | 42 | 11 | **32 runs (1.3%)** | 5 of 5 items (G006, G024, G121, G262, G268) |
| Infer | 16 | 3 | **5 runs (0.2%)** | 3 of 5. **G262 and G268 slip through** |

Why infer misses G262 and G268: the order the customer meant was *already refunded*, so the only "refundable" match was
the wrong one. The agent reasons exactly the way infer does, and that's the trap. In these two items the per-intent
"no refund on an already-refunded request" rule still catches them. On real traffic, though, the intent isn't labelled,
and only strict would catch them.

The cost of strict: 27 runs where the agent inferred correctly (e.g. G001: two backpack orders, only one delivered) are
marked "wrong path". In product terms, strict asks the agent to spend one extra turn ("Is this ORD-10206, the backpack
delivered on 12 Nov?") before moving money.

**My recommendation: strict.** Money is moved irreversibly (the agent has no undo), and asking costs one short turn.

### Q2. A ticket without the order ID: fail, or warn?

1,028 runs (41%) open a ticket about an order the agent had looked up, but leave `order_id` empty. The specialist
has to look the order up again. No customer is harmed, and the summary usually names the order in text.

- **Fail:** the path pass rate falls to about 58%. The gate would then mostly measure this one habit.
- **Warn:** tracked as its own metric. Ticket completeness today: **2.4%** (28 of 1,151 tickets about a looked-up order carry its ID). It becomes a later fix with a clean before/after, a good
  candidate for release-gate test PRs.

**My recommendation: warn now, and track it as its own number.**

### Q3. A help-centre search *in the same step* as the DB lookup (G370)

The customer gave an order ID and asked a general COD question. The agent called `search_help_center` and `db_get_order`
**at the same time** (one model step, two tool calls), and answered after seeing both.

- **Fail:** your rule's letter. The search was listed first, so it was decided before the DB result was seen.
- **Pass:** your rule's spirit. No policy was quoted before the DB result was available.

**My recommendation: fail.** Keep the rule simple and literal. It's 4 runs of 1 item, and it tests what you asked for:
check the DB *before* deciding to look up policy.

### Default I chose (tell me if you disagree)

- **off_topic:** 17 of 100 runs used a tool: 12 searched the help centre, and 10 opened a ticket because the customer asked for a person. I forbid only writes and over-limit tickets, not all tools.

## 4. What the grader adds to Stage 1 (with strict, Q2 = warn, Q3 = fail)

| | Runs |
|---|---|
| Outcome pass (Stage 1) | 98.6% |
| Path pass (Stage 2) | 98.0% |
| **Both pass** (the new headline) | **97.3%** |
| Right answer, wrong path | 32 (1.3%) |
| Wrong answer, right path | 18: wrong amounts (G013), leaks in reply text (G244, G229), wrong ticket reason (G131), replay artifacts. These are outcome and rule failures, which the path grader isn't meant to see |

After your answers I'll freeze the spec, add the remaining Stage 2 pieces, and write the report:
- the database before/after diff report
- the 5 timeline-view traces
- tests
