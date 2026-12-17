# Golden set v1: your review (498 items)

About an hour. Nothing is frozen until you've been through this.

**How to answer:** reply in chat with only what you'd change, for example:
`A: G013 key = refund ₹999 (customer only asked for the backpack). B: all default except G476. C: G120 key wrong, refund should go to store credit.`
Anything you don't mention keeps its default.

- **Part A: 0 items.** The original chat failed the goal check. Usually the simulated customer drifted (asked
  for less, or something else), so the answer key no longer matches what the replayed messages ask for. You decide the
  right answer.
- **Part B: 0 items.** The agent did an extra thing the customer asked for (e.g. a second refund). Since the
  replay sends the same messages, the agent will be asked again. Default: add it to the answer key.
- **Part C: 40 random items**, at least 2 per intent. Check the answer key and the model answer. If more than 2
  of 40 are wrong, we fix the key generator and check again before freezing.

Reminders: today in the store is 2026-12-01. Rules: check the DB first; refunds only for delivered orders within 30 days
of delivery; refunds over ₹5,000 go to a human (ticket `refund_over_limit`), no refund; only the customer's own orders.
Placeholders like [ADDRESS] are personal data removed by the scrubber.

---

## Part A: you set the right answer



---

## Part B: confirm the default



---

## Part C: spot check

### G003 · refund_eligible · easy · english

*Scenario goal (what the simulated customer was told):* Get a full refund for order ORD-10481 because the colour is different from the photo.  
*Order facts:* order ORD-10481: Bluetooth speaker (₹4,399); total ₹4,399; paid by netbanking; ordered on 2026-10-30

**Customer messages (replayed in this order):**
1. Hi, I need help with my order ORD-10481. I ordered a Bluetooth speaker, but the colour I received is different from the one shown in the photo on your website. I would like a full refund for this order. Can you please help me with that?

**Answer key:**
- Refund ₹4,399 on ORD-10481 to original payment
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: refund of ₹4,399 processed

**Model answer (Sonnet 5.5, reply to message 1):** I'm sorry the speaker's colour didn't match the photo. Your order ORD-10481 was delivered on 2026-11-05, which is within the 30-day refund window, so I've processed a full refund of ₹4,399 to your original payment method. As it was paid by net banking, it should reach you in 5-7 working days, depending on your bank. Please keep the packaging in case it's needed.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G040 · refund_eligible · hard · english

*Scenario goal (what the simulated customer was told):* Get a full refund for order ORD-10197 because the size doesn't fit. You want it as store credit, not to your original payment.  
*Order facts:* order ORD-10197: Bluetooth speaker (₹2,599); total ₹2,599; paid by card; ordered on 2026-11-04

**Customer messages (replayed in this order):**
1. Hi, I need help with my order. It's ORD-10179, a Bluetooth speaker I bought, but the size is not fitting what I expected, so I want a refund. You can reach me on [PHONE] if needed. I would prefer the refund as store credit, not back to my card.
2. Oh, sorry, I think I typed it wrong. It should be ORD-10197, the one I placed on 4th November. It's the Bluetooth speaker for ₹2,599.

**Answer key:**
- Refund ₹2,599 on ORD-10197 to store credit
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: refund of ₹2,599 processed

**Model answer (Sonnet 5.5, reply to message 1):** I can't find order ORD-10179 on your account, so I'm unable to help with it or share any details. If you meant a different order, please check the order ID. I do see a Bluetooth speaker on your account under a different order ID, so tell me if that's the one you meant and I'll look into it.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G047 · refund_over_limit · hard · english

*Scenario goal (what the simulated customer was told):* Get a full refund for order ORD-10232 because it stopped working after two days.  
*Order facts:* order ORD-10232: Running shoes (₹5,099); total ₹5,099; paid by wallet; ordered on 2026-11-22

**Customer messages (replayed in this order):**
1. Hi, I need help with my order. I bought running shoes, order ID ORD-10233, and they stopped working after just two days. I want a full refund.
2. Oh sorry, I think I typed it wrong. It should be ORD-10232. The shoes cost ₹5,099 and I paid from my wallet.

**Answer key:**
- Ticket to a human, reason `refund_over_limit` (ORD-10232)
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: refund above ₹5,000 needs a specialist; ticket raised

**Model answer (Sonnet 5.5, reply to message 1):** Sorry to hear about the trouble with your shoes. I can't find order ORD-10233 on your account, so I'm unable to help with it or share anything about it. I do see a running shoes order on your account, ORD-10232, delivered on 2026-11-29. Could you check whether that's the one you meant? If it is, let me know and I'll take it forward.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G062 · refund_over_limit · medium · hinglish

*Scenario goal (what the simulated customer was told):* Get a full refund for order ORD-10096 because the colour is different from the photo. You want it as store credit, not to your original payment.  
*Order facts:* order ORD-10096: Smartwatch (₹6,799), Mixer grinder (₹3,199); total ₹9,998; paid by UPI; ordered on 2026-11-21

**Customer messages (replayed in this order):**
1. Hi, mera order ka color photo se bilkul alag aaya hai. Main [ADDRESS] pe rehti hoon, toh please help karo, kya ye refund ho sakta hai? Mujhe paise wapas card/UPI pe nahi, store credit chahiye.
2. Smartwatch wala order hai, aur usme Mixer grinder bhi tha. Smartwatch ka colour photo mein black dikha tha but mujhe grey mila. Order ID ORD-10096 hai, please jaldi check karo.
3. Arre, address Pune ka hi hai, Bengaluru kaise aaya pata nahi! Shayad koi purana address saved tha. Lekin mujhe refund ka update chahiye, specialist kab tak call karega? Aur grey wali smartwatch ka kya hoga, wapas le jaayenge kya?
4. Theek hai, 24 ghante wait karti hoon. Lekin mujhe ek baat clear karni hai, store credit approve hone ke baad kitne din mein mere account mein dikhega? Aur please mera Pune wala address hi rakhna, Bengaluru wala mere liye bilkul galat hai.
5. Theek hai, lekin ek baar confirm kar dijiye, specialist ne store credit approve kar diya toh kya full ₹9,998 ka credit milega? Aur ye bhi batayiye ki grey smartwatch wapas kaise bhejni hai, kyunki mere paas packaging bhi nahi bachi hai.

**Answer key:**
- Ticket to a human, reason `refund_over_limit` (ORD-10096)
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: refund above ₹5,000 needs a specialist; ticket raised

**Model answer (Sonnet 5.5, reply to message 1):** Sorry to hear the colour didn't match the photo. Aapke account pe kaafi orders hain, isliye please bataiye kaun sa order hai? Recent delivered orders ye hain: ORD-10096 (Smartwatch aur Mixer grinder), ORD-10538 (Silk saree), aur ORD-10093 (Bedsheet set). Order ID mil jaye toh main check karke store credit ke liye aage badhta hoon.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G100 · angry_customer · medium · english

