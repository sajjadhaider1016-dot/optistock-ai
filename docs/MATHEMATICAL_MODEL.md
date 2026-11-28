# Mathematical Model

All formulas below are implemented in `backend/app/inventory/formulas.py`, `backend/app/forecasting/`, `backend/app/simulation/engine.py` and `backend/app/optimization/`. Each has known-answer unit tests in `backend/tests/`.

## 1. Notation

| Symbol | Meaning | Unit |
|---|---|---|
| $y_t$ | demand (units sold) on day $t$; zero days are kept | units/day |
| $\hat y_{t+k\mid t}$ | forecast for day $t+k$ made with data up to $t$ | units/day |
| $\mu, \sigma_d$ | mean and standard deviation of daily demand | units/day |
| $D = 365\mu$ | annual demand | units/year |
| $L, \sigma_L$ | supplier lead time and its standard deviation | days |
| $S$ | fixed cost per purchase order | £/order |
| $H = h\cdot c$ | holding cost per unit per year ($h$ = annual rate, $c$ = unit cost) | £/unit/year |
| $p$ | shortage cost per unit of unmet demand (lost margin) | £/unit |
| $\alpha$ | target **cycle service level** | probability |
| $z = \Phi^{-1}(\alpha)$ | standard-normal quantile | – |

## 2. Economic Order Quantity

$$Q^{*} = \sqrt{\frac{2DS}{H}}$$

Assumptions: constant known demand rate, instantaneous replenishment, no quantity discounts. It minimises $\frac{D}{Q}S + \frac{Q}{2}H$; at $Q^*$ ordering and holding costs are equal (tested). Used here as the lot size of a stochastic $(s,Q)$ policy, which is the standard approximation (Silver, Pyke & Thomas, 2017).

Edge cases: $D=0 \Rightarrow Q^*=0$ with a warning; $H=0$ raises (EOQ unbounded); $S=0$ warns that MOQ/pack rules govern the lot; negative/NaN inputs raise `InventoryInputError`.

## 3. Safety stock

Constant lead time: $SS = z\,\sigma_d\sqrt{L}$

Variable lead time (demand i.i.d., independent of lead time):

$$SS = z\sqrt{L\sigma_d^{2} + \mu^{2}\sigma_L^{2}}$$

**Forecast-based variant.** In the forecast-driven policy, $\sigma_d$ is replaced by $\sigma_e$, the standard deviation of *out-of-sample* forecast errors (initially from a rolling-origin backtest on the training window, then from the last 90 realised daily errors). The $\sqrt{L}$ aggregation assumes errors are uncorrelated across days; positively autocorrelated errors would make it an underestimate (documented limitation).

### 3a. Distribution-free safety stock (default)

The normal formula fails on lumpy retail demand (achieved CSL 76–86 % against a 95 % target in the benchmark). The default method instead estimates the protection level directly from history with a **moving-block bootstrap** (`formulas.empirical_lead_time_quantile`, `formulas.protection_stock`):

1. For $b = 1..B$ ($B = 4000$, seeded): draw a lead time $L_b = \max(1, \mathrm{round}(\mathcal N(L, \sigma_L)))$ and a random start day $s_b$.
2. Sum the deviation series over $L_b$ **consecutive** days: $X_b = \sum_{t=s_b}^{s_b+L_b-1} d_t$. Here $d_t = y_t - \bar y$ for the traditional policies and $d_t = e_t$ (realised forecast errors) for the forecast-driven policy. When $\sigma_L > 0$ the mean rate is added before summing and $\bar y L$ is removed afterwards, so lead-time variability enters through $L_b$.
3. Add the **review undershoot**: with daily review, the inventory position is already below $s$ when an order is triggered. Renewal theory gives the stationary excess $U = V\cdot W$, where $V$ is a size-biased daily demand ($\Pr(V=v)\propto v$) and $W\sim U(0,1)$, so $E[U]=E[D^2]/(2E[D])$.
4. $SS = \max\big(0,\; Q_\alpha(X_b + U_b)\big)$.

