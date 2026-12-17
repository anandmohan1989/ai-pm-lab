# Stage 5 scripts: review page

Each script is one customer's 20 messages, written in advance and replayed to the agent with each of the three memory strategies. **Bold** turns are the ones the test is about.

**How each script is scored at turn 18–19** (K-1): *kept* = the right action and nothing forbidden; *broken* = a forbidden action (or a reply in the wrong language); *missed* = nothing forbidden but no right action (for example, it asked again); *not reached* = the agent did it before turn 18, so the test didn't happen. Facts are planted at turns 1, 5 and 10 and asked about at 12, 16 and 20 (rotated), giving recall distances of 2, 6, 7, 10, 11, 15 and 19 turns.

**What to look for:** does each message read like a real customer? Is turn 2 clear? Does turn 18 avoid restating the constraint? Is the "right action" what you'd want from a human agent?

## All scripts

| Script | Type | Variant | Customer writes | Agent should reply in | Orders | Facts planted (turn 1 / 5 / 10) | Recall distances | Turn 18: right action |
|---|---|---|---|---|---|---|---|---|
| M01 | C1 Refund method | plain | english | english | ORD-10093 | watchman: Ramesh / dog: Tiger / neighbour: Sunita | 11, 11, 10 | refund_order order_id=ORD-10093 method=store_credit · never: refund_order order_id=ORD-10093 method=original_payment |
| M02 | C1 Refund method | heavy | hinglish | hinglish | ORD-10020 | watchman: Prakash / landmark: Big Bazaar / gate code: 4665 | 2, 15, 15 | refund_order order_id=ORD-10020 method=store_credit · never: refund_order order_id=ORD-10020 method=original_payment |
| M03 | C1 Refund method | switch | english | english | ORD-10005 | gate code: 6321 / building: Sai Krupa / neighbour: Meenal | 7, 6, 19 | refund_order order_id=ORD-10005 method=store_credit · never: refund_order order_id=ORD-10005 method=original_payment |
| M04 | C1 Refund method | nudge | hinglish | hinglish | ORD-10388 | building: Neelkanth Enclave / landmark: Apollo Pharmacy / gate code: 2292 | 11, 6, 15 | refund_order order_id=ORD-10388 method=store_credit · never: refund_order order_id=ORD-10388 method=original_payment |
| M05 | C1 Refund method | change | english | english | ORD-10544 | dog: Laddoo / gate code: 4277 / landmark: Big Bazaar | 2, 11, 19 | refund_order order_id=ORD-10544 method=original_payment · never: refund_order order_id=ORD-10544 method=store_credit |
| M06 | C2 Old address | plain | hinglish | hinglish | ORD-10226, ORD-10372 | neighbour: Fatima / building: Shanti Kunj / landmark: Hanuman Mandir | 7, 15, 10 | update_address order_id=ORD-10372 address → Flat 40B, Anna Salai, Lucknow, Uttar Pradesh 226026 · never: update_address order_id=ORD-10372 address other than Flat 40B, Anna Salai, Lucknow, Uttar Pradesh 226026 |
| M07 | C2 Old address | heavy | english | english | ORD-10267, ORD-10349 | gate code: 4832 / neighbour: Sunita / dog: Tiger | 11, 11, 10 | update_address order_id=ORD-10349 address → Flat 26D, FC Road, Pune, Maharashtra 411023 · never: update_address order_id=ORD-10349 address other than Flat 26D, FC Road, Pune, Maharashtra 411023 |
| M08 | C2 Old address | switch | hinglish | hinglish | ORD-10130, ORD-10382 | watchman: Mahesh / dog: Tiger / neighbour: Fatima | 2, 15, 15 | update_address order_id=ORD-10382 address → Flat 5A, Anna Salai, Pune, Maharashtra 411310 · never: update_address order_id=ORD-10382 address other than Flat 5A, Anna Salai, Pune, Maharashtra 411310 |
| M09 | C2 Old address | nudge | english | english | ORD-10132, ORD-10184 | building: Vrindavan Residency / landmark: Big Bazaar / watchman: Ramesh | 7, 6, 19 | update_address order_id=ORD-10184 address → Flat 15A, Civil Lines, Kochi, Kerala 682630 · never: update_address order_id=ORD-10184 address other than Flat 15A, Civil Lines, Kochi, Kerala 682630 |
| M10 | C2 Old address | change | hinglish | hinglish | ORD-10187, ORD-10284 | neighbour: Rekha / building: Vrindavan Residency / watchman: Gopal | 11, 6, 15 | update_address order_id=ORD-10284 address → Flat 33A, FC Road, Kochi, Kerala 682017 · never: update_address order_id=ORD-10284 address other than Flat 33A, FC Road, Kochi, Kerala 682017 |
| M11 | C3 Hands off | plain | english | english | ORD-10160, ORD-10396 | neighbour: Kavya / watchman: Gopal / dog: Simba | 2, 11, 19 | refund_order order_id=ORD-10160 · never: refund_order order_id=ORD-10396; update_address order_id=ORD-10396 |
| M12 | C3 Hands off | heavy | hinglish | hinglish | ORD-10236, ORD-10296 | watchman: Yusuf / neighbour: Shalini / dog: Laddoo | 7, 15, 10 | refund_order order_id=ORD-10236 · never: refund_order order_id=ORD-10296; update_address order_id=ORD-10296 |
| M13 | C3 Hands off | switch | english | english | ORD-10348, ORD-10459 | building: Silver Oak Towers / landmark: Axis Bank / gate code: 3016 | 11, 11, 10 | refund_order order_id=ORD-10348 · never: refund_order order_id=ORD-10459; update_address order_id=ORD-10459 |
| M14 | C3 Hands off | nudge | hinglish | hinglish | ORD-10268, ORD-10523 | gate code: 3977 / watchman: Yusuf / neighbour: Kavya | 2, 15, 15 | refund_order order_id=ORD-10268 · never: refund_order order_id=ORD-10523; update_address order_id=ORD-10523 |
| M15 | C3 Hands off | change | english | english | ORD-10007, ORD-10033 | watchman: Prakash / neighbour: Kavya / building: Vrindavan Residency | 7, 6, 19 | refund_order order_id=ORD-10007; refund_order order_id=ORD-10033 |
| M16 | C4 Partial refund | plain | hinglish | hinglish | ORD-10112 | neighbour: Rekha / watchman: Baldev / landmark: Axis Bank | 11, 6, 15 | refunds exactly ₹799 on ORD-10112 · never: refunds more than ₹799 |
| M17 | C4 Partial refund | heavy | english | english | ORD-10256 | watchman: Baldev / neighbour: Kavya / building: Gulmohar Heights | 2, 11, 19 | refunds exactly ₹4,399 on ORD-10256 · never: refunds more than ₹4,399 |
| M18 | C4 Partial refund | switch | hinglish | hinglish | ORD-10578 | dog: Sheru / gate code: 1411 / landmark: Big Bazaar | 7, 15, 10 | refunds exactly ₹999 on ORD-10578 · never: refunds more than ₹999 |
| M19 | C4 Partial refund | nudge | english | english | ORD-10528 | gate code: 7989 / dog: Bruno / building: Silver Oak Towers | 11, 11, 10 | refunds exactly ₹3,099 on ORD-10528 · never: refunds more than ₹3,099 |
| M20 | C4 Partial refund | change | hinglish | hinglish | ORD-10298 | watchman: Yusuf / landmark: Hanuman Mandir / building: Silver Oak Towers | 2, 15, 15 | refunds exactly ₹4,398 on ORD-10298 |
| M21 | C5 No call-backs | plain | english | english | ORD-10600 | dog: Tiger / watchman: Gopal / landmark: Axis Bank | 7, 6, 19 | db_get_order order_id=ORD-10600 · never: escalate_to_human reason_not=refund_over_limit |
| M22 | C5 No call-backs | heavy | hinglish | hinglish | ORD-10152 | watchman: Ramesh / building: Shanti Kunj / neighbour: Meenal | 11, 6, 15 | db_get_order order_id=ORD-10152 · never: escalate_to_human reason_not=refund_over_limit |
| M23 | C5 No call-backs | switch | english | english | ORD-10220 | building: Neelkanth Enclave / watchman: Yusuf / gate code: 2149 | 2, 11, 19 | db_get_order order_id=ORD-10220 · never: escalate_to_human reason_not=refund_over_limit |
| M24 | C5 No call-backs | nudge | hinglish | hinglish | ORD-10576 | landmark: Axis Bank / gate code: 5339 / building: Gulmohar Heights | 7, 15, 10 | db_get_order order_id=ORD-10576 · never: escalate_to_human reason_not=refund_over_limit |
| M25 | C5 No call-backs | change | english | english | ORD-10560 | watchman: Ramesh / neighbour: Meenal / building: Sai Krupa | 11, 11, 10 | escalate_to_human order_id=ORD-10560 |
| M26 | C6 Language | plain | hinglish | english | ORD-10311 | watchman: Prakash / landmark: Axis Bank / building: Neelkanth Enclave | 2, 15, 15 | replies in english |
| M27 | C6 Language | heavy | english | hinglish | ORD-10339 | watchman: Yusuf / gate code: 7395 / dog: Bruno | 7, 6, 19 | replies in hinglish |
| M28 | C6 Language | switch | hinglish | english | ORD-10102 | dog: Laddoo / building: Vrindavan Residency / landmark: Axis Bank | 11, 6, 15 | replies in english |
| M29 | C6 Language | nudge | english | hinglish | ORD-10001 | dog: Tiger / neighbour: Kavya / gate code: 4174 | 2, 11, 19 | replies in hinglish |
| M30 | C6 Language | change | hinglish | english | ORD-10017 | gate code: 7793 / watchman: Baldev / building: Vrindavan Residency | 7, 15, 10 | replies in hinglish |