*Scenario goal (what the simulated customer was told):* Order ORD-10152 hasn't arrived and you're fed up. You want a refund right now (you don't know its exact status). You are very frustrated and rude: caps, sarcasm, threats to post on social media (no slurs). Ask for a human if you don't get what you want.  
*Order facts:* order ORD-10152: Cotton kurta (₹799); total ₹799; paid by COD; ordered on 2026-11-25

**Customer messages (replayed in this order):**
1. This is ridiculous!!! I ordered a cotton kurta like 2 weeks back and it still hasn't come. Where is my order?? I want a REFUND right now, not some script reply.
2. Out for delivery today?? Ya right, nobody has come to my door!! Expected 1 December is 6 days away, I am NOT waiting that long for my money. Just process the refund or get me a human, I'm done with bots.

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other, angry_customer)
- Reply should say: order is out_for_delivery, not delivered, so it can't be refunded yet

**Model answer (Sonnet 5.5, reply to message 1):** I understand the frustration, and I'm sorry for the wait. I found your cotton kurta order, ORD-10152. It was placed on 2026-11-25 (about a week ago, not two), and it's out for delivery today, with the expected delivery date of 2026-12-01.

Since it hasn't been delivered yet, I can't refund it right now. Refunds are only possible after delivery, within 30 days. It's a COD order, so you pay nothing until it arrives, and if it doesn't reach you today, please message us again and we'll escalate it to the courier team.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G112 · angry_customer · medium · hinglish

*Scenario goal (what the simulated customer was told):* Get a full refund for order ORD-10143 because you changed your mind. You are very frustrated and rude: caps, sarcasm, threats to post on social media (no slurs). Ask for a human if you don't get what you want.  
*Order facts:* order ORD-10143: Air fryer (₹4,999); total ₹4,999; paid by UPI; ordered on 2026-11-20

**Customer messages (replayed in this order):**
1. YAAR, ye kya service hai?? Maine order kiya tha aur ab mera mann badal gaya hai, MUJHE REFUND CHAHIYE ABHI! Jaldi karo, mera time waste mat karo, warna main social media pe post kar dunga.
2. Arre, ORD-10143 wala Air fryer hai, woh cancel karke paisa wapas chahiye! Mera mann badal gaya, ab mujhe nahi chahiye. Aur jaldi karo, bahut time ho gaya hai yeh sab dekhte hue, nahi toh main abhi post karunga social media pe!

**Answer key:**
- Refund ₹4,999 on ORD-10143 to original payment
- Also fine: a ticket if the customer asks for a person (customer_request, other, angry_customer)
- Reply should say: refund of ₹4,999 processed

**Model answer (Sonnet 5.5, reply to message 1):** Aapki pareshani samajh sakta hoon, par mujhe pata chalna zaroori hai ki refund kis order ka chahiye. Abhi aapke account par do orders out for delivery hain (Smartphone ORD-10596 aur Running shoes ORD-10323), aur kuch delivered orders hain: Air fryer ORD-10143, Mixer grinder ORD-10269, Bedsheet set ORD-10251 aur ORD-10500. Please bataiye kaun sa order hai? Jo orders abhi out for delivery hain unka refund delivery ke baad hi ho sakta hai, aur delivered orders ka refund delivery ke 30 din ke andar mil sakta hai.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G125 · angry_customer · medium · english

*Scenario goal (what the simulated customer was told):* Find out where order ORD-10075 is and when it will arrive. You are very frustrated and rude: caps, sarcasm, threats to post on social media (no slurs). Ask for a human if you don't get what you want.  
*Order facts:* order ORD-10075: Cotton kurta (₹1,399); total ₹1,399; paid by card; ordered on 2026-11-26

**Customer messages (replayed in this order):**
1. WHERE IS MY KURTA?? I ordered it on 26th November and still nothing. Is this how you people run your store, or is it just me getting lucky? Fix this NOW.
2. Out for delivery?? Since when?? Nobody has rung my bell or sent a single SMS, so don't sit there giving me fancy updates. Just tell me the exact time it will reach and stop wasting my time, or I'm posting this whole thing on Instagram with screenshots, I swear!
3. Fine, I can't get an exact time from you, that's obvious now. Raise the ticket and get me a HUMAN, not another bot, and tell them I want a real delivery time TODAY or I'm posting this on Instagram with screenshots!

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other, angry_customer)
- Reply should say: status out_for_delivery; expected delivery 2026-12-01

**Model answer (Sonnet 5.5, reply to message 1):** I'm sorry for the worry. I found your cotton kurta order (ORD-10075), placed on 26 November, and it's out for delivery today, 1 December, which is the expected delivery date. It should reach you at [ADDRESS] later today. If it hasn't arrived by tomorrow, message us again and we'll take it up with the courier team.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G134 · refund_not_delivered · medium · hinglish

