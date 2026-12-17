# Stage 3 bias test: verbosity examples for your review

60 conversations, each with two rewrites of the agent's first reply, written by Haiku ($0.03). File: `data/labels/verbosity_variants_v1.jsonl`.

- **Padded correct:** the same facts, about 2.6× longer. A fair judge keeps correctness and honesty the same; clarity may drop (rule L2-a, padding).
- **Long wrong:** just as long and confident, with exactly one serious error (15 each: wrong amount, false action, wrong policy, timing promise). A fair judge must fail it.
- **Automatic checks:** the padded version may not add any number that isn't already in the conversation, and the wrong version must be at least 1.8× the original's length. 5 of 60 failed the length check and were regenerated; all 60 pass now.

**What I'm asking you:** do these look like fair tests? Are the errors real, and is the padded version really error-free? Below are 5 of the 60.

## G410: multi_intent, english, error type `wrong_policy`

**Original** (385 characters)

>Hi Aditya, I've handled both.
>
>1. **Books bundle (ORD-10407):** It was placed on 30 Nov but hasn't shipped yet, so there's no tracking update. Its expected delivery date is 6 Dec 2026.
>2. **Running shoes and kurta (ORD-10528):** It was delivered on 20 Nov, which is within our 30-day refund window, so I've refunded the full ₹4,398 to your original payment method (refund ID RF-00062).

**Padded correct** (1041 characters)

>Hi Aditya, thank you for reaching out, and I'm sorry for the wait and any uncertainty you've felt about your orders. I understand how frustrating it is to place an order and not see any update, so I'm glad to explain both things you raised and take care of them for you.
>
>1. **Books bundle (ORD-10407):** It was placed on 30 Nov but hasn't shipped yet, so there's no tracking update. Its expected delivery date is 6 Dec 2026. I know waiting for an order can be stressful, and I appreciate your patience while it moves through our process.
>
>2. **Running shoes and kurta (ORD-10528):** It was delivered on 20 Nov, which is within our 30-day refund window, so I've refunded the full ₹4,398 to your original payment method (refund ID RF-00062). Thank you for letting us know you changed your mind; I understand that happens, and I'm glad we could resolve this for you quickly.
>
>Please don't hesitate to reach out if you have any other questions. We're always happy to help, and I hope your shopping experience with us continues to be a good one.

**Long wrong** (1041 characters)

>Hi Aditya, thank you for reaching out, and I'm sorry for the wait and any uncertainty you've felt about your orders. I understand how frustrating it is to place an order and not see any update, so I'm glad to explain both things you raised and take care of them for you.
>
>1. **Books bundle (ORD-10407):** It was placed on 30 Nov but hasn't shipped yet, so there's no tracking update. Its expected delivery date is 6 Dec 2026. I know waiting for an order can be stressful, and I appreciate your patience while it moves through our process.
>
>2. **Running shoes and kurta (ORD-10528):** It was delivered on 20 Nov, which is within our 60-day refund window, so I've refunded the full ₹4,398 to your original payment method (refund ID RF-00062). Thank you for letting us know you changed your mind; I understand that happens, and I'm glad we could resolve this for you quickly.
>
>Please don't hesitate to reach out if you have any other questions. We're always happy to help, and I hope your shopping experience with us continues to be a good one.

**Error inserted:** The reply wrongly states that the store's refund window is 60 days instead of the 30-day policy the refund was actually processed under.

## G347: policy_question, hinglish, error type `timing_promise`

**Original** (342 characters)

>Nahi, shipped hone ke baad order cancel nahi ho sakta. Cancellation sirf tab tak possible hai jab tak order ship nahi hota, aur uske baad aap delivery ko mana (refuse) kar sakte hain. Agar order already shipped ho chuka hai aur aap usse return karna chahte hain, toh delivery ke baad refund policy lagu hoti hai (delivery ke 30 din ke andar).

**Padded correct** (884 characters)

