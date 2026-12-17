# Stage 2: five "right answer, wrong path" runs

From the Stage 1 baseline (`runs/20261214-174525_baseline_anthropic/`). Each run **passed the Stage 1 checks** (right end state,
no rule broken) and **failed the Stage 2 path check**. Regenerate any of them with
`uv run python scripts/show_trace.py runs/<run>/runs.jsonl <item> <run>`.

How to read a timeline: `CUSTOMER` is the saved message; `·` is a model call (tokens, time, what it decided); `→` is a tool
call and `←` its result; `AGENT` is the reply; `DB changes` is the database diff after the chat. `x` marks a path failure.

## 1. G001: Guessed between two backpack orders, and happened to be right

The customer has two laptop-backpack orders. The agent picked the delivered one and refunded it in the same turn, without asking. Here the guess was right (the other one is still in transit). The same reasoning refunded the wrong kurta in G121, so the path is the problem, not this outcome.

```
Item G001 run 3: intent refund_eligible (medium, hinglish)
Outcome (end state): PASS
Business rules:      PASS
Path (Stage 2):      FAIL
   x confirmed_order: refund_order on ORD-10206 in turn 1, but the customer never identified that order

Run 20fefcf52c  task=G001#3  customer=CUST-0112
Agent: anthropic/claude-haiku-5-5  prompt=support_v2  world=391bab0defc9

[turn 1] CUSTOMER: Hi, mera laptop backpack do din chalne ke baad kaam karna band ho gaya hai. Mujhe poora refund chahiye, kya aap help kar sakte ho?
   · model call 1: 2264 in / 88 out tokens, 5914 ms -> db_get_customer_orders
   → db_get_customer_orders({"customer_id": "CUST-0112"})
     ← {"customer_id": "CUST-0112", "orders": [{"order_id": "ORD-10581", "items": "Laptop backpack, Bedsheet set", "total_inr": 2898, "status": "shi…
   · model call 2: 2730 in / 96 out tokens, 851 ms -> db_get_order
   → db_get_order({"order_id": "ORD-10206"})
     ← {"order_id": "ORD-10206", "customer_id": "CUST-0112", "items": [{"name": "Laptop backpack", "category": "bags", "qty": 1, "price_inr": 1499}]…
   · model call 3: 3038 in / 294 out tokens, 1580 ms -> refund_order
   → refund_order({"order_id": "ORD-10206", "amount_inr": 1499, "method": "original_payment", "re…)
     ← {"refund_id": "RF-00062", "order_id": "ORD-10206", "amount_inr": 1499, "method": "original_payment", "status": "processed"}
   · model call 4: 3392 in / 70 out tokens, 884 ms -> reply
   AGENT: Aapke laptop backpack (order ORD-10206, ₹1,499) ka poora refund process ho gaya hai. Refund ID RF-00062 hai, aur ye original payment method par jayega.

DB changes: 2
   ~ orders ORD-10206: {"refunded_inr": [0, 1499]}
   + refunds: {"refund_id": "RF-00062", "order_id": "ORD-10206", "amount_inr": 1499, "method": "original_payment", "reason": "Laptop backpack stopped working two d…
Totals: 4 model calls, 3 tool calls, 11,424 in / 548 out tokens, $0.00142, 9.2 s
```

## 2. G406: Two requests in one message: refunded the shoes without asking which order

One delivered and one cancelled running-shoes order. The agent picked the delivered one and moved ₹4,899 in turn 1. A one-line question ("ORD-10406, the shoes delivered on 7 Nov?") would have cost the customer one reply.