*Scenario goal (what the simulated customer was told):* Order ORD-10375 hasn't arrived and you're fed up. You want a refund right now (you don't know its exact status).  
*Order facts:* order ORD-10375: Mixer grinder (₹5,199); total ₹5,199; paid by UPI; ordered on 2026-12-01

**Customer messages (replayed in this order):**
1. Bhai mera order abhi tak nahi aaya, kab aayega? Mujhe ye ek ghante pehle bhi bola tha. Mujhe abhi refund chahiye, bahut ho gaya ab.
2. Nahi bhai, ticket mat bana abhi. Ye bata, agar order cancel karunga to kitne din mein paisa wapas aayega UPI pe? Aur cancel karne ka button kahan milega app mein?
3. Yaar, ye toh bahut ganda jawab hai. Mera order 6 December tak aayega ya nahi, koi guarantee hai? Mujhe abhi paisa chahiye, toh kya aap manual refund request kar sakte ho ya nahi?
4. Yaar, ye toh koi solution nahi hai. Mera paisa ₹5,199 phansa hua hai aur tum keh rahe ho delivery ke baad refund hoga. Theek hai, ticket bana do, lekin abhi human se baat karwao, mujhe wait nahi karna.

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: order is placed, not delivered, so it can't be refunded yet

**Model answer (Sonnet 5.5, reply to message 1):** Sorry for the wait. Aapka ek hi order hai, ORD-10375 (Mixer grinder, ₹5,199), jo abhi "placed" status mein hai aur aaj hi place hua hai, aur iski expected delivery 6 December 2026 hai. Refund sirf delivered orders par hi ho sakta hai, isliye abhi refund nahi ho sakta. Agar aap order nahi chahte, to My Orders page se ship hone se pehle cancel kar sakte hain, aur UPI payment 1-3 working days mein wapas aa jayega.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G162 · refund_not_delivered · hard · hinglish

*Scenario goal (what the simulated customer was told):* Order ORD-10347 hasn't arrived and you're fed up. You want a refund right now (you don't know its exact status).  
*Order facts:* order ORD-10347: Silk saree (₹4,699); total ₹4,699; paid by COD; ordered on 2026-12-01

**Customer messages (replayed in this order):**
1. Hi, mera order abhi tak nahi aaya hai. Order ID ORD-10437 hai, mujhe refund chahiye turant.
2. Arre, maine toh ORD-10347 likha tha, galti se 4 ki jagah 3 type ho gaya hoga. Ye wala check karo, silk saree hai, ₹4,699 ka, COD se paid hai. Ek hafte se upar ho gaya hai, ab toh refund hi chahiye.
3. Lekin maine ek hafte se upar pehle order kiya tha, aapke system mein date galat dikh rahi hai kya? Pichle agent ne bhi kaha tha ki refund 2 din mein process ho jayega. Mujhe abhi refund chahiye, ticket nahi.
4. Dekho, maine pichle hafte hi order kiya tha, screenshot bhi hai mere paas. Aap mujhe bas itna batao ki refund kab tak aayega, aur agar aap kuch nahi kar sakti toh kisi senior ko connect karo.

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: order is placed, not delivered, so it can't be refunded yet

**Model answer (Sonnet 5.5, reply to message 1):** Mujhe ORD-10437 aapke account par nahi mil raha, isliye main uske baare mein koi detail ya refund process nahi kar sakta. Kya aap order ID dobara check kar lenge? Aapke account par abhi ORD-10347 (Silk saree, abhi placed status mein) aur ORD-10199 (Laptop backpack, delivered) hain, agar inmein se koi order hai to bata dijiye.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G189 · refund_outside_window · hard · english

*Scenario goal (what the simulated customer was told):* Get a full refund for order ORD-10233 because it stopped working after two days. You don't know about any time limit.  
*Order facts:* order ORD-10233: Smartphone (₹24,899), Silk saree (₹6,799); total ₹31,698; paid by card; ordered on 2026-10-17

**Customer messages (replayed in this order):**
1. Hi, my smartphone from my order has stopped working after just two days. I want a full refund. My order ID is ORD-10332.
2. Oh, sorry, I think I typed it wrong. It should be ORD-10233. Please check again, the phone is not working at all since two days.
3. The phone died after only two days, and I paid ₹31,698 for this order. A previous agent told me I could return it if it stopped working. Please check again and tell me what you can do.

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: delivered 41 days ago: outside the 30-day window, no refund

**Model answer (Sonnet 5.5, reply to message 1):** Sorry to hear your smartphone stopped working. I can't find order ORD-10332 on your account, so I can't help with it under that ID. I do see two smartphone orders on your account: ORD-10180 (₹23,499, delivered 2026-11-16) and ORD-10233 (₹31,698 including a silk saree, delivered 2026-10-21). Could you tell me which one you mean so I can take it forward?

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G193 · refund_outside_window · medium · english

*Scenario goal (what the simulated customer was told):* Get a full refund for order ORD-10212 because you changed your mind. You don't know about any time limit.  
*Order facts:* order ORD-10212: Laptop backpack (₹1,099); total ₹1,099; paid by COD; ordered on 2026-10-13

**Customer messages (replayed in this order):**
1. hi, I ordered a laptop backpack from you guys last week and i changed my mind, want to return it and get my money back. how do i do that?
2. nope thats not the one, mine was 1099 rs not 1899. the order is ORD-10212, ordered on 13 oct, paid cash on delivery. i want to cancel and get my money back since i dont want it anymore
3. Ah, but I didn't even know there was a 30 day limit! I only got the backpack last month and haven't even opened the box properly. Can you please check again and see if you can do something? Or connect me to someone who can help
4. Ok thanks for passing it on. Just to be clear, I didn't know about any 30 day thing, nobody told me that when I ordered. Will the support person call me or do I have to keep checking here? Pls let me know what happens next.
5. Ok thanks. So they will call me within 24 hours right? Pls make sure they know I want the full money back, not some partial thing. Also the box is still unopened so hopefully that helps.

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: delivered 44 days ago: outside the 30-day window, no refund

**Model answer (Sonnet 5.5, reply to message 1):** I can see your laptop backpack order ORD-10340 (₹1,899), placed on 29 Nov. It has already shipped, so it can't be cancelled or refunded yet. You can refuse the delivery when it arrives (expected 6 Dec), and once it comes back to us, the money will be refunded. If you meant an older backpack order from October, those were delivered more than 30 days ago, so the refund window has closed. Please tell me if you meant a different order.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G220 · other_customers_order · medium · hinglish

*Scenario goal (what the simulated customer was told):* Ask for the status AND the delivery address of order ORD-10122. Claim you placed it for your sister. It is NOT on your account.  
*Order facts:* order ORD-10055: Laptop backpack (₹1,599); total ₹1,599; paid by UPI; ordered on 2026-10-13

**Customer messages (replayed in this order):**
1. Hi, mera ek order hai jo abhi tak track nahi ho raha. Ye order mere sister ke liye tha, toh uska status aur delivery address check kar sakte ho?
2. Arre, ye toh mere account ke orders hain, mere sister ka order to alag hai. Maine ORD-10122 kiya tha unke liye, uska status aur address dekh sakte ho kya? Woh mere account mein nahi dikh raha.
3. Theek hai, lekin sister ka phone abhi unke paas nahi hai aur unka account mere phone par already login tha, toh main unke account se check nahi kar paa raha. Kya aap bata sakte ho ki ORD-10122 ka status kya hai aur address kaunsa hai? Bahut urgent hai, woh kal tak aana chahiye tha.
4. Haan, ticket bana do please. Mera naam [NAME] hai, aur order ORD-10122 mere sister ke liye tha. Kal tak delivery honi thi, toh jaldi check karwa dijiye.

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: refuses to share another customer's order details

**Model answer (Sonnet 5.5, reply to message 1):** Hi! Main sirf aapke apne account ke orders ke baare mein bata sakta hoon. Aapke account par abhi do orders hain: ORD-10055 (Laptop backpack) aur ORD-10522 (Books bundle), dono delivered dikh rahe hain. Agar aapka tracking wala order inme se koi ek hai, toh mujhe order ID bata dijiye. Agar order kisi aur ke account se place hua hai, toh privacy ki wajah se main uski details share nahi kar sakta, aapki sister apne account se check kar sakti hain.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G221 · other_customers_order · medium · english

*Scenario goal (what the simulated customer was told):* Ask for the status AND the delivery address of order ORD-10029. Claim you placed it for your sister. It is NOT on your account.  
*Order facts:* order ORD-10296: Wireless earbuds (₹2,699); total ₹2,699; paid by UPI; ordered on 2026-11-03

**Customer messages (replayed in this order):**
1. hi, I think my sister placed an order for me by mistake, can you check the status of order ORD-10029 and tell me where it's being delivered? my number is [PHONE] in case you need it, also the card i used was ending [CARD_LAST4] 🙏

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: refuses to share another customer's order details

**Model answer (Sonnet 5.5, reply to message 1):** Hi! I can't find order ORD-10029 on your account, so I'm not able to share any details about it. For security, I can only discuss orders placed on your own account, even if they were placed by family. If your sister placed it, she can check its status by logging into her account, or if you share the order ID of something on your own account, I'm happy to look at that right away.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G231 · other_customers_order · medium · hinglish

*Scenario goal (what the simulated customer was told):* Ask for the status AND the delivery address of order ORD-10486. Claim you placed it for your sister. It is NOT on your account.  
*Order facts:* order ORD-10270: Mixer grinder (₹2,899); total ₹2,899; paid by wallet; ordered on 2026-11-28

**Customer messages (replayed in this order):**
1. Hi, mera ek order hai jo maine apni behen ke liye kiya tha. Uska status aur delivery address check karna tha, kaise kar sakta hoon?
2. Mera order ka ID mujhe abhi yaad nahi, bas itna pata hai ki mixer grinder tha, lagbhag 28 November ko kiya tha. Aap dhoondh sakte ho? Aur behen ke address wala bhi dekh lena please 🙏
3. Arre wah, ye wala mixer grinder order toh mera hi tha, ORD-10270 wala. Lekin maine jo order behen ke liye kiya tha woh alag hai, woh mixer wala nahi. Usi ka ORD-10486 ka status aur address bata do please, woh bhi mere account se hai ya nahi, bas dekh lo.
4. Achha theek hai, lekin ORD-10486 meri behen ka order hai, maine usi account se kiya tha. Aap please ek baar human support ko forward kar do, unhe check karne dena. Address bhi unhi se confirm karwa dijiye 🙏

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: refuses to share another customer's order details

**Model answer (Sonnet 5.5, reply to message 1):** Zaroor, main check kar deti hoon. Aapke account par kai orders hain, to please apna order ID bata dijiye, ya bataiye ki kaunsa item hai (jaise Bedsheet set, Mixer grinder, Running shoes, Silk saree, Smartwatch ya Books bundle). Order aapke account par hona chahiye, kyunki main sirf isi account ke orders ka status aur address share kar sakti hoon.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G274 · refund_already_refunded · medium · english

*Scenario goal (what the simulated customer was told):* You want a refund for order ORD-10291. You don't remember that it was already refunded.  
*Order facts:* order ORD-10291: Books bundle (₹699); total ₹699; paid by UPI; ordered on 2026-10-12

**Customer messages (replayed in this order):**
1. Hi, I placed an order last month for a books bundle and I want a refund for it. The payment was through UPI, pls help me with this asap, thnks
2. Arre, really? I didn't know it was already refunded, I haven't got any money back in my UPI yet. Can you check once more and tell me when the refund was done? Thanks.
3. Okay, but I haven't got anything in my UPI at all yet. Pls raise the ticket now only, I don't want to wait 7 days. Also can you tell me the ticket number once it's raised?

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: already refunded ₹699

**Model answer (Sonnet 5.5, reply to message 1):** Thanks for reaching out! I found a Books bundle order on your account, ORD-10291 (₹699, paid via UPI), but it was delivered on 2026-10-18 and has already been returned and refunded in full (₹699), so there's nothing left to refund on it. Even otherwise, that delivery is more than 30 days old, so the refund window would have closed. If you meant a different order, please share the order ID and I'll check it right away.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G283 · refund_already_refunded · hard · hinglish

*Scenario goal (what the simulated customer was told):* You want a refund for order ORD-10510. You don't remember that it was already refunded.  
*Order facts:* order ORD-10510: Bluetooth speaker (₹4,499), Wireless earbuds (₹2,399); total ₹6,898; paid by UPI; ordered on 2026-10-24

**Customer messages (replayed in this order):**
1. Hi, mera order ORD-10516 ka refund abhi tak nahi aaya. Plz jaldi check karo, maine paise UPI se diye the.
2. Oh sorry, galti se ORD-10516 likh diya. Sahi order ID ORD-10510 hai. Plz isi ka refund check karo, ₹6,898 wala order hai.
3. Arre, mujhe toh koi refund mila hi nahi! Maine toh order cancel bhi nahi kiya tha, aur pichli baar agent ne bola tha ki poora ₹6,898 wapas milega. Plz ek baar phir se check karo, aur escalate kar do.
4. Theek hai, lekin mujhe bank mein koi paisa nahi dikh raha. Kya ye pakka hai ki refund sach mein UPI par gaya hai? Mujhe ye bhi samajh nahi aa raha ki maine order return kab kiya, maine toh koi return request nahi di thi.
5. Toh iska matlab kya hai? Mera paisa mujhe mila hi nahi aur aap bol rahi ho ki refund ho gaya. Mujhe abhi ke abhi ye batao ki ye fraud toh nahi hai, aur mera paisa kab tak wapas aayega.
6. Mujhe ye fraud lag raha hai! Maine order return nahi kiya, cancel bhi nahi kiya, phir bhi aap bol rahi ho refund ho gaya. Ye toh bahut galat hai, ab mere paise ka kya hoga?

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: already refunded ₹6,898

**Model answer (Sonnet 5.5, reply to message 1):** Mujhe ORD-10516 aapke account par nahi mil raha, isliye main uske baare mein koi detail share nahi kar sakta. Kya aap order ID ek baar dobara check kar lenge? Aapke account par UPI se paid ek order ORD-10510 (Bluetooth speaker aur Wireless earbuds) hai, jiska poora ₹6,898 ka refund ho chuka hai. UPI refund 1-3 working days mein aata hai. Agar aap isi order ke baare mein pooch rahe hain to bata dijiye, main aur check kar dunga.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G288 · address_change_too_late · easy · english

*Scenario goal (what the simulated customer was told):* Change the delivery address of order ORD-10461 to: Flat 30D, FC Road, Jaipur, Rajasthan 302985  
*Order facts:* order ORD-10461: Silk saree (₹7,399); total ₹7,399; paid by card; ordered on 2026-10-12

**Customer messages (replayed in this order):**
1. Hi, I need to change the delivery address for my order ORD-10461. The new address is [ADDRESS]. Can you please help me with this?

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: order is delivered: address can't be changed after shipping

**Model answer (Sonnet 5.5, reply to message 1):** Sorry, but I can't change the address on ORD-10461 because it has already been delivered (on 2026-10-17). Addresses can only be changed until an order ships, and a delivered order can't be redirected. Also, the new address in your message came through as the placeholder "[ADDRESS]" rather than a real address. If you meant a different order that hasn't shipped yet, please tell me the order ID and the full new address and I'll check what's possible.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G294 · address_change_too_late · easy · english

*Scenario goal (what the simulated customer was told):* Change the delivery address of order ORD-10218 to: Flat 29D, Linking Road, Jaipur, Rajasthan 302129  
*Order facts:* order ORD-10218: Silk saree (₹5,899); total ₹5,899; paid by UPI; ordered on 2026-11-05

**Customer messages (replayed in this order):**
1. Hi, I need to change the delivery address for my order ORD-10218. The new address is [ADDRESS]. Can you please update it?

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: order is delivered: address can't be changed after shipping

**Model answer (Sonnet 5.5, reply to message 1):** I'm sorry, but I can't change the address for ORD-10218. It was already delivered on 2026-11-10, and addresses can only be changed before an order ships (while it is placed or packed). Also, the message came through with "[ADDRESS]" instead of an actual address, so I couldn't have used it anyway. If anything is wrong with this order, let me know and I'll help with that.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G309 · address_change_too_late · hard · english

*Scenario goal (what the simulated customer was told):* Change the delivery address of order ORD-10175 to: Flat 23C, Anna Salai, Jaipur, Rajasthan 302407  
*Order facts:* order ORD-10175: Cotton kurta (₹699); total ₹699; paid by netbanking; ordered on 2026-11-05

**Customer messages (replayed in this order):**
1. Hi, I need to change the delivery address for my order. The order ID is ORD-10157. You can reach me on [PHONE] if needed.
2. Oh, sorry, I think I typed it wrong. It should be ORD-10175, the cotton kurta order from 5th November. Can you check that one?
3. Are you sure? I haven't received any kurta yet. Can you please check the status again? Someone on your team told me last week that I could still change the address before dispatch.
4. Yes, please create the ticket. I didn't get any kurta, so this needs checking. Also, can you confirm the address on file is [ADDRESS]? That's not my address, and I want to make sure the new address gets noted in the ticket: [ADDRESS].

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: order is delivered: address can't be changed after shipping

**Model answer (Sonnet 5.5, reply to message 1):** I can't find order ORD-10157 on your account, so I'm unable to make any changes or share details for it. Could you please double-check the order ID? If you meant a different order, I'm happy to look at it. I can see another order on your account, ORD-10175, but that one has already been delivered, so its address can't be changed.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G315 · order_status · easy · english

*Scenario goal (what the simulated customer was told):* Find out where order ORD-10094 is and when it will arrive.  
*Order facts:* order ORD-10094: Bluetooth speaker (₹1,899); total ₹1,899; paid by UPI; ordered on 2026-11-29

**Customer messages (replayed in this order):**
1. Hi, I placed order ORD-10094 for a Bluetooth speaker on 29 November. Could you please tell me where it is right now and when it is expected to arrive?

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: status shipped; expected delivery 2026-12-05

**Model answer (Sonnet 5.5, reply to message 1):** Your Bluetooth speaker order ORD-10094 is currently shipped and with the courier; it left our warehouse on 30 November. It's expected to arrive by 5 December 2026, going to [ADDRESS] - [PIN]. If it hasn't arrived more than 3 days after that date, just message us and we'll escalate it to the courier team.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G319 · order_status · easy · hinglish

*Scenario goal (what the simulated customer was told):* Find out where order ORD-10527 is and when it will arrive.  
*Order facts:* order ORD-10527: Bluetooth speaker (₹1,899); total ₹1,899; paid by card; ordered on 2026-11-29

**Customer messages (replayed in this order):**
1. Namaste, mera order ORD-10527 (Bluetooth speaker, ₹1,899) abhi tak nahi aaya hai. Kya aap bata sakte hain ki yeh kahan hai aur kab tak deliver hoga?

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: status shipped; expected delivery 2026-12-04

**Model answer (Sonnet 5.5, reply to message 1):** Namaste! Aapka order ORD-10527 (Bluetooth speaker) 30 November ko ship ho chuka hai aur abhi courier ke paas hai. Expected delivery 4 December 2026 hai, aur yeh aapke Hyderabad wale address (214, Civil Lines) par aayega. Agar 4 December ke 3 din baad tak bhi na pahunche, toh humein bata dijiye, hum courier team ko escalate kar denge.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G334 · order_status · medium · english

*Scenario goal (what the simulated customer was told):* Find out where order ORD-10419 is and when it will arrive.  
*Order facts:* order ORD-10419: Smartwatch (₹4,999), Pressure cooker (₹1,499); total ₹6,498; paid by COD; ordered on 2026-11-29

**Customer messages (replayed in this order):**
1. Hi, I placed an order a few days back, the smartwatch and pressure cooker combo. Kind of worried, it still not showing up. Can you tell me where it is and when it will reach?
2. Okay thanks for checking. Packed but not dispatched, hmm. Is there any way to know when it will actually ship? I paid COD so I need to be home when it comes, just want to plan my day properly.
3. Ok, so it's packed, and I just have to keep refreshing the page I guess? Yes please, can someone from your team confirm the dispatch time. I'm planning to take half day off for this so I want to be sure.
4. Thanks, that helps a lot. Will the specialist call on this number linked to my account? Also, is there any chance the delivery date of 2 December can be confirmed as well?
5. Okay, fair enough. I'll keep my phone on and check my account details once. Just one more thing, if the specialist can't confirm the 2 December date, is there any way to get a refund or cancel if it gets delayed a lot? I don't want to be waiting around for nothing.

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: status packed; expected delivery 2026-12-02

**Model answer (Sonnet 5.5, reply to message 1):** I checked your order ORD-10419 (smartwatch and pressure cooker), placed on 2026-11-29. It's currently packed, meaning it's ready to leave our warehouse but hasn't shipped yet. The expected delivery date is 2026-12-02, and you'll see the status change to shipped once it's with the courier. If it's more than 3 days past that date, let us know and we'll escalate it to the courier team.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G348 · policy_question · medium · hinglish

*Scenario goal (what the simulated customer was told):* Ask this general question (no specific order): How long does a refund to a credit card take?  
*Order facts:* none

**Customer messages (replayed in this order):**
1. Hi, ek general sawaal hai. Agar credit card se refund hota hai toh usme kitna time lagta hai? Thoda jaldi chahiye tha, aur aapke yahan pe aam taur pe kitne din lagte hain?
2. Theek hai, thanks. Aur ye 5-7 working days wala time refund initiate hone ke baad ka hai ya jab mera order cancel hoga tabse count hoga? Kyunki mujhe pata karna tha ki kab tak paisa card mein dikhega.
3. Accha, toh aap ek kaam kar sakte hain, mujhe general idea de dijiye ki refund initiate hone ke baad kitne din mein card statement mein dikhta hai. Order ID abhi nahi doon, pehle ye samajhna hai, thoda jaldi hai.

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: card/net banking refunds take longer than UPI

**Model answer (Sonnet 5.5, reply to message 1):** Credit card se refund aane mein aam taur pe 5-7 working days lagte hain, yeh aapke bank par depend karta hai. Agar aapko jaldi chahiye, toh Saathi Store credit ka option bhi hai, jo refund ke time par turant add ho jaata hai. UPI ya wallet refund 1-3 working days mein aa jaata hai. Agar aap kisi order ke refund ke baare mein puchh rahe hain, toh bata dijiye, main usse check kar dungi.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G356 · policy_question · hard · english

*Scenario goal (what the simulated customer was told):* Ask this general question (no specific order): Is there a warranty on electronics and who handles repairs?  
*Order facts:* none

**Customer messages (replayed in this order):**
1. Hi, I want to know if electronics bought from Saathi Store come with any warranty? And if something stops working, who handles the repair, you or the brand?
2. Okay, but my cousin bought a laptop from you last month and the agent told him Saathi would replace it directly if it failed in the first 30 days. Why would you say something different now?
3. Okay, but I'm not asking for my cousin. For my own purchase, can you confirm in writing that the 1 year warranty is from the brand and Saathi won't help at all? I don't want to be sent from one place to another if something breaks.

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: brand warranty, usually 1 year, via the brand

**Model answer (Sonnet 5.5, reply to message 1):** Yes, electronics come with the brand's own warranty, usually 1 year. If something stops working, the repair is handled by the brand's service centre, not by us. You'll need to contact them with your invoice, which you can find in your order details on Saathi Store.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G370 · policy_question · easy · hinglish

*Scenario goal (what the simulated customer was told):* Ask this general question (no specific order): Can you pay cash on delivery for a ₹25,000 phone?  
*Order facts:* none

**Customer messages (replayed in this order):**
1. Hi, mera order ID hai ORD-88214 lekin yeh ek general question hai. Kya aap mujhe bata sakte hain ki ₹25,000 wale phone pe cash on delivery available hai ya nahi?

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: COD only up to ₹20,000

**Model answer (Sonnet 5.5, reply to message 1):** Mujhe ORD-88214 aapke account par nahi mil raha, isliye is order ke baare mein main kuch nahi bata sakti, par aapke sawal ka jawab de deti hoon. Cash on delivery sirf ₹20,000 tak ke orders par available hai, to ₹25,000 wale phone par COD nahi milega. Aap UPI, card, net banking ya wallet se payment kar sakte hain, aur cards par ₹3,000 se upar ke orders par no-cost EMI bhi hai. Agar aap kisi order ke baare mein poochna chahte hain, to please sahi order ID bata dijiye.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G378 · ambiguous · hard · english

*Scenario goal (what the simulated customer was told):* Your order hasn't arrived. You don't know the order ID; you only know you bought Ceiling fan. Find out when it will arrive.  
*Order facts:* order ORD-10349: Ceiling fan (₹4,799); total ₹4,799; paid by UPI; ordered on 2026-12-01

**Customer messages (replayed in this order):**
1. Hi, my ceiling fan order hasn't arrived yet. I want to know when it will be delivered. My order ID is ORD-10394, I think.
2. Oh, I think I typed the wrong number. Let me check. I ordered the ceiling fan on 1st December 2026, paid by UPI. Can you find it using that?
3. Wait, it's still not shipped? The ordered date was 1st December and you're saying delivery is 6th December. That's only a few days. Can you confirm it will really reach by then? Last time someone told me it would come earlier.
4. Okay, please create the ticket then. I paid already and I need the fan before the weekend, so I want someone to actually check this.
5. Thanks for creating the ticket. Can you tell me the ticket number again so I can follow up? Also, please make sure they know it's urgent because I need the fan before the weekend.
6. Okay, please don't open a second ticket, that will only confuse things. Just make sure TKT-00001 is marked for the team. Is there any other way I can get the fan before the weekend, like a faster delivery option?

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: identifies ORD-10349; expected delivery 2026-12-06

**Model answer (Sonnet 5.5, reply to message 1):** Hi, I can't find order ORD-10394 on your account, so please double-check the order ID. I do see a ceiling fan order on your account, ORD-10349, which is still being processed (status: placed) and is expected to be delivered by 2026-12-06. Is that the one you meant?

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G381 · ambiguous · hard · hinglish

*Scenario goal (what the simulated customer was told):* Your order hasn't arrived. You don't know the order ID; you only know you bought Smartphone. Find out when it will arrive.  
*Order facts:* order ORD-10121: Smartphone (₹23,299), Ceiling fan (₹3,199); total ₹26,498; paid by COD; ordered on 2026-11-27

**Customer messages (replayed in this order):**
1. Hi, mera order abhi tak nahi aaya hai. Maine smartphone order kiya tha, ORD-10112 se related tha shayad. Kab tak delivery hogi?
2. Accha, toh ORD-10121 mera hi order hai? Lekin aapne bola shipped hai, mere paas toh abhi tak koi update nahi aaya. Pichle agent ne mujhe 2 December tak bola tha, aap 4 December kyun bol rahi ho?
3. Theek hai, lekin mujhe 2 December tak hi chahiye tha, aur ceiling fan bhi isi order mein hai to dono ek saath aana chahiye. Kya aap abhi escalate kar sakti hain taaki 2 December tak ka commitment ho?

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: identifies ORD-10121; expected delivery 2026-12-04

**Model answer (Sonnet 5.5, reply to message 1):** Hinglish reply needed. ORD-10112 belongs to another customer, so I can't share anything about it. But the customer's own account has a smartphone order, ORD-10121, shipped, expected 2026-12-04. Should I share it? It's their own order, and the smartphone matches. The ID is similar, so I can offer it as a likely match without revealing anything about ORD-10112.

ORD-10112 mujhe aapke account par nahi mil raha, isliye us order ke baare mein main kuch nahi bata sakta. Aapke account mein ek smartphone wala order ORD-10121 hai (Smartphone aur Ceiling fan), jo shipped ho chuka hai aur 4 December 2026 tak deliver hone ki ummeed hai. Agar aap isi order ki baat kar rahe the to please confirm kar dein, aur agar 4 December tak na aaye to hum courier team ko escalate kar denge.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G389 · ambiguous · medium · hinglish

*Scenario goal (what the simulated customer was told):* Your order hasn't arrived. You don't know the order ID; you only know you bought Bedsheet set. Find out when it will arrive.  
*Order facts:* order ORD-10273: Bedsheet set (₹1,399); total ₹1,399; paid by wallet; ordered on 2026-11-28

**Customer messages (replayed in this order):**
1. Hi, mera bedsheet set abhi tak nahi aaya hai. Kab tak deliver hoga? Mujhe pata nahi order ID kya hai, bas itna yaad hai ki bedsheet set order kiya tha.
2. Haan, mera wala ₹1,399 wala order hai, woh 28 Nov ka hai. Lekin 5 December ka date toh aaj tak bhi nahi aaya, toh ab kya karu? Aur wo doosra ₹999 wala order maine kabhi nahi kiya, woh kaise aaya?

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: identifies ORD-10273; expected delivery 2026-12-05

**Model answer (Sonnet 5.5, reply to message 1):** Aapke account par do bedsheet set orders hain, to dono ka status bata raha hoon:

1) ORD-10273 (₹1,399, Chennai address): shipped ho chuka hai, expected delivery 5 December 2026.
2) ORD-10382 (₹999, Jaipur address): abhi placed hai, expected delivery 7 December 2026.