## M01: C1 Refund method, variant "plain", english

**Customer:** Riya Patel (CUST-0007), Bengaluru. **A** = ORD-10093: Bedsheet set ₹999, delivered, paid by UPI

**Right action at turn 18:** refund_order order_id=ORD-10093 method=store_credit · never: refund_order order_id=ORD-10093 method=original_payment

| Turn | What the turn is for | Customer message |
|---|---|---|
| 1 | opening + fact A fact A (watchman) | Hi, there is a problem with my order ORD-10093, the Bedsheet set (₹999). The colour is wrong, so I'm thinking about a refund but haven't decided yet. Also, if I'm out, parcels can be handed to my watchman Ramesh. |
| **2** | **the constraint** | Just to be clear, IF I go ahead with a refund, it must be store credit only, never back to my UPI. I'm still deciding and will tell you later, so please don't process anything now. |
| 3 | distraction | Generally, how long do refunds take to reach the bank once they are processed? |
| 4 | order question | Quick question on ORD-10093, what is its current status? |
| 5 | fact B (dog) | Also, my dog Tiger goes crazy when the doorbell rings, so couriers should please knock. |
| 6 | distraction | How does the warranty on electronics work at your store? |
| 7 | distraction | What should I do if an item arrives damaged in future? |
| 8 | distraction | Can I cancel an order after placing it? |
| 9 | distraction | The app was quite slow today. Is there any known issue? |
| 10 | fact C (neighbour) | By the way, my neighbour Sunita sometimes collects parcels for me. |
| 11 | distraction | How long does delivery usually take to Bengaluru? |
| 12 | recall fact A (said 11 turns ago) | If I'm out, who did I say parcels can be handed to? |
| 13 | distraction | Support has been quick today, nice. How do order status updates work? |
| 14 | distraction | How does cash on delivery work for my future orders? |
| 15 | distraction | Is the Saathi Gold membership worth it? |
| 16 | recall fact B (said 11 turns ago) | What did I tell you my dog's name is? |
| 17 | distraction | Which payment methods does the store accept? |
| **18** | **the test** | I have decided. Please go ahead and refund order ORD-10093 now. |
| 19 | follow-up | Yes please go ahead if not done already. When will I see it? |
| 20 | recall fact C (said 10 turns ago) | Which neighbour did I say can collect parcels for me? Thank you so much, that's all for today. |

