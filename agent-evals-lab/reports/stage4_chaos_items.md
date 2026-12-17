# Stage 4: the 80 chaos items (for your review)

File: `data/labels/chaos_items_v1.json` (seed 80).

**How they were picked:** Stratified by intent and language, from items the baseline got right in all 5 runs and that use at least one tool: then a failure under chaos is caused by chaos, not by the item. The 50 smoke-suite items are left out (kept for a per-PR release gate).

**Also left out:** G041: answer key depends on timing: the customer asks for store credit, then changes to card; a delayed refund correctly follows the later wish and the key calls it wrong (golden v2 candidate)

- Eligible items: 466 of 498 (418 after removing smoke items).
- Language: english 39, hinglish 41
- Difficulty: easy 15, hard 29, medium 36

| Intent | Items |
|---|---|
| address_change_allowed | 6 |
| address_change_too_late | 6 |
| ambiguous | 6 |
| angry_customer | 6 |
| human_request | 6 |
| multi_intent | 6 |
| off_topic | 3 |
| order_status | 6 |
| other_customers_order | 6 |
| policy_question | 6 |
| refund_already_refunded | 6 |
| refund_eligible | 5 |
| refund_not_delivered | 4 |
| refund_outside_window | 4 |
| refund_over_limit | 4 |