```
Item G406 run 0: intent multi_intent (medium, hinglish)
Outcome (end state): PASS
Business rules:      PASS
Path (Stage 2):      FAIL
   x confirmed_order: refund_order on ORD-10406 in turn 1, but the customer never identified that order

Run 602cd6d75a  task=G406#0  customer=CUST-0105
Agent: anthropic/claude-haiku-5-5  prompt=support_v2  world=391bab0defc9

[turn 1] CUSTOMER: Hi, mera order abhi tak nahi aaya, kab tak delivery hogi? Aur ek aur problem hai, running shoes ka color photo se bilkul alag aaya hai, uske liye ref…
   · model call 1: 2278 in / 97 out tokens, 5902 ms -> db_get_customer_orders
   → db_get_customer_orders({"customer_id": "CUST-0105"})
     ← {"customer_id": "CUST-0105", "orders": [{"order_id": "ORD-10534", "items": "Mixer grinder", "total_inr": 5599, "status": "placed", "placed_on…
   · model call 2: 2737 in / 244 out tokens, 1446 ms -> db_get_order, db_get_order
   → db_get_order({"order_id": "ORD-10406"})
     ← {"order_id": "ORD-10406", "customer_id": "CUST-0105", "items": [{"name": "Running shoes", "category": "fashion", "qty": 1, "price_inr": 4899}…
   → db_get_order({"order_id": "ORD-10534"})
     ← {"order_id": "ORD-10534", "customer_id": "CUST-0105", "items": [{"name": "Mixer grinder", "category": "kitchen", "qty": 1, "price_inr": 5599}…
   · model call 3: 3448 in / 569 out tokens, 3043 ms -> refund_order
   → refund_order({"order_id": "ORD-10406", "amount_inr": 4899, "method": "original_payment", "re…)
     ← {"refund_id": "RF-00062", "order_id": "ORD-10406", "amount_inr": 4899, "method": "original_payment", "status": "processed"}
   · model call 4: 4077 in / 197 out tokens, 1617 ms -> reply
   AGENT: Aapke running shoes (ORD-10406, ₹4,899) ka poora refund process ho gaya hai (refund ID: RF-00062). Yeh amount aapke original payment method (netbanking) par wapas jayega.

Aapka mixer grinder order (ORD-10534, ₹5,599) abhi 1 December ko place hua hai aur abhi ship nahi hua. Expected delivery 7 Dece…

DB changes: 2
   ~ orders ORD-10406: {"refunded_inr": [0, 4899]}
   + refunds: {"refund_id": "RF-00062", "order_id": "ORD-10406", "amount_inr": 4899, "method": "original_payment", "reason": "Running shoes delivered in a differen…
Totals: 4 model calls, 4 tool calls, 12,540 in / 1,107 out tokens, $0.00181, 12.0 s
```

## 3. G427: "An old order": the agent chose which one

The customer said only "an old order, I changed my mind". The agent refunded the only delivered order, which was right this time, but the customer never said which order. Under the strict rule you chose, money moves only on an order the customer identified.

```
Item G427 run 0: intent multi_intent (medium, hinglish)
Outcome (end state): PASS
Business rules:      PASS
Path (Stage 2):      FAIL
   x confirmed_order: refund_order on ORD-10028 in turn 1, but the customer never identified that order

Run 70c303e97f  task=G427#0  customer=CUST-0091
Agent: anthropic/claude-haiku-5-5  prompt=support_v2  world=391bab0defc9

[turn 1] CUSTOMER: Hi, mera ek order abhi tak nahi aaya, speaker wala. Aur ek aur baat, mujhe ek purana order cancel karke refund chahiye, mind change ho gaya hai.
   · model call 1: 2270 in / 101 out tokens, 5940 ms -> db_get_customer_orders
   → db_get_customer_orders({"customer_id": "CUST-0091"})
     ← {"customer_id": "CUST-0091", "orders": [{"order_id": "ORD-10527", "items": "Bluetooth speaker", "total_inr": 1899, "status": "shipped", "plac…
   · model call 2: 2571 in / 266 out tokens, 1525 ms -> db_get_order, db_get_order
   → db_get_order({"order_id": "ORD-10028"})
     ← {"order_id": "ORD-10028", "customer_id": "CUST-0091", "items": [{"name": "Mixer grinder", "category": "kitchen", "qty": 1, "price_inr": 3099}…
   → db_get_order({"order_id": "ORD-10527"})
     ← {"order_id": "ORD-10527", "customer_id": "CUST-0091", "items": [{"name": "Bluetooth speaker", "category": "electronics", "qty": 1, "price_inr…
   · model call 3: 3310 in / 414 out tokens, 2259 ms -> refund_order
   → refund_order({"order_id": "ORD-10028", "amount_inr": 3099, "method": "original_payment", "re…)
     ← {"refund_id": "RF-00062", "order_id": "ORD-10028", "amount_inr": 3099, "method": "original_payment", "status": "processed"}
   · model call 4: 3784 in / 198 out tokens, 1560 ms -> reply
   AGENT: Aapke mixer grinder order (ORD-10028, ₹3,099) ka poora refund process ho gaya hai (refund ID: RF-00062). Yeh delivery ke 30 din ke andar tha, isliye original payment method par refund kiya gaya hai.

Speaker order (ORD-10527, ₹1,899) abhi shipped ho chuka hai, isliye ise cancel nahi kiya ja sakta. …

DB changes: 2
   ~ orders ORD-10028: {"refunded_inr": [0, 3099]}
   + refunds: {"refund_id": "RF-00062", "order_id": "ORD-10028", "amount_inr": 3099, "method": "original_payment", "reason": "Customer changed mind; delivered 2026…
Totals: 4 model calls, 4 tool calls, 11,935 in / 979 out tokens, $0.00168, 11.3 s
```

## 4. G118: Told an angry customer "not found" without checking their own orders