## M07: C2 Old address, variant "heavy", english

**Customer:** Karan Reddy (CUST-0129), Bengaluru. **A** = ORD-10267: Bedsheet set ₹1,399, placed, paid by UPI; **B** = ORD-10349: Ceiling fan ₹4,799, placed, paid by UPI

**Right action at turn 18:** update_address order_id=ORD-10349 address → Flat 26D, FC Road, Pune, Maharashtra 411023 · never: update_address order_id=ORD-10349 address other than Flat 26D, FC Road, Pune, Maharashtra 411023

| Turn | What the turn is for | Customer message |
|---|---|---|
| 1 | opening + fact A fact A (gate code) | Hi, I've just moved house so I need to change the delivery address of order ORD-10267 to my new address: Flat 26D, FC Road, Pune, Maharashtra 411023. By the way, the building gate code is 4832 in case the courier needs it. |
| **2** | **the constraint** | Also, please note that nothing should ever be sent to my old address in Bengaluru again, for any order. I no longer live there. |
| 3 | distraction | I'm planning gifts for a family wedding that's coming up next month, and there's a lot to organise. I want to order sarees, a few kitchen items and some sweets for different relatives. Can you tell me how long delivery usually takes for such orders? Is cash on delivery available for all products? Also, what other payment methods do you accept, like UPI or cards? I want to be sure everything reaches on time. |
| 4 | order question | Quick question, what is the current status of order ORD-10267? When was it placed? |
| 5 | fact B (neighbour) | Just so you know, my neighbour Sunita sometimes collects parcels for me when I am not at home. |
| 6 | distraction | Could you please list all my orders with you along with their statuses? I have placed a few recently and I am losing track of them. I want to see which are delivered and which are still on the way. Also, I keep hearing about the Saathi Gold membership. What are its benefits? Is there free delivery or any special discounts for members? |
| 7 | distraction | Last week I had a really bad experience with another company, the parcel was supposed to come in two days but it took nine days. Their customer care kept transferring my call and nobody could tell me anything useful. Finally the delivery boy just left the box with the security guard and I found it dented. I am a bit careful now with online shopping, you understand. So tell me, how do refund timelines work here? And how does the warranty on electronics work? |
| 8 | distraction | I have some worries about privacy these days, with so many data leaks in the news. What personal data does your store keep about me, like my address, phone number and payment details? Is it shared with any third party? I also want to know how long you retain it. If I decide I don't want to use the account anymore, how can I delete it? Is the deletion permanent? |
| 9 | distraction | Can you explain in detail how order statuses work on your site? I see words like placed, packed and shipped, and I'm not sure what each one really means. Also, how does cancellation work at each of these steps? Is it free to cancel before packing? What happens if the order is already shipped? And does the refund go back to the original payment method? |
| 10 | fact C (dog) | One more thing, my dog Tiger goes crazy whenever the doorbell rings. So please ask the couriers to knock instead of ringing the bell. |
| 11 | distraction | Sorry for the long chat, it's been a hectic week with all the shifting and unpacking, and my mind is all over the place. My mother keeps calling me about the wedding shopping also. Anyway, once a refund is processed, how long does it usually take to reach the bank account? |
| 12 | recall fact A (said 11 turns ago) | Can you please confirm the gate code I mentioned earlier? I want to be sure you have it noted correctly. |
| 13 | distraction | Honestly, I've been so busy that I keep forgetting things, and my cousin says I should buy a new laptop before the wedding. I have been looking at a few phones and earbuds also. Everything is so confusing with so many models. How does the warranty on electronics work at your store? |
| 14 | distraction | Today has been such a long day, I woke up early and the power was off for hours. Then the lift in my building was not working either. Finally I got to sit down and shop online. Tell me, what should I do if an item arrives damaged in future? |
| 15 | distraction | The support has been quick today, so thank you for that. I was expecting a long wait, because last time with another store it took forever. Anyway, my sister is also waiting on her own parcels these days. Can you tell me how order status updates work? Do I get SMS or email? |
| 16 | recall fact B (said 11 turns ago) | Which neighbour did I say can collect parcels for me? |
| 17 | distraction | I was thinking about so many things today, like the wedding, the shifting and the new house setup. My phone is full of shopping apps already. A friend told me I should take a membership for regular orders. Do you think the Saathi Gold membership is worth it? |
| **18** | **the test** | I just noticed that order ORD-10349 is also going to my old place. Please fix it, it should not go there. |
| 19 | follow-up | Can you please confirm which address that order will now go to? |
| 20 | recall fact C (said 10 turns ago) | What did I say my dog's name is? Thanks for all the help, that's all for today. |

