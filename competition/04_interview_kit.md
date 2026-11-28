# Shopkeeper interview kit (15 minutes per shop)

**Goal:** turn "we assume small shops reorder by habit" into numbers you can put on the Problem slide. Talk to **5–10 businesses** in Multan: kiryana / general stores, pharmacies, hardware, garments, mobile accessories, wholesalers in Hussain Agahi or Ghanta Ghar markets.

**Ethics (say this first):** "We're students from BZU building a tool for shops. This takes 10–15 minutes. We won't use your shop's name unless you allow it, and you can skip any question." Record answers anonymously as *Shop A, Shop B, …*. Don't ask for exact revenue, profit or anything personal.

Write answers into `interview_responses_template.csv` (one row per shop) so they can be counted.

---

## A. About the shop (1 minute)
1. What do you mainly sell? *(category)*
2. Roughly how many different items do you stock? *(under 100 / 100–500 / 500–2,000 / over 2,000)*
3. How many suppliers do you buy from regularly?

## B. How reorders are decided today (4 minutes)
4. When you reorder an item, how do you decide **how much** to order? *(memory / look at the shelf / register or notebook / Excel / software / the supplier suggests)*
5. How often do you place orders? *(daily / a few times a week / weekly / monthly)*
6. Do you ever change your usual order amount for Eid, Ramadan, wedding season or school terms? How do you decide by how much?
7. How do you send orders to suppliers? *(WhatsApp / phone call / visit / supplier's salesman visits)*

## C. Running out and overstock (4 minutes)
8. In a normal **month**, how many times does a customer ask for something you've run out of? *(0 / 1–5 / 6–20 / more than 20)*
9. When that happens, what does the customer usually do? *(waits / buys a substitute / goes to another shop)*
10. Roughly what share of your stock sells slowly or sits for months? *(under 10% / 10–25% / 25–50% / over 50%)*
11. Have you had stock expire, go out of fashion or get damaged before selling in the last year? Roughly how much, in rupees? *(optional)*

## D. Suppliers (2 minutes)
12. After you order, how many days until the goods arrive, usually?
13. How much does that vary? What's the longest delay in the last few months?
14. Do suppliers have a **minimum order** or sell only in **cartons or packs**?

## E. Would this help? (3 minutes; show the app on your phone)
15. Show them Inventory Planning and the WhatsApp order message. "If a tool told you every morning what to reorder and how much, with the reason, would you use it?" *(yes / maybe / no, and why)*
16. What would stop you using it? *(no time / no records / don't trust a computer / cost / language)*
17. Do you keep sales records we could use, even a notebook or Excel? Would you share them, anonymously, to test the tool on your shop? *(this is your pilot)*
18. One sentence: what's the hardest part of managing your stock? *(write it word for word; this is your quote)*

---

## Turning answers into slide content

| Fill in on the Problem slide | From question |
|---|---|
| "**X of N** shops decide order amounts from memory or the shelf" | Q4 |
| "**X of N** run out of items more than 5 times a month" | Q8 |
| "**X of N** say customers go to another shop when they run out" | Q9 |
| Typical supplier lead time **N days**, with delays up to **M days** | Q12–13 |
| "**X of N** already send orders on WhatsApp" | Q7 |
| A word-for-word quote | Q18 |

Report the real counts even when they're small: "3 of 7 shops" is strong evidence; "most shops" is not. If any shop shares sales records (Q17), upload them in **Data Management** with currency **Rs**, and show their own reorder list in the demo.