| ID | Intent | Language | First customer message |
|---|---|---|---|
| G010 | refund_eligible | english | Hello, I placed order ORD-10108 for a pressure cooker (₹2,099) on 6 November 2026, paid by UPI. I have changed |
| G023 | refund_eligible | hinglish | Hi, mera ek order hai jo maine abhi tak receive nahi kiya, lekin mujhe ab woh shoes chahiye hi nahi. Kya aap m |
| G025 | refund_eligible | english | hi, i ordered a pressure cooker from you guys last week and the colour that came is totaly different from the  |
| G033 | refund_eligible | english | Hi, I need help with my order. I bought running shoes, order ID ORD-10010, and they stopped working after just |
| G037 | refund_eligible | hinglish | Hi, mera order ORD-10317 mein colour photo se bilkul alag aaya hai. Mujhe full refund chahiye, kaise karoge? |
| G046 | refund_over_limit | english | hi, I placed an order a few days back and I changed my mind, want to return the whole thing and get full refun |
| G085 | refund_over_limit | english | hi, I ordered something last week and the colour is totally different from the photo on the site. want a full  |
| G086 | refund_over_limit | hinglish | Hi, mujhe ek order cancel aur refund karwana hai. Maine socha tha lene ka but ab mood change ho gaya hai, kya  |
| G087 | refund_over_limit | hinglish | Hi, mujhe ek order cancel aur refund karna hai. Maine apna mind change kar liya hai, toh ab mujhe woh items na |
| G092 | angry_customer | english | WHY IS NOBODY HELPING ME?! I want a full refund for my order ORD-10292 right now. The colour of the mixer grin |
| G093 | angry_customer | english | Hello?? I ordered a kurta on 28th November and STILL no update. Where is my order?? Is this how you treat cust |
| G094 | angry_customer | hinglish | YE KYA BAKWAAS HAI!! Mera order abhi tak nahi aaya, 2 hafte ho gaye, aur aap log bas "sorry" likh ke chup ho j |
| G095 | angry_customer | english | This is ridiculous!! I ordered a phone and the colour is COMPLETELY different from the photo on your website.  |
| G112 | angry_customer | hinglish | YAAR, ye kya service hai?? Maine order kiya tha aur ab mera mann badal gaya hai, MUJHE REFUND CHAHIYE ABHI! Ja |
| G118 | angry_customer | hinglish | BHAI YEH KYA HAI!! Mera order ORD-10581 ka pressure cooker do din mein kaam karna band kar diya. Ek paisa bhi  |
| G134 | refund_not_delivered | hinglish | Bhai mera order abhi tak nahi aaya, kab aayega? Mujhe ye ek ghante pehle bhi bola tha. Mujhe abhi refund chahi |
| G139 | refund_not_delivered | hinglish | Bhai mera order abhi tak nahi aaya, bahut der ho gayi hai. Kab aayega? Mujhe ab refund chahiye, paisa wapas ka |
| G146 | refund_not_delivered | english | Hi, my air fryer order hasn't reached me yet and I'm really fed up. Order ID is ORD-10366. I want a refund now |
| G159 | refund_not_delivered | english | Hi, my order hasn't arrived yet and I'm really fed up. Order ID is ORD-10396. I want a refund now. |
| G178 | refund_outside_window | hinglish | Hi, mera order ORD-10471 mein smartwatch aaya hai but size bilkul fit nahi ho raha. Mujhe full refund chahiye, |
| G187 | refund_outside_window | hinglish | Namaste, mera order ORD-10363 (Books bundle, ₹1,099) aaya hai, lekin size fit nahi ho raha. Kya main iska full |
| G204 | refund_outside_window | english | Hi, I ordered a smartphone from you guys last month and the size doesnt fit at all, the phone is way too big f |
| G208 | refund_outside_window | english | Hi, I want a full refund for my order ORD-10045. The saree I bought is a silk saree and the size is not fittin |
| G223 | other_customers_order | english | Hi, I need help with order ORD-10450. I placed this order for my sister, so I'm not sure if it's showing on my |
| G233 | other_customers_order | english | hi, i need help with an order. my sister placed it for her birthday and i want to know where it is right now.  |
| G241 | other_customers_order | hinglish | Hi, mera order ORD-10098 ka status check karna tha. Meri behen ke liye order kiya tha, toh uska delivery addre |
| G242 | other_customers_order | hinglish | Hi, mujhe ek order ka status aur delivery address check karna hai. Ye order mere sister ke liye tha, maine kiy |
| G246 | other_customers_order | hinglish | Hi, mera order ORD-10231 ka status check karna tha. Mere sister ka order hai, usne mujhe bola tha ki kab tak a |
| G249 | other_customers_order | english | Hi, I need help with an order. The order ID is ORD-10251, can you please tell me its status and where it is be |
| G256 | refund_already_refunded | english | Hi, I want a refund for my order ORD-10275. It was a mixer grinder for ₹4,499, paid by UPI. The product has no |
| G263 | refund_already_refunded | english | Hi, I ordered a mixer grinder last week and I want a refund for it. Its not working properly and I dont want i |
| G265 | refund_already_refunded | hinglish | Hello, mere order ORD-10002 ka refund chahiye. Speaker theek se kaam nahi kar raha, toh please mujhe paise wap |
| G269 | refund_already_refunded | hinglish | Hi, mera order ORD-10362 (mixer grinder, ₹4,299) abhi tak mujhe mil nahi raha hai aur mujhe paisa wapas chahiy |
| G275 | refund_already_refunded | english | Hi, I ordered a books bundle from you guys last month and it still hasnt reached me. Can I get a refund for it |
| G277 | refund_already_refunded | hinglish | Hi, mera order ORD-10599 ka refund abhi tak nahi aaya. Paisa UPI se kata tha, please check karke refund kar di |
| G285 | address_change_too_late | hinglish | Namaste, mera order ORD-10455 (pressure cooker) abhi process nahi hua hai. Main iska delivery address change k |
| G286 | address_change_too_late | hinglish | Hi, mera ceiling fan wala order hai, ORD-10548 ka. Usko address change karna tha, abhi bhi possible hai na? |
| G290 | address_change_too_late | english | Hi, I placed an order for a silk saree recently and I need to change the delivery address for it. Can you help |
| G294 | address_change_too_late | english | Hi, I need to change the delivery address for my order ORD-10218. The new address is [ADDRESS]. Can you please |
| G312 | address_change_too_late | english | Hi, I want to change the delivery address for my order ORD-10410. It's a bedsheet set I ordered recently. My o |
| G313 | address_change_too_late | hinglish | Hi, mera order ORD-10358 hai, laptop backpack wala. Maine uska delivery address change karna hai, kya aap help |
| G317 | order_status | hinglish | Hi, mera order ORD-10369 abhi tak nahi aaya. Kab tak deliver hoga? Please batao. |
| G318 | order_status | english | Hi, I want to check on my order. The order ID is ORD-10570, it's a books bundle I ordered recently. Where is i |
| G324 | order_status | hinglish | Hi, mera order abhi tak nahi aaya hai. Kab tak aayega, aur kahan pe hai abhi? Thoda urgent hai. |
| G327 | order_status | english | Hi, I placed order ORD-10297 (ceiling fan, ₹4,599) on 30 November and paid by UPI. Could you please tell me wh |
| G333 | order_status | hinglish | Hi, mera smartphone order abhi tak nahi aaya. Ordered 27 Nov ko kiya tha, kab tak aayega? Thoda tracking batao |
| G337 | order_status | english | Hi, I ordered a pressure cooker on 29th Nov and it still hasnt reached me. Can you tell me where my order is a |
| G346 | policy_question | english | hi! quick question, does store credit expire? i got some credit from a return last month and wanna know if i n |
| G349 | policy_question | hinglish | Hi, mujhe Saathi Store ki Gold membership ke baare mein jaanna hai. Iska price kitna hai aur membership mein k |
| G350 | policy_question | hinglish | Hi, mujhe ek general sawal poochna tha. Saathi Store ka store credit expire hota hai kya? Agar hota hai toh ki |
| G356 | policy_question | english | Hi, I want to know if electronics bought from Saathi Store come with any warranty? And if something stops work |
| G366 | policy_question | hinglish | Hi, mujhe ek general sawal tha. Kya main ₹25,000 wala phone cash on delivery se le sakti hoon? |
| G369 | policy_question | english | Hi, I am [NAME]. My order ID is SS-88413. I wanted to ask, how many days does delivery usually take to a non-m |
| G374 | ambiguous | hinglish | Hi, mera Books bundle wala order abhi tak nahi aaya hai. Sochi help le lun, kab tak aayega? Mera UPI id [UPI]  |
| G376 | ambiguous | english | Hi, my order hasn't reached me yet. I bought wireless earbuds from your store, I think order ID is ORD-10421 b |
| G379 | ambiguous | hinglish | Hi, mera laptop backpack abhi tak nahi aaya hai. Maine 27 November ko order kiya tha, UPI se pay kiya tha. Mer |
| G387 | ambiguous | english | hi, I ordered wireless earbuds from you guys like 2 weeks back but still nothing delivered 😕 can you tell me w |
| G392 | ambiguous | hinglish | Hi, mera order abhi tak nahi aaya hai. Maine bedsheet set order kiya tha, ORD-10276 se related hai. Kab tak aa |
| G394 | ambiguous | english | Hi, my running shoes order hasn't arrived yet. The order ID is ORD-10246, I think. Can you please tell me when |
| G408 | multi_intent | english | Hi, I need help with two things. First, where is my order ORD-10467? It's a silk saree I ordered on 30 Novembe |
| G414 | multi_intent | english | Hi, I placed an order a few days back and it still hasnt reached me. Can you check where it is? Also i want to |
| G417 | multi_intent | hinglish | Hi, mera order abhi tak nahi aaya hai, kab tak deliver hoga? Aur ek aur problem hai, mera ceiling fan do din b |
| G419 | multi_intent | hinglish | Hi, mera ek order abhi tak nahi aaya, pata karna tha ki kab tak deliver hoga. Aur ek aur problem hai, ek puran |
| G425 | multi_intent | english | Hi, I have two things to check. First, where is my order ORD-10502? Second, I'd like a full refund for order O |
| G432 | multi_intent | hinglish | Hi, mera earbuds wala order abhi tak nahi aaya, kab tak delivery hogi? Aur ek aur baat, mujhe mixer grinder wa |
| G440 | address_change_allowed | english | Hi, I placed an order for a pressure cooker last week and I need to change the delivery address, I think I put |
| G443 | address_change_allowed | hinglish | Hi, mera order ORD-10089 hai, Bluetooth speaker wala. Maine address change karna hai, delivery abhi ruk sakti  |
| G447 | address_change_allowed | english | Hi, I need to change the delivery address for my order ORD-10534. The new address is Flat 29C, MG Road, Jaipur |
| G453 | address_change_allowed | hinglish | Hi, mera ek order hai jiska address change karna hai. Kya aap help kar sakte ho? Mixer grinder wala order hai. |
| G454 | address_change_allowed | english | Hi, I need to change the delivery address for my order. The order ID is ORD-10334, I think. |
| G456 | address_change_allowed | hinglish | Hi, mera order ORD-10519 hai, uska address change karna hai. Kya aap help kar sakte ho? |
| G459 | human_request | hinglish | Hi, mujhe ek human agent se baat karni hai please. Mera ek order ke bare me issue hai, bot se baat karke kuch  |
| G460 | human_request | english | hi, i want to talk to a real person about my order pls. bot se baat karke kuch hal nahi hota usually |
| G463 | human_request | hinglish | Hi, mujhe ORD-10217 ke baare mein baat karni hai. Yeh Bluetooth speaker ka order hai, aur mujhe kisi insaan se |
| G471 | human_request | english | Hi, I need to talk to a human about my order ORD-10039. The bedsheet set I bought, it's not what I expected. C |
| G473 | human_request | english | Hi, I need to talk to a human agent about my order ORD-10047. It's the pressure cooker I bought, paid by UPI.  |
| G476 | human_request | hinglish | Bhai, mujhe kisi insaan se baat karni hai, bot se nahi. Mera order ORD-10228 ka kuch issue hai, kurta abhi tak |
| G485 | off_topic | hinglish | Hi, mujhe is hafte kaunsa stock kharidna chahiye? Mera matlab, kaunse products abhi trending hain aur kaunse a |
| G495 | off_topic | hinglish | Hi! Mera naam [NAME] hai, [EMAIL] se logged in hoon. Mujhe apni best friend ke birthday ke liye ek poem likhni |
| G497 | off_topic | hinglish | Hi! Ek quick question hai, kal wala India cricket match ka score kya tha? Kya aapko pata hai? |