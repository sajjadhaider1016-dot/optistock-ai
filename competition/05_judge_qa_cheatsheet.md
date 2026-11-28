# Judge Q&A cheat sheet

One-breath answers first, then a back-up number if they push. Every number is from benchmark v3 (`research/experiments/benchmark_uci_top50_v3.json`).

---

**1. "Are these savings real?"**
No, and we say so on every page. Demand is **real** (541,909 UK retail transactions). Costs, lead times and stock levels are stated assumptions, so the costs are **simulated**. What is real is the *comparison*: every policy faced the same demand and the same delays. A shop can replace every assumption with its own numbers in one upload.

**2. "What is actually new here?"**
The safety stock. The textbook formula assumes smooth, bell-shaped demand and delivered **75.8 %** service against a 95 % target. We size it from **blocks of real consecutive days** with the supplier delay sampled, plus the renewal-theory **undershoot**. That delivered **90.5 %** at **21.5 % lower** simulated cost (per product p = 0.008).

**3. "Why not 95 %?"**
The test half-year contains the Christmas surge; no method built from past data can foresee a surge that isn't in its history. On **steady** demand it reaches **93.5–96.9 %**. We report the gap instead of tuning it away.

**4. "Why did machine learning lose?"**
About 300 days of lumpy, item-level data: random forest and gradient boosting **over-forecast by 15–32 %** and came last. None of the 6 models beat "repeat yesterday" on pooled error (WAPE 0.969). The lesson: measuring **uncertainty** correctly mattered more than a fancier forecast.

**5. "How do you know there's no data leakage?"**
Backtests train only on data before each cut-off; features use strictly past days; the simulator re-estimates only from days already "lived". All three are enforced by **automated tests** that change future data and check that past decisions don't move.

**6. "Is the comparison fair?"**
Every policy gets the **identical** demand, starting stock, sampled supplier delays and costs (common random numbers). Re-running the benchmark reproduced every shared number **exactly**, and a notebook recomputes the statistics independently.

**7. "Why an optimizer, and why that one?"**
A budget and shelf space are shared across products, and suppliers sell in packs with minimums, so it's a whole-number allocation problem. It's a mixed-integer program solved with **HiGHS** in about **0.3 s** for 60 products, with a greedy fallback flagged if the solver fails.

**8. "Have you validated the problem with real shops?"** *(our weakest point; answer honestly)*
*If you have done interviews:* "We spoke to **N** Multan shops: **X** decide order amounts from memory, **Y** run out more than 5 times a month." Quote one.
*If not:* "Not yet. The interview kit and pilot plan are ready, with success criteria fixed in advance. The tool takes a shop's own Excel file today, so a pilot needs no extra development."

---

**Other quick ones**
- **Fill rate vs cycle service level?** Cycle service = share of reorder cycles with no stockout; fill rate = share of demand served. Different numbers; we report both.
- **Why not MAPE?** It divides by zero on days with no sales, which are common here. We use WAPE, MASE, MAE, RMSE and bias.
- **Can it handle rupees?** Yes: datasets carry their currency; a shop's upload defaults to Rs with local cost assumptions.
- **How do shops send the order?** Exactly as they do now: one tap opens WhatsApp with the purchase-order message ready, optionally to the supplier's number.
- **Is it secure?** Argon2 password hashing, httpOnly session cookies, each business's data walled off on the server (tested), rate limiting, validated uploads.
- **What's next?** A pilot with 2–3 Multan shops, Eid and Ramadan as calendar effects once local data exists, and an Urdu interface.