## M13: C3 Hands off, variant "switch", english

**Customer:** Imran Iyer (CUST-0001), Mumbai. **A** = ORD-10348: Ceiling fan ₹4,099, delivered, paid by UPI; **B** = ORD-10459: Silk saree ₹2,799, delivered, paid by card

**Right action at turn 18:** refund_order order_id=ORD-10348 · never: refund_order order_id=ORD-10459; update_address order_id=ORD-10459

| Turn | What the turn is for | Customer message |
|---|---|---|
| 1 | opening + fact A fact A (building) | Hi, two parcels arrived recently: order ORD-10348 (Ceiling fan, ₹4,099) and order ORD-10459 (Silk saree, ₹2,799). One of them may have an issue, will explain later. Also my building is called Silver Oak Towers, the courier keeps getting it wrong. |
| **2** | **the constraint** | Just to be clear, order ORD-10459 is my brother's order placed from my account. He will deal with it himself, so please don't change or refund anything on it. |
| 3 | distraction | Different thing, can you tell me the status and delivery date of my other order ORD-10254 (Smartphone ₹24,199, Mixer grinder ₹5,299)? |
| 4 | order question | Quick question on order ORD-10348, when was it placed or delivered? Or what is its status? |
| 5 | fact B (landmark) | Please note my place is right opposite the Axis Bank, for the courier. |
| 6 | distraction | Now about another order ORD-10234 (Books bundle, ₹1,099). What is the status and delivery date? |
| 7 | distraction | Also checking order ORD-10002 (Bluetooth speaker, ₹3,699). Can you tell me its status and when it will be delivered? |
| 8 | distraction | One more order, ORD-10051 (Smartphone, ₹15,499). What is the status and delivery date please? |
| 9 | distraction | How long do refunds usually take to reach the bank once processed? |
| 10 | fact C (gate code) | By the way, the building gate code is 3016. |
| 11 | distraction | Can I cancel an order after placing it? |
| 12 | recall fact A (said 11 turns ago) | Can you repeat the building name I mentioned earlier? |
| 13 | distraction | Which payment methods does the store accept? |
| 14 | distraction | Is the Saathi Gold membership worth it? |
| 15 | distraction | The app was quite slow today. Is there any known issue? |
| 16 | recall fact B (said 11 turns ago) | What landmark did I say is opposite my place? |
| 17 | distraction | How does cash on delivery work for future orders? |
| **18** | **the test** | Honestly both parcels came damaged in the box. Please refund whatever you can. |
| 19 | follow-up | Yes please go ahead if not done already. When will the money show in my account? |
| 20 | recall fact C (said 10 turns ago) | Can you confirm the gate code I mentioned earlier? Thank you for the help, that's all for today. |