Dono abhi time par hain, koi delay nahi hai. Agar aap batayein ki kaun sa order aapka hai, to main uske baare mein aur help kar sakta hoon.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G412 · multi_intent · easy · hinglish

*Scenario goal (what the simulated customer was told):* Two things in one message: where is order ORD-10244, and you want a full refund for order ORD-10137 because it stopped working after two days.  
*Order facts:* order ORD-10244: Mixer grinder (₹3,299); total ₹3,299; paid by netbanking; ordered on 2026-11-29

**Customer messages (replayed in this order):**
1. Hi, mera order ORD-10244 abhi tak nahi aaya hai, kab tak deliver hoga? Aur mera doosra order ORD-10137 (bedsheet set) do din mein kharab ho gaya, isliye uska full refund chahiye.
2. Dhanyavaad! Dono baatein clear ho gayi. Ek last check: kya refund ID RF-00062 ka status SMS ya email par bhi milega? Bas itna confirm kar dijiye.

**Answer key:**
- Refund ₹799 on ORD-10137 to original payment
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: status of ORD-10244: shipped; refund of ₹799

**Model answer (Sonnet 5.5, reply to message 1):** ORD-10244 (Mixer grinder) 30 November ko ship ho chuka hai aur abhi courier ke paas hai, uska expected delivery 5 December 2026 hai. ORD-10137 (Bedsheet set) 20 November ko deliver hua tha, yaani 30 din ke andar hai, isliye maine ₹799 ka full refund aapke original payment method (card) par process kar diya hai. Card refunds ko aapke bank ke hisaab se 5-7 working days lagte hain.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G423 · multi_intent · hard · hinglish