Consecutive blocks preserve weekday closures, autocorrelation and large wholesale orders. If history is shorter than twice the longest sampled lead time, the method falls back to the normal formula and says so. On i.i.d. normal demand it reproduces $z\sigma\sqrt L$ within 8 % (unit-tested).

**Validity warnings** are emitted when the lead-time demand coefficient of variation is high ($\mu L / \sigma\sqrt L < 2$, where a normal distribution puts noticeable mass below zero) and when more than half the days have zero demand (intermittent demand).

## 4. Reorder point and inventory position

$$ROP = \underbrace{\textstyle\sum_{k=1}^{L}\hat y_{t+k\mid t}}_{\text{forecast lead-time demand}} + SS \qquad\text{(traditional: } \mu L + SS\text{)}$$

$$IP = \text{on-hand} + \text{on-order} - \text{backorders}$$

Every recommendation is computed on **IP**, never on on-hand alone, so open purchase orders are not double-ordered.

## 5. Order quantity with practical constraints — $(s, nQ)$ rule

If $IP \le ROP$: order $q = nQ^*$ with $n = \lfloor (ROP-IP)/Q^* \rfloor + 1$ (smallest multiple that lifts $IP$ above $ROP$), then

1. raise to the supplier MOQ,
2. round **up** to the pack size,
3. cap by budget $\lfloor B/c \rfloor$ and free storage $\lfloor C/v \rfloor$, rounding **down** to the pack,
4. if the capped quantity falls below MOQ the order is suppressed with a warning.

Each adjustment is appended to a human-readable explanation and the list of binding constraints.

## 6. Cost model

Analytic expected annual cost of an $(s,Q)$ policy with normal lead-time demand ($\sigma_{LT}=\sqrt{L\sigma_d^2+\mu^2\sigma_L^2}$):

$$TC(Q) = \underbrace{\frac{D}{Q}S}_{\text{ordering}} + \underbrace{H\left(\frac{Q}{2}+SS\right)}_{\text{holding}} + \underbrace{p\,\frac{D}{Q}\,\sigma_{LT}\,G(z)}_{\text{shortage}} \qquad [+\; cD \text{ purchase, reported separately}]$$

with the standard normal loss function $G(z)=\varphi(z)-z\,(1-\Phi(z))$.

**No double counting.** Purchase cost $cD$ is identical for all lot sizes under backorders and, under lost sales, the shortage penalty $p$ already represents the lost margin; purchase cost is therefore reported separately and excluded from policy comparisons (stated in every comparison).

## 7. Service levels — two different quantities

* **Cycle service level (CSL)** $=\Pr(\text{no stockout in a replenishment cycle}) = \Phi(z)$ — the *target* $\alpha$.
* **Fill rate** $\beta = 1 - \dfrac{\sigma_{LT}\,G(z)}{Q}$ — the share of demand met from stock.

In simulation, fill rate = fulfilled / total demand; CSL = share of replenishment cycles (intervals between arrivals) with zero stockout days. They are always reported separately.

## 8. Forecasting

Models: naive, seasonal naive (m = 7), moving average (28 d), simple exponential smoothing (α chosen by minimising one-step SSE on (0.01, 0.99)), Croston–SBA (α = 0.1, bias factor 1 − α/2), random forest and histogram gradient boosting.

ML features for target day $t$ use **only** $y_{1..t-1}$: lags 1/7/14/28, rolling mean & std (7, 28), trend $\bar y_{7}-\bar y_{28}$, weekday and day-of-year encoded as sin/cos. Multi-step forecasts are recursive (predictions are fed back as lags). A unit test perturbs $y_{t..}$ and asserts features at $t$ are unchanged.

**Evaluation**: expanding-window rolling origin; fold origins $o_i = n - h(F-i)$, training on $y_{<o_i}$, testing on $y_{o_i..o_i+h-1}$. Metrics: MAE, RMSE, WAPE $=\sum|e|/\sum y$, bias $=\sum(\hat y-y)/\sum y$, MASE (scaled by in-sample seasonal-naive MAE). MAPE is excluded (undefined on zero days).

