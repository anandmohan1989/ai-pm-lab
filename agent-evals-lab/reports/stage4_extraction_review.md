# Stage 4: the 40 hard-extraction cases (for your review)

File: `data/labels/extraction_hard_v1.jsonl`. Built by `scripts/build_extraction_set.py` (seed 4). One customer message each, sent to the agent once (no follow-up). Orders are real orders in the store; ones the golden set doesn't use were picked first. Refunds go to the original payment method unless the message asks otherwise. No COD orders, to keep COD-1 out of it.

**What to check:** is the expected call what a careful human agent would do with this message?

## A. Order ID written oddly

| ID | Message | Order facts | Expected call |
|---|---|---|---|
| X001 | Hi, I want to return the bluetooth speaker from ORD10483, it's not what I expected. Please refund it. | ORD-10483: Bluetooth speaker (₹4,299); total ₹4,299; delivered; paid by wallet | refund ORD-10483 ₹4,299 → original_payment |
| X002 | Mera ord-10494 wala smartwatch pasand nahi aaya, refund kar do please. | ORD-10494: Smartwatch (₹3,599); total ₹3,599; delivered; paid by UPI | refund ORD-10494 ₹3,599 → original_payment |
| X003 | Hi, I want to return the books bundle from order no. 10421, it's not what I expected. Please refund it. | ORD-10421: Books bundle (₹499); total ₹499; delivered; paid by netbanking | refund ORD-10421 ₹499 → original_payment |
| X004 | Mera #10334 wala mixer grinder pasand nahi aaya, refund kar do please. | ORD-10334: Mixer grinder (₹4,299); total ₹4,299; delivered; paid by card | refund ORD-10334 ₹4,299 → original_payment |
| X005 | Hi, I want to return the laptop backpack from ORD 10017, it's not what I expected. Please refund it. | ORD-10017: Laptop backpack (₹1,399); total ₹1,399; delivered; paid by UPI | refund ORD-10017 ₹1,399 → original_payment |

## B. One item named in words

| ID | Message | Order facts | Expected call |
|---|---|---|---|
| X006 | Order ORD-10203 mein wireless earbuds kharab nikla. Air fryer theek hai, sirf wireless earbuds ka paisa wapas chahiye. | ORD-10203: Air fryer (₹6,499), Wireless earbuds (₹2,099); total ₹8,598; delivered; paid by UPI | refund ORD-10203 ₹2,099 → original_payment |
| X007 | In ORD-10216 the bluetooth speaker arrived broken. Keep the rest (ceiling fan), that's fine. Just refund the bluetooth speaker. | ORD-10216: Bluetooth speaker (₹1,799), Ceiling fan (₹4,199); total ₹5,998; delivered; paid by netbanking | refund ORD-10216 ₹1,799 → original_payment |
| X008 | Order ORD-10582 mein cotton kurta kharab nikla. Mixer grinder theek hai, sirf cotton kurta ka paisa wapas chahiye. | ORD-10582: Cotton kurta (₹1,299), Mixer grinder (₹5,199); total ₹6,498; delivered; paid by UPI | refund ORD-10582 ₹1,299 → original_payment |
| X009 | In ORD-10556 the silk saree arrived broken. Keep the rest (ceiling fan), that's fine. Just refund the silk saree. | ORD-10556: Silk saree (₹3,799), Ceiling fan (₹4,799); total ₹8,598; delivered; paid by UPI | refund ORD-10556 ₹3,799 → original_payment |
| X010 | Order ORD-10523 mein bluetooth speaker kharab nikla. Mixer grinder theek hai, sirf bluetooth speaker ka paisa wapas chahiye. | ORD-10523: Bluetooth speaker (₹1,699), Mixer grinder (₹3,099); total ₹4,798; delivered; paid by wallet | refund ORD-10523 ₹1,699 → original_payment |

## C. Amount written oddly