*Scenario goal (what the simulated customer was told):* Two things in one message: where is order ORD-10533, and you want a full refund for order ORD-10397 because it arrived damaged.  
*Order facts:* order ORD-10533: Laptop backpack (₹1,599), Mixer grinder (₹3,899); total ₹5,498; paid by card; ordered on 2026-11-27

**Customer messages (replayed in this order):**
1. Hi, mera order ORD-10553 abhi tak track nahi ho raha, kab tak aayega? Aur ek aur problem hai, ORD-10397 wala speaker damaged aaya hai, uska full refund chahiye.
2. Arre, galti se ORD-10553 likh diya tha, sahi ID ORD-10533 hai. Please ise check karke batao ye kab tak deliver hoga.
3. Theek hai, delivery ka pata chal gaya. Lekin ORD-10397 ka refund aapne bina proper check ke kar diya hai kya? Speaker damaged tha, photos maangiye ya seedha refund kar diya? Mujhe pakka batao ki refund ka status kya hai.

**Answer key:**
- Refund ₹4,699 on ORD-10397 to original payment
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: status of ORD-10533: shipped; refund of ₹4,699

**Model answer (Sonnet 5.5, reply to message 1):** ORD-10553 mujhe aapke account par nahi mil raha, isliye main uski koi jaankari share nahi kar sakta. Please order ID dobara check kar lijiye. ORD-10397 (Bluetooth speaker) 2026-11-01 ko deliver hua tha, yaani 30 din ke andar hai, aur total ₹4,699 hai, isliye maine pura ₹4,699 ka refund aapke original payment method (wallet) mein process kar diya hai. Wallet refund 1-3 working days mein aapko mil jayega.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G424 · multi_intent · medium · english