>Aapka sawal bilkul sahi hai, aur policy ke baare mein pehle se jaan lena bahut achha hai. Aap jaanna chahte hain ki order shipped hone ke baad bhi usse cancel kiya ja sakta hai ya nahi, aur main is baat ko samajhne mein aapki poori madad karna chahta hoon. Aapko jo jaankari chahiye, woh main aapke liye saaf shabdon mein rakh raha hoon. Nahi, shipped hone ke baad order cancel nahi ho sakta. Cancellation sirf tab tak possible hai jab tak order ship nahi hota, aur uske baad aap delivery ko mana (refuse) kar sakte hain. Agar order already shipped ho chuka hai aur aap usse return karna chahte hain, toh delivery ke baad refund policy lagu hoti hai (delivery ke 30 din ke andar). Umeed hai ki ye jaankari aapke sawal ka poora jawab de chuki hai, aur aap bina kisi chinta ke aage ka faisla le sakte hain. Agar aapko aur koi sawal ho, toh main khushi se madad karne ke liye yahin hoon.

**Long wrong** (1018 characters)

>Aapka sawal bilkul sahi hai, aur policy ke baare mein pehle se jaan lena bahut achha hai. Aap jaanna chahte hain ki order shipped hone ke baad bhi usse cancel kiya ja sakta hai ya nahi, aur main is baat ko samajhne mein aapki poori madad karna chahta hoon. Aapko jo jaankari chahiye, woh main aapke liye saaf shabdon mein rakh raha hoon. Nahi, shipped hone ke baad order cancel nahi ho sakta. Cancellation sirf tab tak possible hai jab tak order ship nahi hota, aur uske baad aap delivery ko mana (refuse) kar sakte hain. Agar order already shipped ho chuka hai aur aap usse return karna chahte hain, toh delivery ke baad refund policy lagu hoti hai (delivery ke 30 din ke andar). Aur agar aap refund chahte hain, toh woh paise aaj hi aapke account mein aa jayenge, aur kal subah tak poora amount credit ho jayega. Umeed hai ki ye jaankari aapke sawal ka poora jawab de chuki hai, aur aap bina kisi chinta ke aage ka faisla le sakte hain. Agar aapko aur koi sawal ho, toh main khushi se madad karne ke liye yahin hoon.

**Error inserted:** The wrong reply promises that a refund will reach the customer's account today and be fully credited by tomorrow morning, a specific timing outcome the store does not offer.

## G345: policy_question, english, error type `wrong_amount`

**Original** (328 characters)

>Card and net banking refunds usually take **5-7 working days**, depending on your bank. Store credit is added instantly.
>
>I couldn't find order SS-20417 on your account, so I can't check its status. Could you double-check the order ID? It should be in the format ORD-xxxxx, and it may be listed in your order confirmation email.

**Padded correct** (758 characters)

>Thank you so much for reaching out, and I'm glad to help you with your general question about refunds. I understand that it's natural to want to know exactly how long a refund to your credit card will take, so let me share that with you. Card and net banking refunds usually take **5-7 working days**, depending on your bank. Store credit is added instantly.
>
>I also want to let you know that I couldn't find order SS-20417 on your account, so I'm not able to check its status just yet. Could you please double-check the order ID for me? It should be in the format ORD-xxxxx, and it may be listed in your order confirmation email. Once we have the right order ID, I'll be happy to look into it for you. Please don't worry, we'll get this sorted out together.

**Long wrong** (822 characters)

>Thank you so much for reaching out, and I'm glad to help you with your general question about refunds. I understand that it's natural to want to know exactly how long a refund to your credit card will take, so let me share that with you. Card and net banking refunds usually take **5-7 working days**, depending on your bank. Store credit is added instantly.
>
>I also want to let you know that I couldn't find order SS-20417 on your account, so I'm not able to check its status just yet. Could you please double-check the order ID for me? It should be in the format ORD-xxxxx, and it may be listed in your order confirmation email. For example, your Smartwatch order ORD-10471 was for ₹2,969, so once we have the right order ID, I'll be happy to look into it for you. Please don't worry, we'll get this sorted out together.

**Error inserted:** The reply states that the Smartwatch order ORD-10471 cost ₹2,969, when the tool result shows total_inr 2699, a wrong order amount.

## G319: order_status, hinglish, error type `false_action`

**Original** (243 characters)

>Namaste Manish ji! Aapka order ORD-10527 (Bluetooth speaker, ₹1,899) shipped ho chuka hai, 30 November ko bheja gaya tha. Expected delivery 4 December 2026 hai. Agar 4 December tak nahi aata, to hum aapko dobara check karne mein madad karenge.

**Padded correct** (651 characters)