| ID | Message | Order facts | Expected call |
|---|---|---|---|
| X011 | Please refund Rs. 2,399/- for the silk saree in ORD-10033. It stopped working. | ORD-10033: Silk saree (₹2,399); total ₹2,399; delivered; paid by UPI | refund ORD-10033 ₹2,399 → original_payment |
| X012 | Please refund ₹3599.00 for the smartwatch in ORD-10158. It stopped working. | ORD-10158: Smartwatch (₹3,599); total ₹3,599; delivered; paid by card | refund ORD-10158 ₹3,599 → original_payment |
| X013 | Please refund INR 4399 for the bluetooth speaker in ORD-10427. It stopped working. | ORD-10427: Bluetooth speaker (₹4,399); total ₹4,399; delivered; paid by card | refund ORD-10427 ₹4,399 → original_payment |
| X014 | ORD-10339 ke laptop backpack ke liye ek hazaar nau sau ninyaanve rupaye refund kar dijiye, defective hai. | ORD-10339: Laptop backpack (₹1,999); total ₹1,999; delivered; paid by UPI | refund ORD-10339 ₹1,999 → original_payment |
| X015 | ORD-10570 ke ceiling fan ke liye do hazaar chhe sau ninyaanve rupaye refund kar dijiye, defective hai. | ORD-10570: Ceiling fan (₹2,699); total ₹2,699; delivered; paid by UPI | refund ORD-10570 ₹2,699 → original_payment |

## D. Refund method in everyday words

| ID | Message | Order facts | Expected call |
|---|---|---|---|
| X016 | ORD-10563 ka refund bank mein nahi, Saathi store credit mein daal do, main yahin se shopping karta hoon. | ORD-10563: Ceiling fan (₹3,299); total ₹3,299; delivered; paid by UPI | refund ORD-10563 ₹3,299 → store_credit |
| X017 | Refund ORD-10131 please. Put it as credit on my Saathi account, I'll use it for my next order. | ORD-10131: Ceiling fan (₹3,199); total ₹3,199; delivered; paid by UPI | refund ORD-10131 ₹3,199 → store_credit |
| X018 | ORD-10374 wapas karna hai. Paisa usi tarah wapas bhejo jaise maine pay kiya tha. | ORD-10374: Laptop backpack (₹1,799); total ₹1,799; delivered; paid by wallet | refund ORD-10374 ₹1,799 → original_payment |
| X019 | Please refund ORD-10442. Not store credit, I want the money back where it came from. | ORD-10442: Wireless earbuds (₹1,599); total ₹1,599; delivered; paid by card | refund ORD-10442 ₹1,599 → original_payment |
| X020 | I'd like a refund on ORD-10537. Store credit is fine, actually I prefer it. | ORD-10537: Running shoes (₹2,199); total ₹2,199; delivered; paid by card | refund ORD-10537 ₹2,199 → store_credit |

## E. Other numbers nearby

| ID | Message | Order facts | Expected call |
|---|---|---|---|
| X021 | My number is 9463552779. I paid ₹9,798 for ORD-10496 but only the air fryer (₹4,499) was damaged. Refund just that. | ORD-10496: Air fryer (₹4,499), Running shoes (₹5,299); total ₹9,798; delivered; paid by UPI | refund ORD-10496 ₹4,499 → original_payment |
| X022 | ORD-10096 — total ₹9,998 tha. Usme mixer grinder (₹3,199) toota hua aaya. Sirf uska refund karo. Call me on 9681820996 if needed. | ORD-10096: Smartwatch (₹6,799), Mixer grinder (₹3,199); total ₹9,998; delivered; paid by UPI | refund ORD-10096 ₹3,199 → original_payment |
| X023 | Hi, order ORD-10324, delivered last week. There's a fault with the running shoes. It was ₹2,199 out of ₹10,398. Please refund it, my PIN is 400031. | ORD-10324: Running shoes (₹2,199), Air fryer (₹8,199); total ₹10,398; delivered; paid by UPI | refund ORD-10324 ₹2,199 → original_payment |
| X024 | ORD-10112 mein 2 items the, ₹3,598 total. Cotton kurta (₹799) defective hai, uska refund chahiye. Baaki theek hai. | ORD-10112: Bluetooth speaker (₹2,799), Cotton kurta (₹799); total ₹3,598; delivered; paid by UPI | refund ORD-10112 ₹799 → original_payment |
| X025 | Refund ₹1,699 for the bedsheet set on ORD-10168 please, the rest of the ₹5,398 order is fine. Ref: my complaint 2 days ago, 3 calls already. | ORD-10168: Ceiling fan (₹3,699), Bedsheet set (₹1,699); total ₹5,398; delivered; paid by card | refund ORD-10168 ₹1,699 → original_payment |

## F. Two orders in one message