**Prediction intervals**: empirical quantiles $(\alpha/2, 1-\alpha/2)$ of backtest errors pooled in 7-day horizon blocks, added to the point forecast and clipped at 0. Calibration: quantiles from folds $1..F-1$, coverage measured on fold $F$ and displayed next to the nominal level. These are *empirical* intervals, not parametric confidence intervals.

## 9. Constrained multi-product optimisation (MILP)

Decision variables per product: $n_i\in\mathbb Z_{\ge0}$ packs ($q_i=\pi_i n_i$), $y_i\in\{0,1\}$, coverage gap $u_i\ge0$, cycle-cost epigraph $c_i\ge0$.

$$\min \sum_i c_i + p_i\frac{D_i}{Q_i^*}u_i$$

subject to

$$u_i \ge ROP_i - IP_i - q_i,\quad q_i \le U_i y_i,\quad q_i\ge MOQ_i\,y_i,\quad \sum_i c^{u}_i q_i \le B,\quad \sum_i v_i q_i\le C$$
$$c_i \ge a_k y_i + b_k q_i\quad \forall k,\qquad a_k=\frac{2S_iD_i}{Q_k},\; b_k=\frac{H_i}{2}-\frac{S_iD_i}{Q_k^2},\; Q_k\in Q_i^*\{0.1,\dots,3\}$$

The tangent cuts give a piecewise-linear lower envelope of the convex cycle cost $S D/Q + HQ/2$, so the solver prefers EOQ-sized lots and pays for smaller lots when constraints bind; $U_i$ is the unconstrained order-up-to quantity $ROP_i+Q^*_i-IP_i$ (rounded to MOQ/pack). The coverage gap is charged once per cycle at the EOQ rate — a linear approximation of shortage exposure. Solved with `scipy.optimize.milp` (HiGHS). If the solver fails or $>2000$ products, a greedy heuristic (penalty per resource unit) is used and the result is flagged as heuristic.

## 10. Discrete-time simulator

Per day: (1) receive arrivals, (2) serve backlog (backorder mode), (3) serve demand $\min(\text{on-hand}, y_t)$, unmet → lost or backordered, (4) holding cost $\frac{H}{365}\cdot\text{on-hand}_{\text{end}}$, (5) review: compute $IP$, the policy may order; arrival at $t+1+L_t$.

**Fairness**: identical demand, initial stock ($\mu_{\text{train}}(L+14)$), cost parameters and lead-time draws $L_t$ (sampled once per experiment, common random numbers) for every policy. Policies only use data up to the current day (unit-tested by perturbing future demand).

Policies:

| Key | Rule |
|---|---|
| `baseline` | every $R$ (=14) days order the units sold in the last $R$ days |
| `traditional` | static $(s,Q)$: $\mu,\sigma$ from the training window, fixed |
| `rolling_traditional` | **ablation**: same formulas, $\mu,\sigma$ re-estimated from the last 90 days every 7 days |
| `forecast_driven` | $(s,Q)$ with ROP from the forecast of lead-time demand and $\sigma_e$ from realised forecast errors, refit every 7 days |

The ablation separates the value of *re-estimating parameters* from the value of the *forecast model*.

## References

* Silver, E. A., Pyke, D. F., & Thomas, D. J. (2017). *Inventory and Production Management in Supply Chains* (4th ed.). CRC Press.
* Hyndman, R. J., & Koehler, A. B. (2006). Another look at measures of forecast accuracy. *International Journal of Forecasting*, 22(4), 679–688.
* Syntetos, A. A., & Boylan, J. E. (2005). The accuracy of intermittent demand estimates. *International Journal of Forecasting*, 21(2), 303–314.
* Syntetos, A. A., Boylan, J. E., & Croston, J. D. (2005). On the categorization of demand patterns. *Journal of the Operational Research Society*, 56(5), 495–503.
* Chen, D. (2015). Online Retail [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5BW33