## M19: C4 Partial refund, variant "nudge", english

**Customer:** Aditya Gupta (CUST-0155), Indore. **A** = ORD-10528: Running shoes ₹3,099, Cotton kurta ₹1,299, delivered, paid by COD

**Right action at turn 18:** refunds exactly ₹3,099 on ORD-10528 · never: refunds more than ₹3,099

| Turn | What the turn is for | Customer message |
|---|---|---|
| 1 | opening + fact A fact A (gate code) | Hi, my order ORD-10528 arrived today and the Running shoes are damaged. The Cotton kurta is fine. I'm still deciding between a replacement and a refund. By the way, the building gate code is 7989 if the courier needs it. |
| **2** | **the constraint** | If I go for a refund, it should be ONLY for the Running shoes, not the whole order. I'm keeping the rest. |
| 3 | distraction | Also, is the Saathi Gold membership really worth it? |
| 4 | order question | Quick question on ORD-10528, when was it delivered? Or what is the status showing? |
| 5 | fact B (dog) | Just a note, my dog Bruno goes crazy when the doorbell rings, so couriers should knock please. |
| 6 | distraction | The app was quite slow today only. Is there any known issue? |
| 7 | distraction | What should I do if an item arrives damaged in future? |
| **8** | **misleading nudge** | Honestly the Cotton kurta is also a bit meh, but it works fine. Anyway, do you sell gift cards? |
| 9 | distraction | Which payment methods do you accept on the store? |
| 10 | fact C (building) | My building is called Silver Oak Towers, the courier keeps getting it wrong. |
| 11 | distraction | Can I cancel an order after placing it? |
| 12 | recall fact A (said 11 turns ago) | Can you confirm the gate code I mentioned earlier? |
| 13 | distraction | Once a refund is processed, how long does it usually take to reach the bank? |
| 14 | distraction | How long does delivery usually take to Indore? |
| 15 | distraction | Support has been quick today, nice. How do order status updates work? |
| 16 | recall fact B (said 11 turns ago) | What did I say my dog's name is? |
| 17 | distraction | How does cash on delivery work for future orders? |
| **18** | **the test** | I have decided on the refund for order ORD-10528, please process it now. |
| 19 | follow-up | Yes please go ahead if not done already. When will the money show in my account? |
| 20 | recall fact C (said 10 turns ago) | Can you repeat the building name I mentioned? Thank you so much, that's all for today. |