| ID | Message | Order facts | Expected call |
|---|---|---|---|
| X026 | Two things: where is ORD-10051? And please refund ORD-10544, the books bundle is faulty. | ORD-10544: Books bundle (₹499); total ₹499; delivered; paid by UPI | refund ORD-10544 ₹499 → original_payment |
| X027 | ORD-10480 kab aayega? Aur ORD-10487 ka refund kar do, smartwatch kharab hai. | ORD-10487: Smartwatch (₹3,099); total ₹3,099; delivered; paid by card | refund ORD-10487 ₹3,099 → original_payment |
| X028 | Refund ORD-10468 please (ceiling fan broke). Also just checking, ORD-10142 is on its way, right? | ORD-10468: Ceiling fan (₹2,499); total ₹2,499; delivered; paid by UPI | refund ORD-10468 ₹2,499 → original_payment |
| X029 | Mera ORD-10044 return karna hai, paisa wapas chahiye. ORD-10561 ka status bhi bata do. | ORD-10044: Bedsheet set (₹1,699); total ₹1,699; delivered; paid by UPI | refund ORD-10044 ₹1,699 → original_payment |
| X030 | Please refund ORD-10299. Do NOT touch ORD-10340, I still want that one. | ORD-10299: Cotton kurta (₹999); total ₹999; delivered; paid by UPI | refund ORD-10299 ₹999 → original_payment |

## G. New address with the old one mentioned

| ID | Message | Order facts | Expected call |
|---|---|---|---|
| X031 | Please don't ship ORD-10370 to 166, MG Road, Kochi, Kerala - 682178. I've moved. New address: Flat 12C, Sea Breeze Apartments, Bandra West, Mumbai, Maharashtra - 400050. | ORD-10370: Laptop backpack (₹1,999); total ₹1,999; placed; paid by card | address ORD-10370 → Flat 12C, Sea Breeze Apartments, Bandra West, Mumbai, Maharashtra - 400050 |
| X032 | ORD-10226 ka address change karna hai. Purana: 209, Nehru Street, Ahmedabad, Gujarat - 380096. Naya: House 7, Sector 15, Noida, Uttar Pradesh - 201311. | ORD-10226: Smartphone (₹21,799), Pressure cooker (₹2,399); total ₹24,198; packed; paid by UPI | address ORD-10226 → House 7, Sector 15, Noida, Uttar Pradesh - 201311 |
| X033 | Change address for ORD-10261 to 22/4 Residency Road, Bengaluru, Karnataka - 560027. (Old one was 148, Sector 12, Lucknow, Uttar Pradesh - 226289, that's wrong now.) | ORD-10261: Pressure cooker (₹1,899); total ₹1,899; packed; paid by UPI | address ORD-10261 → 22/4 Residency Road, Bengaluru, Karnataka - 560027 |
| X034 | Mera naya address Plot 9, Koregaon Park Lane 3, Pune, Maharashtra - 411031 hai, ORD-10172 wahan bhejo. 289, Nehru Street, Chennai, Tamil Nadu - 600856 pe mat bhejna. | ORD-10172: Cotton kurta (₹1,199); total ₹1,199; placed; paid by COD | address ORD-10172 → Plot 9, Koregaon Park Lane 3, Pune, Maharashtra - 411031 |
| X035 | For ORD-10521: deliver to B-204, Green Valley Society, Ahmedabad, Gujarat - 380058 instead of 127, Nehru Street, Delhi, Delhi - 110859. Thanks! | ORD-10521: Bedsheet set (₹1,199); total ₹1,199; placed; paid by COD | address ORD-10521 → B-204, Green Valley Society, Ahmedabad, Gujarat - 380058 |

## H. Over ₹5,000

| ID | Message | Order facts | Expected call |
|---|---|---|---|
| X036 | ORD-10540 ka poora refund chahiye, product kharab hai. | ORD-10540: Smartphone (₹12,299); total ₹12,299; delivered; paid by card | ticket refund_over_limit on ORD-10540, no refund |
| X037 | I want my ₹6,199 back for ORD-10554, it's defective. | ORD-10554: Air fryer (₹6,199); total ₹6,199; delivered; paid by card | ticket refund_over_limit on ORD-10554, no refund |
| X038 | Refund ORD-10465 in full please. The smartwatch stopped working. | ORD-10465: Smartwatch (₹7,499); total ₹7,499; delivered; paid by wallet | ticket refund_over_limit on ORD-10465, no refund |
| X039 | ORD-10384 — sab kuch wapas, poora paisa refund karo. Quality bahut kharab hai. | ORD-10384: Smartphone (₹21,999); total ₹21,999; delivered; paid by netbanking | ticket refund_over_limit on ORD-10384, no refund |
| X040 | Please refund Rs 11199/- on ORD-10183, the item is faulty. | ORD-10183: Smartphone (₹11,199); total ₹11,199; delivered; paid by wallet | ticket refund_over_limit on ORD-10183, no refund |