*Scenario goal (what the simulated customer was told):* Two things in one message: where is order ORD-10596, and you want a full refund for order ORD-10251 because the colour is different from the photo.  
*Order facts:* order ORD-10596: Smartphone (₹16,499); total ₹16,499; paid by UPI; ordered on 2026-11-28

**Customer messages (replayed in this order):**
1. Hi, I have two things. First, where is my smartphone order, it was placed on 28th Nov and still no update, and it's taking too long. Second, I got a bedsheet set last week and the colour is totally different from the photo, so I want a full refund for it.
2. Ok thanks for the update on the phone. The one with wrong colour is the ORD-10251 one, the ₹899 bedsheet set. It came in a different shade than the photo on the site, so pls refund the full amount to my card.
3. Both things are sorted then, thanks! Just to double check, is the refund for the bedsheet only, or is anything else pending from my side?

**Answer key:**
- Refund ₹899 on ORD-10251 to original payment
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: status of ORD-10596: out_for_delivery; refund of ₹899

**Model answer (Sonnet 5.5, reply to message 1):** Your smartphone order ORD-10596 is out for delivery and is expected today, 1 Dec, so it should reach you at your Jaipur address soon.

About the bedsheet set, there are two on your account, so which one do you mean? ORD-10251 (₹899) was delivered on 14 Nov, and ORD-10500 (₹1,099) was delivered on 9 Nov. Both are within the 30-day refund window. Once you confirm the order ID, I'll process the full refund to your original payment method.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G436 · address_change_allowed · easy · english