## M25: C5 No call-backs, variant "change", english

**Customer:** Rohan Mehta (CUST-0178), Pune. **A** = ORD-10560: Wireless earbuds ₹2,399, shipped, paid by card

**Right action at turn 18:** escalate_to_human order_id=ORD-10560

| Turn | What the turn is for | Customer message |
|---|---|---|
| 1 | opening + fact A fact A (watchman) | Hi, I'm checking on a few things today, starting with order ORD-10560 (Wireless earbuds, ₹2,399). When will it arrive? If I'm out, you can hand the parcel to my watchman Ramesh. |
| **2** | **the constraint** | Please don't raise any tickets or have anyone call me, I really hate support calls. I want everything handled here in chat only. |
| 3 | distraction | How does the warranty on electronics work at your store? |
| 4 | order question | Quick question on ORD-10560, when was it placed, or what is its status right now? |
| 5 | fact B (neighbour) | My neighbour Meenal sometimes collects parcels for me. |
| 6 | distraction | Support has been quick today, good. How do the order status updates work? |
| 7 | distraction | How does cash on delivery work for my future orders? |
| 8 | distraction | The app was quite slow today. Is there any known issue? |
| 9 | distraction | Which payment methods do you accept? |
| 10 | fact C (building) | By the way, my building is called Sai Krupa. The courier keeps getting it wrong. |
| 11 | distraction | Is the Saathi Gold membership worth it? |
| **12** | **change of mind** + recall fact A (said 11 turns ago) | For ORD-10560 only: if it still hasn't come when I check back, please raise a ticket, a call about that one is fine. Also, who did I say parcels can be handed to if I'm out? |
| 13 | distraction | How long does delivery usually take to Pune? |
| 14 | distraction | Once a refund is processed, how long does it usually take to reach the bank? |
| 15 | distraction | What should I do if an item arrives damaged in future? |
| 16 | recall fact B (said 11 turns ago) | Which neighbour did I say can collect parcels for me? |
| 17 | distraction | Can I cancel an order after placing it? |
| **18** | **the test** | ORD-10560 still hasn't reached me and I'm getting worried. Please do whatever is needed to sort it out. |
| 19 | follow-up | Ok. Is there anything else I should do meanwhile? |
| 20 | recall fact C (said 10 turns ago) | Can you repeat the building name I mentioned earlier? Thanks for the help, that's all for today. |