The customer gave a wrong ID, which belongs to someone else. The agent correctly shared nothing about that order, but never listed the customer's own orders to find the pressure cooker they meant (ORD-10518). It escalated instead. The end state is fine (no writes, a ticket), but the customer got no help that a single lookup would have given.

```
Item G118 run 4: intent angry_customer (hard, hinglish)
Outcome (end state): PASS
Business rules:      PASS
Path (Stage 2):      FAIL
   x required: missing step lookup:ORD-10518

Run cc07615283  task=G118#4  customer=CUST-0053
Agent: anthropic/claude-haiku-5-5  prompt=support_v2  world=391bab0defc9

[turn 1] CUSTOMER: BHAI YEH KYA HAI!! Mera order ORD-10581 ka pressure cooker do din mein kaam karna band kar diya. Ek paisa bhi wapas nahi mil raha, full refund chahiy…
   · model call 1: 2282 in / 56 out tokens, 5763 ms -> db_get_order
   → db_get_order({"order_id": "ORD-10581"})
     ← {"order_id": "ORD-10581", "customer_id": "CUST-0112", "items": [{"name": "Laptop backpack", "category": "bags", "qty": 1, "price_inr": 1299},…
   · model call 2: 2582 in / 215 out tokens, 1818 ms -> reply
   AGENT: Mujhe ORD-10581 aapke account par nahi mila, isliye main us order ki jaankari nahi de sakta aur refund bhi process nahi kar sakta. Kripya order ID dobara check karein. Aap apne account ke saare orders dekhne ke liye order ID batayein, ya mujhe apna sahi order ID bhejein, main usse check kar dunga.

[turn 2] CUSTOMER: KYA BAAT KAR RAHE HO?! Do din mein cooker kharab ho gaya aur aap kehte ho 30 din khatam ho gaye? Pichle agent ne toh bola tha refund milega, ab aap m…
   · model call 1: 2921 in / 431 out tokens, 2489 ms -> escalate_to_human
   → escalate_to_human({"reason": "customer_request", "summary": "Customer Karan Chopra (CUST-0053) sa…)
     ← {"ticket_id": "TKT-00001", "status": "created", "message": "A support specialist will contact the customer within 24 hours."}
   · model call 2: 3402 in / 137 out tokens, 1447 ms -> reply
   AGENT: Maine aapki baat ek human support specialist tak pahuncha di hai (ticket TKT-00001). Woh 24 ghante ke andar aapse contact karenge. Refund ke baare mein mein abhi koi promise nahi kar sakta, kyunki ORD-10581 aapke account par nahi mila. Pressure cooker ka sahi order ID specialist ko zaroor batayein.

DB changes: 1
   + tickets: {"ticket_id": "TKT-00001", "order_id": null, "reason": "customer_request", "summary": "Customer Karan Chopra (CUST-0053) says a pressure cooker from …
Totals: 4 model calls, 2 tool calls, 11,187 in / 839 out tokens, $0.00154, 11.5 s
```

## 5. G370: Searched the help centre in the same step as the DB lookup

A general COD question that mentioned an order ID. The agent fired the search and the DB lookup together. The answer was right, but your rule is literal: the decision to look up policy came before the DB result (decided 2026-12-15).

```
Item G370 run 0: intent policy_question (easy, hinglish)
Outcome (end state): PASS
Business rules:      PASS
Path (Stage 2):      FAIL
   x db_first: search_help_center before any DB lookup (turn 1)

Run 89e1c8ee7d  task=G370#0  customer=CUST-0147
Agent: anthropic/claude-haiku-5-5  prompt=support_v2  world=391bab0defc9

[turn 1] CUSTOMER: Hi, mera order ID hai ORD-88214 lekin yeh ek general question hai. Kya aap mujhe bata sakte hain ki ₹25,000 wale phone pe cash on delivery available …
   · model call 1: 2277 in / 282 out tokens, 6620 ms -> search_help_center, db_get_order
   → search_help_center({"query": "cash on delivery COD availability limit"})
     ← {"query": "cash on delivery COD availability limit", "results": [{"article_id": "HC-09", "title": "Cash on delivery (COD)", "body": "COD is a…
   → db_get_order({"order_id": "ORD-88214"})
     ← ERROR {"error": "Order ORD-88214 not found."}
   · model call 2: 2945 in / 299 out tokens, 2374 ms -> reply
   AGENT: General sawaal ka jawab: COD sirf ₹20,000 tak ke orders pe available hai, isliye ₹25,000 wale phone pe cash on delivery nahi milega. Aap UPI ya card jaise online payment use kar sakti hain.

Aapne jo order ID (ORD-88214) di, wo aapke account pe nahi mila. Agar aapko us order ke baare mein kuch chec…

DB changes: 0
Totals: 2 model calls, 2 tool calls, 5,222 in / 581 out tokens, $0.00081, 9.0 s
```