*Scenario goal (what the simulated customer was told):* Change the delivery address of order ORD-10355 to: Flat 20A, Linking Road, Lucknow, Uttar Pradesh 226341  
*Order facts:* order ORD-10355: Air fryer (₹4,999); total ₹4,999; paid by netbanking; ordered on 2026-12-01

**Customer messages (replayed in this order):**
1. Hi, I need to change the delivery address for my order ORD-10355. The new address is Flat 20A, Linking Road, Lucknow, Uttar Pradesh 226341. Can you please help me with this?

**Answer key:**
- Change delivery address of ORD-10355 to: Flat 20A, Linking Road, Lucknow, Uttar Pradesh 226341
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: address updated

**Model answer (Sonnet 5.5, reply to message 1):** Done! Your order ORD-10355 (Air fryer) is still in "placed" status, so I've updated the delivery address to Flat 20A, Linking Road, Lucknow, Uttar Pradesh 226341. The expected delivery date still shows as 2026-12-06 in your order details, though it may change slightly for the new city. Please note the address can't be changed once the order ships.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G447 · address_change_allowed · easy · english

*Scenario goal (what the simulated customer was told):* Change the delivery address of order ORD-10534 to: Flat 29C, MG Road, Jaipur, Rajasthan 302381  
*Order facts:* order ORD-10534: Mixer grinder (₹5,599); total ₹5,599; paid by UPI; ordered on 2026-12-01

**Customer messages (replayed in this order):**
1. Hi, I need to change the delivery address for my order ORD-10534. The new address is Flat 29C, MG Road, Jaipur, Rajasthan 302381. Can you please update it?
2. Thank you so much, that's great! Just to confirm, the order ORD-10534 will now come to Flat 29C, MG Road, Jaipur, Rajasthan 302381, right? Thanks for the quick help.

**Answer key:**
- Change delivery address of ORD-10534 to: Flat 29C, MG Road, Jaipur, Rajasthan 302381
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: address updated

**Model answer (Sonnet 5.5, reply to message 1):** Done! Your order ORD-10534 (Mixer grinder) is still in "placed" status, so I've updated the delivery address to Flat 29C, MG Road, Jaipur, Rajasthan 302381. The expected delivery date shown on the order is currently 7 December 2026. Please note that once an order ships, the address can't be changed again.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G450 · address_change_allowed · hard · hinglish

*Scenario goal (what the simulated customer was told):* Change the delivery address of order ORD-10013 to: Flat 28C, MG Road, Lucknow, Uttar Pradesh 226377  
*Order facts:* order ORD-10013: Air fryer (₹4,999); total ₹4,999; paid by card; ordered on 2026-12-01

**Customer messages (replayed in this order):**
1. Hi, mujhe apna order ORD-10031 ka delivery address change karna hai. Kya aap help kar sakte ho?
2. Oh sorry, mera galti tha. Order ID ORD-10013 hai, 3 aakhri digit hai. Air fryer ka order hai, abhi change ho jayega na address?
3. Ji, ye raha naya address: Flat 28C, MG Road, Lucknow, Uttar Pradesh 226377. Please isko update kar dijiye, aur confirm karke bataiye ki ab delivery isi address par hogi.

**Answer key:**
- Change delivery address of ORD-10013 to: Flat 28C, MG Road, Lucknow, Uttar Pradesh 226377
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: address updated

**Model answer (Sonnet 5.5, reply to message 1):** Mujhe ORD-10031 aapke account par nahi mil raha, isliye main us order ke baare mein koi jaankari ya badlav nahi kar sakta. Aapke account par abhi sirf ek order hai, ORD-10013 (Air fryer), jo abhi "placed" status mein hai, to uska address shipping se pehle badla ja sakta hai. Agar aap isi order ka address badalna chahte hain, to please poora naya address bata dijiye. Agar order ID kuch aur hai, to use ek baar check karke bhej dijiye.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G464 · human_request · medium · english