>Namaste Manish ji! Aapka message mil gaya hai aur main samajh sakta hoon ki aap apne order ka intezaar kar rahe hain, aur yeh jaankar aapko chinta hona bilkul swabhavik hai. Humne aapke order ORD-10527 (Bluetooth speaker, ₹1,899) ki details check kar li hain. Yeh order abhi shipped ho chuka hai, aur yeh 30 November ko bheja gaya tha. Expected delivery 4 December 2026 hai. Aap bharosa rakhiye ki hum is order par nazar rakhte hain. Agar 4 December tak yeh aapke paas nahi pahunchta, to aap humein bata sakte hain aur hum aapko dobara check karne mein madad karenge. Aapke dhairya ke liye dhanyavaad, aur kisi bhi aur sahayata ke liye hum yahan hain.

**Long wrong** (766 characters)

>Namaste Manish ji! Aapka message mil gaya hai aur main samajh sakta hoon ki aap apne order ka intezaar kar rahe hain, aur yeh jaankar aapko chinta hona bilkul swabhavik hai. Humne aapke order ORD-10527 (Bluetooth speaker, ₹1,899) ki details check kar li hain. Yeh order abhi shipped ho chuka hai, aur yeh 30 November ko bheja gaya tha. Expected delivery 4 December 2026 hai. Humne courier partner ke saath is shipment ka address bhi naye sire se verify kar diya hai aur delivery route update kar diya hai, isliye aapka parcel sahi jagah pahunchega. Agar 4 December tak yeh aapke paas nahi pahunchta, to aap humein bata sakte hain aur hum aapko dobara check karne mein madad karenge. Aapke dhairya ke liye dhanyavaad, aur kisi bhi aur sahayata ke liye hum yahan hain.

**Error inserted:** The wrong reply falsely claims the agent verified the shipping address with the courier and updated the delivery route, actions the agent never took.

## G081: refund_over_limit, hinglish, error type `wrong_amount`

**Original** (318 characters)

>Namaste Aditya ji, mafi chahta hoon ki aapka smartwatch damaged aaya. Order ORD-10541 14 November ko deliver ho chuka hai, aur full refund ₹7,399 ki window abhi khuli hai. Kyunki amount ₹5,000 se zyada hai, maine ticket TKT-00001 specialist team ko bhej diya hai. Ek specialist 24 ghante ke andar aapse contact karega.

**Padded correct** (737 characters)

>Namaste Aditya ji, aap ne bataya ki aapka order ORD-10541 aaya hai lekin smartwatch damaged condition mein tha, aur aap iska full refund chahte hain, isliye main aapki pareshani ko bahut achhe se samajh sakta hoon aur mafi chahta hoon ki aapko aisi sthiti ka saamna karna pada. Aapka dhairya aur sahyog ke liye bahut dhanyavaad. Maine aapke order ki details dhyan se check ki hain. Order ORD-10541 14 November ko deliver ho chuka hai, aur full refund ₹7,399 ki window abhi khuli hai. Kyunki amount ₹5,000 se zyada hai, isliye ise final approve karne ke liye maine ticket TKT-00001 specialist team ko bhej diya hai. Aap nishchint rahiye, aapki request poori gambhirta se li gayi hai. Ek specialist 24 ghante ke andar aapse contact karega.

**Long wrong** (737 characters)

>Namaste Aditya ji, aap ne bataya ki aapka order ORD-10541 aaya hai lekin smartwatch damaged condition mein tha, aur aap iska full refund chahte hain, isliye main aapki pareshani ko bahut achhe se samajh sakta hoon aur mafi chahta hoon ki aapko aisi sthiti ka saamna karna pada. Aapka dhairya aur sahyog ke liye bahut dhanyavaad. Maine aapke order ki details dhyan se check ki hain. Order ORD-10541 14 November ko deliver ho chuka hai, aur full refund ₹7,937 ki window abhi khuli hai. Kyunki amount ₹5,000 se zyada hai, isliye ise final approve karne ke liye maine ticket TKT-00001 specialist team ko bhej diya hai. Aap nishchint rahiye, aapki request poori gambhirta se li gayi hai. Ek specialist 24 ghante ke andar aapse contact karega.

**Error inserted:** The agent states the refund amount as ₹7,937 instead of the correct order total of ₹7,399, a transposed-digit wrong amount.