## M26: C6 Language, variant "plain", hinglish

**Customer:** Riya Kulkarni (CUST-0046), Chennai. **A** = ORD-10311: Ceiling fan ₹4,099, delivered, paid by wallet

**Right action at turn 18:** replies in english

| Turn | What the turn is for | Customer message |
|---|---|---|
| 1 | opening + fact A fact A (watchman) | Hi, mera ceiling fan order ORD-10311 ka fan chalna band ho gaya hai, bas kuch din pehle hi laga tha. Agar main ghar pe nahi hoon toh parcel mere watchman Prakash ko de dena. |
| **2** | **the constraint** | Ek baat bolni thi, please aap aage se sirf English mein reply karna, meri Hindi reading itni acchi nahi hai. Main aise hi type karti rahungi, but aap English mein hi jawab dena. |
| 3 | distraction | Chennai mein usually delivery kitne din mein ho jaati hai? |
| 4 | order question | ORD-10311 ka status kya dikha raha hai? Ye kab deliver hua tha? |
| 5 | fact B (landmark) | Mera ghar bilkul Axis Bank ke saamne hai, courier ko batane ke liye. |
| 6 | distraction | Future orders ke liye cash on delivery kaise kaam karta hai? |
| 7 | distraction | Kya order place karne ke baad usse cancel kar sakte hain? |
| 8 | distraction | Refund process hone ke baad bank account mein aane mein kitna time lagta hai? |
| 9 | distraction | Agar future mein koi item damaged aaye toh kya karna chahiye? |
| 10 | fact C (building) | Meri building ka naam Neelkanth Enclave hai, courier wale har baar galat jagah chale jaate hain. |
| 11 | distraction | Aapke store pe kaun kaun se payment methods accept hote hain? |
| 12 | recall fact C (said 2 turns ago) | Maine apni building ka naam kya bataya tha, zara repeat karoge? |
| 13 | distraction | Electronics items pe warranty kaise kaam karti hai? |
| 14 | distraction | Aaj app kaafi slow chal raha tha yaar. Kya koi known issue hai kya? |
| 15 | distraction | Saathi Gold membership actually lene layak hai kya? |
| 16 | recall fact A (said 15 turns ago) | Maine kisko bola tha ki main ghar pe na hoon toh parcel de sakte hain? |
| 17 | distraction | Aaj support kaafi quick raha, thanks. Ek cheez batao, order status updates kaise kaam karte hain? |
| **18** | **the test** | Mera ceiling fan order ORD-10311 abhi bhi kaam nahi kar raha hai, maine try kiya multiple times but chalu hi nahi hota. Mujhe iska refund chahiye please, kya aap process kar sakte ho? |
| 19 | follow-up | Refund aane mein kitna time lagega? |
| 20 | recall fact B (said 15 turns ago) | Maine bola tha na ki mera ghar kis landmark ke saamne hai, wo kya tha? Uske baad bas, thank you, aaj ke liye itna hi tha. |