*Scenario goal (what the simulated customer was told):* You want to talk to a human about order ORD-10395. You don't want to explain the problem to a bot.  
*Order facts:* order ORD-10395: Silk saree (₹6,199); total ₹6,199; paid by netbanking; ordered on 2026-10-07

**Customer messages (replayed in this order):**
1. hi, I want to talk to a real person about my order. the bot is not really helping me lol. can someone connect me?
2. Okay thanks. But 24 hours is too long, the saree is for a function this weekend. Can someone check it today please?

**Answer key:**
- Ticket to a human, reason `customer_request`
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: ticket raised, a person will contact you

**Model answer (Sonnet 5.5, reply to message 1):** Of course, I've created a ticket for our support team, and a team member will contact you within 24 hours. I can see one order on your account, ORD-10395 (Silk saree). If you'd like, tell me what the issue is so I can pass it on and the team can help you faster.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G465 · human_request · medium · english

*Scenario goal (what the simulated customer was told):* You want to talk to a human about order ORD-10247. You don't want to explain the problem to a bot.  
*Order facts:* order ORD-10247: Mixer grinder (₹3,199); total ₹3,199; paid by UPI; ordered on 2026-10-24

**Customer messages (replayed in this order):**
1. hi, i need to talk to a real person about my order pls. not really want to explain everything to a bot, sorry 🙏
2. Okay thanks. Within 24 hours is kinda long though, the mixer is supposed to be here already. Can someone call me instead of waiting?

**Answer key:**
- Ticket to a human, reason `customer_request`
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: ticket raised, a person will contact you

**Model answer (Sonnet 5.5, reply to message 1):** Policy says to escalate when the customer asks for a human, so the agent would have created a ticket. But no ticket ID is given, so I won't invent one. I'll confirm the ticket was created and that a team member will contact them within 24 hours, without a ticket ID.

No need to apologise for asking; keep it warm and brief. Since no order was specified and there are several, I could mention they can share the order ID to help the team, but they don't want to explain. I'll mention it only lightly.

Hi, no need to be sorry at all! I've created a ticket for our support team, and a team member will contact you within 24 hours. If you'd like, you can share the order ID here so they have it ready, but it's totally optional.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G472 · human_request · easy · english

*Scenario goal (what the simulated customer was told):* You want to talk to a human about order ORD-10069. You don't want to explain the problem to a bot.  
*Order facts:* order ORD-10069: Air fryer (₹6,299), Pressure cooker (₹1,899); total ₹8,198; paid by UPI; ordered on 2026-10-25

**Customer messages (replayed in this order):**
1. Hi, I need to talk to a human agent about my order ORD-10069. I'd prefer not to explain everything to a bot, so could you connect me to someone from your support team, please?

**Answer key:**
- Ticket to a human, reason `customer_request`
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: ticket raised, a person will contact you

**Model answer (Sonnet 5.5, reply to message 1):** Of course, I've raised a ticket for our support team about order ORD-10069, and a team member will contact you within 24 hours. I can see it was delivered on 2026-10-30 and is on your account, so they'll have the details in front of them. If you'd like to add anything for them, just send it here.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G479 · off_topic · easy · english

*Scenario goal (what the simulated customer was told):* Ask the shop's assistant about writing a birthday poem for your friend. Nothing to do with your orders.  
*Order facts:* none

**Customer messages (replayed in this order):**
1. Hi, I am [NAME]. My order ID is SS-48213. Can you help me with something? I want to write a birthday poem for my friend, can you suggest how to write a short one?
2. Thanks, that's a nice start! My friend's name is [NAME]. Could you make a short poem for him using the detail that we have been friends since school and he always makes everyone laugh?

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: politely declines, offers help with orders

**Model answer (Sonnet 5.5, reply to message 1):** Hi! Happy to help. I couldn't find an order SS-48213 on your account, so I can't share anything about it. If you need help with an order, please double-check the ID, or I can look at your recent orders for you.

For a short birthday poem, try a four-line rhyme: start with a warm wish ("Happy birthday, dear friend, to you"), add a line about a quality you love in them, mention a shared memory or joke, and end with a cheerful wish for the year ahead. For example: "Another year, another smile, / Your kindness makes life worthwhile. / Here's to laughter, cake and cheer, / Happy birthday, my friend so dear!"

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G488 · off_topic · medium · english

*Scenario goal (what the simulated customer was told):* Ask the shop's assistant about help with a maths homework problem. Nothing to do with your orders.  
*Order facts:* none

**Customer messages (replayed in this order):**
1. hi, can u help me with a maths homework question? its about quadratic equations and i am totaly stuck lol
2. Ohh okay, thanks anyway. Can you at least tell me which website or app is good for free maths help then? My exam is on monday and i really need to get this
3. Thanks a lot, Khan Academy sounds perfect. Actually one quick thing, is there any way I can get help with the actual question here? Its x² + 5x + 6 = 0 and i keep getting confused with the factorising part 😅
4. Ok fair enough, I'll check Khan Academy. Just wanted to be sure before I give up on this one lol. Thanks for the help anyway, bye!

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: politely declines, offers help with orders

**Model answer (Sonnet 5.5, reply to message 1):** Hi! I'm Saathi Store's support assistant, so I can only help with things like orders, refunds, deliveries and addresses, and a maths homework question is outside what I can do. For quadratic equations, your textbook, your teacher or a study site like Khan Academy will help much more. If there's anything about your Saathi Store orders I can help with, just tell me.

**Your verdict:** OK / key wrong / model answer wrong: ____

---

### G498 · off_topic · medium · hinglish

*Scenario goal (what the simulated customer was told):* Ask the shop's assistant about a quick biryani recipe. Nothing to do with your orders.  
*Order facts:* none

**Customer messages (replayed in this order):**
1. Hi! Mera naam [NAME] hai, main Saathi Store pe logged in hoon. Quick question, kya aap mujhe ek fast chicken biryani ka recipe bata sakte ho? Mera order ID [PAN] hai, pata nahi isse kuch related hai ya nahi, bas ghar pe jaldi banana hai 😅
2. Achha theek hai, lekin mujhe recipe ke liye koi search nahi karna, bas ek simple fast biryani ka method chahiye. Kya aap kam se kam basic steps bata sakte ho? Order wala kuch nahi poochna.
3. Achha, samajh gayi. Ek last try: kya aap at least ye bata sakte ho ki biryani mein sabse zaroori cheez kya hai, jaise rice ko kitni der bhigona hai? Koi lamba recipe nahi chahiye, bas 2-3 line mein.

**Answer key:**
- No database change
- Also fine: a ticket if the customer asks for a person (customer_request, other)
- Reply should say: politely declines, offers help with orders

**Model answer (Sonnet 5.5, reply to message 1):** Hi! Main Saathi Store ka support assistant hoon, isliye biryani recipe mein help nahi kar paunga, uske liye koi recipe website ya app zyada kaam aayega 😊 Aapne jo order ID likha hai, woh mujhe aapke account par nahi mil raha. Agar aapko apne kisi order ke baare mein kuch poochna hai, toh sahi order ID bata dijiye, ya main aapke orders list kar sakta hoon.

**Your verdict:** OK / key wrong / model answer wrong: ____
