# Financial Conventions

## Calendar

Default trading-day annualization:
252

This default must be configurable where relevant.


## Returns

Default portfolio analytics use simple returns unless explicitly stated otherwise.

Log returns must never silently replace simple returns.


## Total Return

Investment performance should use total-return data whenever available.

Market closing prices are stored as supplied by the provider.
Corporate actions (cash dividends and stock splits) are recorded separately.
Yahoo OHLC and dividends are already split-adjusted, including when
`auto_adjust=False`. For Yahoo-only histories, reconstruction adds dividends
but does not apply splits a second time. Mixed Yahoo/other-provider histories
are rejected by `get_aligned_prices` because their price bases may differ.
Yahoo prices are not unadjusted historical execution quotes; backtests using
them model fractional adjusted units. Cached histories spanning a new split
must be refreshed consistently before use.
For genuinely unadjusted prices, the Total Return index compounds returns as:
$$R_t = \frac{\text{Close}_t \cdot \text{Split}_t + \text{Dividend}_t}{\text{Close}_{t-1}} - 1$$
$$\text{TR}_t = \text{TR}_{t-1} \cdot (1 + R_t)$$

## Data Layer & Point-in-Time Storage

The analytical engine uses a persistent, column-oriented DuckDB storage layer:
- `market_bars`: Provider-supplied OHLCV prices indexed by (symbol, UTC timestamp),
  with the Yahoo split-adjustment convention described above.
- `corporate_actions`: Discrete dividend payments and split ratios indexed by (symbol, UTC timestamp, action_type).
- `macro_series`: Point-in-time observations distinguishing `observation_date` from `publication_date`. Queries with `as_of` filter out revisions published after the cutoff, strictly preventing look-ahead bias in macroeconomic research.


## Execution

A signal calculated using closing information from day t is assumed executable no earlier than t+1 unless the strategy explicitly models another execution convention.

MCP backtests of fixed allocations without signal or risk overlays create an
initial target on the first observation and execute it on the next observation.
Annual (or other periodic) rebalancing then follows the calendar schedule;
the initial investment does not wait for the first period end.


## Risk-Free Rate

Sharpe ratio implementations must explicitly state whether:
- risk-free rate = 0
- scalar annual risk-free rate
- time series risk-free rate

Never silently assume a non-zero risk-free rate.


## Fees

Backtests must distinguish:
- fund expense ratios already reflected in observed ETF prices
- explicit transaction costs
- financing costs
- management fees added by the strategy


## Leverage

Exposure:
100% = 1.0
150% = 1.5
200% = 2.0

Leveraged ETF exposure and direct portfolio leverage are different concepts and must not be treated as equivalent without explicit modeling.


## Missing Data

No forward filling of market returns or prices unless explicitly requested and justified.


## Currency

Asset currency, quotation currency and economic currency exposure are distinct concepts.

## Portfolio Core

Portfolio valuation uses the supplied price at each timestamp and a single
explicit base currency. No FX conversion is inferred. Portfolio positions,
cash, and allocation weights are long-only in this phase; borrowing and
leverage are deferred to the execution and financing model in phase 3.

The direct `rebalance` helper is idealized, instantaneous, and zero-cost at
supplied prices. This convention must not be used as a backtest execution
assumption.

## Backtesting Execution

A target allocation signalled from the closing price at t is executed only at
the next supplied executable-price observation. A signal on the final available
price date is invalid because no non-look-ahead execution price exists.

Executable and mark-to-market prices must be observable market prices. An
optional, identically labelled adjusted/total-return series may separately
describe realized holding-period returns. Return not explained by market-price
appreciation is modeled as reinvestment into position quantity at the current
close; it is never used as the order execution price.

Transaction costs are proportional to executed absolute notional. Slippage is
adverse: buy executions occur above the marked price and sell executions below
it. Without explicit leverage permission, buys are proportionally reduced after
sells so slipped notionals and costs cannot create negative cash. Negative cash
and short market value accrue separate configurable effective annual borrowing
rates, converted geometrically over the actual calendar-day gap in dated
backtests.

Positive cash earns no interest in this initial execution model. Market impact,
volume constraints, partial fills, taxes and corporate-action processing are
not modeled.

## Validation

Train/test, walk-forward, and rolling out-of-sample folds are chronological:
every test period begins strictly after its associated training period. A model
is refitted independently for each fold, and returned OOS observations must
match that fold's test dates exactly. Overlapping OOS test windows cannot be
combined because that would double-count observations.

Parameter sensitivity evaluates every supplied finite parameter combination in
deterministic order. Robustness reports describe the supplied metric
distribution; they do not claim that a historical maximum is meaningful.

Strategy and benchmark simple returns must have identical, complete calendars.
Relative return compares terminal compounded wealth and is undefined when the
benchmark terminal wealth is zero.

## Risk

Covariance estimators require complete synchronized simple-return histories.
Sample covariance uses the unbiased sample estimator. EWMA uses normalized
exponential weights with an explicit choice of demeaned covariance or
zero-mean second moment. Ledoit-Wolf shrinks the maximum-likelihood empirical
covariance toward a scaled identity target.

Covariance annualization is never implicit. Callers must specify the number of
periods per year when annualization is required.

## Portfolio Optimization

Portfolio optimizers consume separately estimated cross-sectional expected
returns and covariance matrices. Their labels must match exactly, and all
inputs, including any risk-free rate or target return, must use the same
periodicity. They do not estimate returns or covariance from price histories.

Mean-variance optimization maximizes the stated quadratic utility when no
target return is supplied. With a target return, it minimizes variance while
meeting that target exactly. Maximum-Sharpe optimization maximizes the stated
period Sharpe ratio. Both enforce full investment and explicit scalar or
per-asset lower and upper bounds; the defaults are long-only weights in [0, 1].

Equal Risk Contribution uses covariance-based component contributions to
portfolio volatility; it is not inverse-volatility weighting. It accepts the
same bounds but requires non-negative lower bounds and raises an error when
those bounds cannot produce equal normalized risk budgets. Maximum
Diversification maximizes the long-only diversification ratio based on the
same covariance matrix and also requires non-negative lower bounds.

Hierarchical Risk Parity (HRP) implements the three-stage graph/clustering
portfolio allocation (López de Prado, 2016): tree clustering on correlation
distance, quasi-diagonalization (seriation), and recursive bisection allocating
weights across sub-clusters via inverse sub-cluster variance. It operates directly
on the covariance matrix without matrix inversion, does not require expected returns,
and enforces long-only full investment.

Conditional Value-at-Risk (CVaR / Expected Shortfall) optimization minimizes the
tail loss beyond VaR at a stated confidence level beta in (0, 1) using the
Rockafellar-Uryasev (2000) linear program. It operates on the discrete return matrix,
supports explicit per-asset weight bounds, full investment, and an optional minimum
target expected return constraint.

## Black-Litterman Estimation

Black-Litterman is an estimation step, not a portfolio optimizer. Equilibrium
excess-return priors are reverse-optimized from a covariance matrix, market
weights, and positive risk-aversion coefficient. Investor views are supplied
explicitly as a labelled view matrix P and expected view-return vector Q.
Priors and Q must use the same periodicity and return convention, normally
excess returns; no risk-free-rate conversion is inferred.

View uncertainty Omega must use the same return period and squared units as
the covariance. Confidence inputs in (0, 1) can be converted to diagonal Omega
using the documented Idzorek-style approximation. The model returns posterior
expected returns, posterior mean-estimation covariance, and predictive
posterior return covariance. The latter can be passed with posterior returns to
the existing portfolio optimizers. No market caps, views, confidences, or tau
are inferred from data.

Historical VaR and CVaR are stated as loss values at a confidence level in
`(0, 1)`. The historical VaR quantile uses conservative higher interpolation;
CVaR averages all losses at or above that VaR. Covariance-based marginal and
component contributions describe volatility, not expected loss or return.

## Advanced Validation & Stress Testing

### Historical Crisis Scenarios
Stress testing evaluates strategies against canonical macroeconomic and market
crisis windows without look-ahead filtering:
- `2000_DOTCOM` (2000-03-24 to 2002-10-09)
- `2008_GFC` (2007-10-09 to 2009-03-09)
- `2011_DEBT_CRISIS` (2011-07-22 to 2011-10-04)
- `2018_Q4` (2018-10-01 to 2018-12-24)
- `2020_COVID` (2020-02-19 to 2020-03-23)
- `2022_RATES` (2022-01-03 to 2022-10-12)

Instantaneous asset shocks and factor shocks calculate first-order portfolio return
impact: $\Delta R_p = \sum_i w_i \Delta r_i = \sum_i w_i \sum_k \beta_{ik} \Delta f_k$.

### Circular Block Bootstrap
Empirical confidence intervals on metrics (CAGR, Max Drawdown, Volatility, Sharpe)
preserve serial autocorrelation, volatility clustering, and cross-asset correlation
by sampling contiguous return blocks with circular index wrap-around.

### Multivariate Monte Carlo Simulation
Correlated multivariate return generation uses Cholesky decomposition ($L L^T = \Sigma$).
Non-Gaussian scenarios support multivariate Student-$t$ distributions ($\nu > 2$)
to accurately reproduce fat-tailed market returns and extreme drawdown risks.

### Transaction Cost Sensitivity & Breakeven Analysis
Cost sensitivity evaluates strategy degradation across transaction fees (0 to 100+ bps).
Breakeven analysis utilizes monotonic bisection search to determine the exact transaction
cost rate where net strategy return or Sharpe ratio reaches benchmark parity or zero.

## Factor Models & Attribution

### Multi-Factor Regression (OLS / CAPM / Fama-French)
Asset excess return over cash is modeled via multivariate OLS:
$$(R_{i,t} - R_{f,t}) = \alpha_i + \sum_{k=1}^K \beta_{i,k} (F_{k,t} - R_{f,t}) + \epsilon_{i,t}$$
Standard errors use either standard OLS residuals or White (1980) heteroskedasticity-consistent (HC0) covariance matrix $\Omega = (X^T X)^{-1} X^T \text{diag}(e^2) X (X^T X)^{-1}$.

### Systematic vs. Idiosyncratic Risk Decomposition
Portfolio risk is partitioned using the linear factor structure:
$$\Sigma = B \Sigma_F B^T + D, \quad D = \text{diag}(\sigma_{\epsilon, 1}^2, \dots, \sigma_{\epsilon, N}^2)$$
$$\sigma_p^2 = \beta_p^T \Sigma_F \beta_p + \sum_{i=1}^N w_i^2 \sigma_{\epsilon, i}^2 = \sigma_{\text{systematic}}^2 + \sigma_{\text{idiosyncratic}}^2$$
Per-factor variance contribution: $\beta_{p,k} (\Sigma_F \beta_p)_k$.

### Performance Attribution (Brinson-Fachler & BHB)
Active return $R_P - R_B$ relative to benchmark is decomposed across sectors/segments:
- **Allocation Effect (Brinson-Fachler)**: $A_i = (w_{p,i} - w_{b,i}) (R_{b,i} - R_B)$
- **Allocation Effect (Brinson-Hood-Beebower)**: $A_i = (w_{p,i} - w_{b,i}) R_{b,i}$
- **Selection Effect**: $S_i = w_{b,i} (R_{p,i} - R_{b,i})$
- **Interaction Effect**: $I_i = (w_{p,i} - w_{b,i}) (R_{p,i} - R_{b,i})$
- **Additivity**: $\sum_i (A_i + S_i + I_i) = R_P - R_B$.

### Multi-Period Attribution Linking (Cariño)
Multi-period linking applies geometric logarithmic scaling factors $k_t = \frac{\ln(1 + R_{p,t}) - \ln(1 + R_{b,t})}{R_{p,t} - R_{b,t}} \cdot \frac{R_{P,\text{cum}} - R_{B,\text{cum}}}{\ln(1 + R_{P,\text{cum}}) - \ln(1 + R_{B,\text{cum}})}$, ensuring the multi-period sum of active effects strictly equals total compounded active excess return.

## Portfolio Reporting & Health Monitoring

### Tearsheet Structure
The `PortfolioTearsheet` aggregates:
- **Executive Performance**: Total observations, date range, cumulative return, CAGR, annualized volatility, Sharpe ratio, Sortino ratio, Calmar ratio, maximum drawdown, and peak/trough dates.
- **Tail Risk Profile**: Skewness, excess kurtosis, 95%/99% historical Value-at-Risk (positive loss convention), and 95%/99% Conditional Value-at-Risk (Expected Shortfall).
- **Monthly Return Matrix**: Compounded calendar monthly returns ($R_M = \prod (1 + r_t) - 1$) and year-to-date / full-year compounded returns.
- **Crisis Stress Windows**: Historical crisis drawdowns across canonical periods (`2008_GFC`, `2020_COVID`, `2022_RATES`, etc.).
- **Benchmark & Factor Comparison**: CAPM alpha/beta, tracking error, information ratio, and multi-factor regression loadings.

### Reporting Exporters
- **JSON**: Machine-readable serializable dictionary structure.
- **Markdown**: Formatted tables and executive summaries for automated documentation.
- **HTML**: Self-contained, dark-mode styling with pure native SVG vector graphics for NAV equity curves and monthly heatmap tables without external JS/CDN dependencies.

### Allocation Drift & Risk Surveillance
- **Allocation Drift**: Monitors absolute drift $|w_{i,\text{curr}} - w_{i,\text{target}}|$ and relative drift $\frac{|w_{i,\text{curr}} - w_{i,\text{target}}|}{w_{i,\text{target}}}$. Flags rebalancing requirement when configured tolerance bands are breached.
- **Risk Limit Alerts**: Evaluates running portfolio state against hard constraints: maximum single-asset concentration, gross leverage, peak-to-date drawdown breaches, and trailing rolling volatility limits. Emits categorized `MonitoringAlert` objects (`INFO`, `WARNING`, `CRITICAL`).

## Research Tournament & Multi-Objective Pareto Frontier

### Temporal Split Isolation & Holdout Quarantine
To safeguard out-of-sample integrity during systematic strategy sweeps:
- **In-Sample Train**: Parameter estimation and initial covariance fitting.
- **Validation**: Hyperparameter tuning and model selection.
- **Walk-Forward Out-of-Sample (OOS)**: Evaluated only over non-overlapping sequential forward test folds.
- **Quarantined Holdout**: Final chronologically untouched period (`holdout_start` to `holdout_end`). It is strictly isolated and never accessed during candidate generation, parameter fitting, or Pareto ranking. Holdout metrics can only be revealed post-selection via explicit audit confirmation.

### Multi-Objective Pareto Ranking
Candidates are ranked using non-dominated sorting (`non_dominated_sort`) across four simultaneous financial dimensions:
1. **Sharpe Ratio** (Maximize)
2. **Maximum Drawdown** (Minimize / Closest to 0.0)
3. **Compound Annual Growth Rate (CAGR)** (Maximize)
4. **Annualized Portfolio Turnover** (Minimize)

A candidate is strictly Pareto-optimal (Rank 1) if no other model simultaneously achieves equal-or-better performance on all four objectives with strict superiority in at least one.

## Instrument Identification & Resolution

### ISO 6166 ISIN Validation
All International Securities Identification Numbers (ISINs) undergo algorithmic validation prior to query:
- Format: 2-character alpha country code, 9-character alphanumeric NSIN, 1-character numeric check digit.
- Checksum: Modulo-10 double-add-double (Luhn algorithm applied to letter-to-digit expansions).
- Invalid checksums are rejected immediately without performing network requests.

### Listing Ambiguity Resolution
Cross-listed dual-currency instruments (e.g. UCITS ETFs on Euronext vs LSE vs Xetra) must not be silently or arbitrarily resolved. If an ISIN maps to multiple active listings, the engine raises an explicit ambiguity exception (`INSTRUMENT_RESOLUTION_AMBIGUOUS`) requiring the caller to supply an explicit `preferred_currency` or `preferred_exchange`.

## Declarative Strategy Feasibility Bounds

Before compilation or backtesting, strategy boundary constraints are checked for algebraic feasibility:
$$\sum_{i=1}^N \text{lower\_bounds}_i \le 1.0 \le \sum_{i=1}^N \text{upper\_bounds}_i$$
If $\sum lb > 1.0$ or $\sum ub < 1.0$, the bounded simplex $\mathcal{W} = \{w \in \mathbb{R}^N : \sum w_i = 1, lb_i \le w_i \le ub_i\}$ is empty, and the engine rejects the definition with `CONSTRAINTS_INFEASIBLE` rather than failing inside a numerical solver.

## Autonomous AI Orchestration (Model Context Protocol)

The Model Context Protocol (MCP) server acts as a control layer for AI models:
- **Quantitative Truth**: The AI never performs financial arithmetic or calculates returns, risk metrics, or weights. It formulates research hypotheses and orchestrates engine tools.
- **Deterministic Actionable Errors**: Exceptions return structured machine-actionable dictionaries with `error_code`, `message`, and `suggestion` to enable autonomous self-correction without hallucinating.
- **Audit Logging**: Every invocation is logged with execution duration, role credentials, and parameters in an in-memory audit ring buffer.

## Valuation Multiples & Equity Risk Premia (ERP)

### Trailing Ratios on ETF Baskets
- For equity baskets and regional ETFs (e.g. SPY, EZU, EWJ, EEM), valuation multiples ($P/E$, $P/B$, Dividend Yield) represent the certified harmonic weighted average of underlying constituents (*holdings*).
- Never synthesize arbitrary multiples when official fund holding multiples are available.

### Equity Risk Premium (Fed Model)
The canonical Equity Risk Premium (ERP) is defined as the spread between the equity market's earnings yield and the benchmark sovereign risk-free borrowing cost:
$$\text{Earnings Yield} = \frac{100}{P/E_{\text{trailing}}}$$
$$\text{ERP} = \text{Earnings Yield} - Y_{10\text{Y, sovereign}}$$
- **United States**: $EY_{\text{SPY}} - Y_{\text{US 10Y Treasury (DGS10)}}$
- **Eurozone**: $EY_{\text{EZU}} - Y_{\text{Germany 10Y Bund (IRLTLT01DEM156N)}}$
- **Japan**: $EY_{\text{EWJ}} - Y_{\text{Japan 10Y JGB (IRLTLT01JPM156N)}}$

### Secular Shiller CAPE & Point-in-Time Percentiles
- **Robert Shiller CAPE**: Cyclically Adjusted Price-to-Earnings ratio, smoothing real earnings over a trailing 10-year window adjusted for CPI inflation, sourced from Yale University / Multpl secular records (1871–present).
- **Point-in-Time Expanding Percentiles**: Historical valuation ranks must strictly forbid look-ahead bias:
  $$P_t = \frac{\sum_{s=0}^t \mathbb{I}(x_s \le x_t)}{t + 1} \times 100\%$$
  Future valuations beyond date $t$ are never included in the historical distribution at time $t$.

## Minimum Variance Optimization with Cash
- Cash possesses zero realized sample variance by construction.
- If unconstrained, a Minimum Variance optimizer would trivially allocate 100% to Cash ($\sigma_p = 0$). This trivial solution is financially uninformative for risky asset allocation.
- **Rule**: Minimum Variance must enforce user-specified cash boundaries $[lb_{\text{cash}}, ub_{\text{cash}}]$. If cash has default bounds $[0, 1]$, cash allocation is constrained to its lower bound ($0.0$) during minimum variance portfolio construction unless the user explicitly defines a non-zero interval (e.g. $[5\%, 10\%]$).

## Macroeconomic Forecast & Consensus Integrity
- If an upcoming macroeconomic event (e.g. Non-Farm Payrolls, CPI, PMI) does not have an official market forecast or consensus estimate published, the `forecast` field must remain `None`.
- It is strictly forbidden to copy or substitute the previous release value into the forecast field, as this manufactures false consensus and distorts surprise indices.

## Multi-Currency Translation for EUR Investors
When an investor's reference base currency is EUR and assets are denominated in foreign currency (e.g. USD, JPY):
$$R_{\text{EUR}} = (1 + R_{\text{local}}) \cdot (1 + R_{\text{fx}}) - 1$$
Where $R_{\text{fx}}$ is the percentage appreciation/depreciation of the foreign currency relative to EUR over the evaluation holding period.

## Commodity Valuation, Term Structure & Positioning Analytics

Unlike equities which generate cash flows, earnings, and dividend distributions, physical commodities do not produce yields or PER multiples. Quantitative commodity evaluation relies on five distinct institutional pillars:

### 1. CPI-Deflated Real Price & Secular Historical Percentiles
Historical nominal commodity prices are deflated into constant today's dollars using the historical Consumer Price Index (FRED: `CPIAUCSL`) with backward Point-in-Time alignment:
$$P_{\text{real}, t} = P_{\text{nominal}, t} \times \frac{\text{CPI}_{\text{today}}}{\text{CPI}_t}$$
- **Expanding Percentiles**: Calculated strictly without look-ahead bias:
  $$P_t = \frac{\sum_{s=0}^t \mathbb{I}(P_{\text{real}, s} \le P_{\text{real}, t})}{t + 1} \times 100\%$$
- **10-Year Real Moving Average**: Distance to secular real purchasing power trend $\frac{P_{\text{real}, t}}{\text{SMA}_{10\text{Y}}(P_{\text{real}})} - 1$.

### 2. Opportunity Cost & Macro Drivers
- **10-Year TIPS Real Yield (`DFII10`)**: Principal benchmark for gold and non-yielding store-of-value assets. High real borrowing rates (> 2.0%) exert structural headwinds by raising the opportunity cost of holding physical bullion.
- **Dollar Index Broad (`DTWEXBGS`)**: Since primary commodities are traded globally in USD, sustained dollar appreciation mechanically depresses purchasing power for foreign importers.

### 3. Term Structure & Roll Yield (Contango vs. Backwardation)
- **Backwardation**: Spot price $S_t >$ Front-month futures price $F_{t, T}$. Signals physical tightness, delivery scarcity, and produces positive roll yield to long investors.
- **Contango**: Futures price $F_{t, T} >$ Spot price $S_t$. Reflects financing and storage carrying costs (cost of carry), resulting in negative roll yield (drag) for rolling ETF structures.
- **Estimated Annualized Roll Yield**:
  $$\text{Roll Yield} \approx \frac{S_t - F_{t, T}}{S_t} \times \frac{12}{\Delta m} \times 100\%$$

### 4. CFTC Commitments of Traders (COT) Speculative Positioning
Weekly positioning from official Commodity Futures Trading Commission reports:
- **Net Speculative % of Open Interest**:
  $$\text{Net Spec \% OI} = \frac{\text{Non-Commercial Long} - \text{Non-Commercial Short}}{\text{Total Open Interest}} \times 100\%$$
- **Point-in-Time Release Rule**: Tuesday market positions are officially published on Friday at 20:30 UTC. Observations are never backdated to Tuesday prior to Friday's release.
- **3-Year Historical Rank**: Ranks speculative crowding on a rolling 156-week window. Values $> 80\%$ flag crowded long positioning vulnerable to profit-taking or liquidation cascades.

### 5. Cross-Asset Relative Value Ratios
- **Gold / S&P 500 (`Gold / SPX`)**: Tangible real asset purchasing power vs financial equity claims.
- **Gold / Silver Ratio**: Secular precious metals barometer. Secular average $\approx 65-70\text{x}$. Extremes $> 85\text{x}$ flag historical silver under-valuation.
- **Copper / Gold Ratio**: "Dr. Copper" global manufacturing cycle indicator vs store-of-value safe havens.
- **Oil / Gold Ratio**: Physical energy affordability priced in ounces of gold.

## Institutional Mandates, UCITS Compliance & Blended Benchmarks

### 1. European UCITS (OPCVM) Diversification Rules (Directive 2009/65/EC)
- **Fund-of-Funds / ETF Collective Investment Scheme Regime (`ETF_CIS`)**:
  - Maximum exposure to any single ETF / CIS is strictly capped at $20\%$ ($w_i \le 20.0\%$).
- **Transferable Securities 5/10/40 Rule (`STANDARD_5_10_40`)**:
  - Single issuer ceiling: No single issuer may exceed $10\%$ of net asset value ($w_i \le 10.0\%$).
  - Aggregate 40% cap: The sum of all holdings whose individual weight exceeds $5\%$ must not exceed $40\%$ ($\sum_{w_i > 5\%} w_i \le 40.0\%$).
- **Cash Liquidity Buffer**:
  - Mandates enforce a minimum operating cash buffer ($w_{\text{cash}} \ge 2.0\%$) to absorb management fees and execution frictions without forced liquidation.
- **Long-Only Requirement**:
  - Leverage and uncovered short sales are strictly forbidden unless an explicit derivative overlay is parameterized ($w_i \ge 0, \sum w = 1.0$).

### 2. Blended / Composite Benchmark Total Return Formulation
A multi-asset mandate cannot be measured against a single equity index. A composite benchmark is defined by a vector of weights $b \in \mathbb{R}^M$ with periodic rebalancing:
$$NAV_{\text{bench}, t} = NAV_{\text{bench}, 0} \cdot \prod_{\tau=1}^t \left(1 + \sum_{i=1}^M w_{i, \tau-1} R_{i, \tau}\right)$$


### 3. Institutional Monthly Factsheet Reporting Standards
Monthly factsheets serve as the official audit and investor communication document:
- **Cumulative & Trailing Compounding**: Trailing returns (MTD, YTD, 1M, 3M, 6M, 1Y, 3Y, Since Inception) are calculated using compounded daily total returns $R = \prod (1 + r_t) - 1$.
- **Active Spread vs Blended Benchmark**: Active return is strictly defined as $R_{\text{fund}} - R_{\text{composite\_bench}}$.
- **Monthly Return Heatmap**: Each calendar month compounded return is displayed alongside the benchmark and the net active spread.
- **Decision Audit Trail & Commentary**: Managerial commentary must never hallucinate market events. It is synthesized directly from the persistent decision logs (`rationale`, `macro_context`, executed orders) recorded at the moment of each AI rebalancing.

### 4. Mandatory Trade Decision Audit & Trigger Taxonomy

To ensure institutional compliance, MiFID II / UCITS supervisory traceability, and eliminate unrecorded or arbitrary trades:
- **Mandatory Investment Rationale**: Every fund transaction (rebalancing, individual asset purchase/sale, cash adjustment) strictly requires an explanatory managerial justification (`rationale`) of at least 10 non-whitespace characters. Blank, empty, or trivial justifications are rejected programmatically before any order reaches the execution pipeline.
- **Operational & Strategic Trigger Taxonomy (`DecisionTrigger`)**:
  - `ai_discretionary`: Discretionary tactical conviction or macro thesis formulated by the AI co-pilot or human portfolio manager.
  - `strategy_scheduled`: Systematic calendar-based rebalancing (e.g. monthly or quarterly reset to target weights).
  - `strategy_drift_breach`: Algorithmic rebalance triggered when asset drift exceeds the mandate's tolerance band ($|w_{i,\text{curr}} - w_{i,\text{target}}| > \tau_{\text{drift}}$).
  - `strategy_risk_breach`: Mandatory risk intervention triggered by a mandate rule breach (e.g. single ETF exposure $> 20\%$, cash buffer floor $< 2\%$).
  - `strategy_regime_change`: Dynamic tactical shift triggered by a macroeconomic regime transition across Dalio 4-quadrants (Growth/Inflation).
  - `strategy_signal`: Algorithmic trade triggered by an individual quantitative factor or valuation signal (e.g. OECD CLI, Shiller CAPE percentile).
  - `cash_inflow_outflow`: External capital subscription (deposit) or investor redemption (withdrawal).
- **Execution & Log Traceability**: Every executed fill in `managed_portfolio_orders` explicitly records its `trigger_type` and references its corresponding `log_id` in `managed_portfolio_decision_logs`, providing a comprehensive, immutable audit trail.

### 5. Automated End-of-Day (EOD) Mark-to-Market Valuation & Paper Live Runner

To bridge backtesting research and operational paper live trading without continuous return gaps:
- **Continuous Mark-to-Market Daily Fixing**:
  For each active fund on trading day $t$, official EOD valuation mark-to-market computes:
  $$NAV_t = \text{Cash}_t + \sum_{i=1}^N Q_{i, t} \cdot P_{i, t}$$
  where $Q_{i, t}$ is the held quantity and $P_{i, t}$ is the latest available closing price at or prior to $t$.
- **Continuous Return Accounting**:
  The official daily return is calculated with respect to the prior chronological fixing:
  $$R_t = \frac{NAV_t}{NAV_{t-1}} - 1$$
  This ensures volatility, Sharpe ratio, and drawdown trajectories are continuous and statistically unbiased, even when the fund engages in zero transactions over multiple weeks.
- **Idempotent Historical Recording**:
  Fixings are recorded in `managed_portfolio_nav_history` with timestamp and unique constraint (`INSERT OR REPLACE INTO managed_portfolio_nav_history`), enabling safe reruns and point-in-time state reconstruction.
- **Automated EOD Orchestration Pipeline (`run_daily_eod_pipeline`)**:
  1. **Market Data Sync**: Collects active holdings, targets, and benchmark symbols, fetching closing bars via Stooq or Yahoo Finance.
  2. **Multi-Fund Daily Fixing**: Calculates and records mark-to-market NAV and returns for all active portfolios.
  3. **Trigger & Drift Surveillance**: Evaluates allocation drift thresholds and UCITS mandate limits.
  4. **Systematic Rebalancing**: If automated execution is enabled and active triggers fire, calculates required trades and executes orders with mandatory rationale logging.
  5. **Month-End Institutional Factsheet Archiving**:
     If valuation date $t$ is the final calendar day of the month ($t_{\text{day}+1}.\text{month} \ne t.\text{month}$), automatically compiles and archives the official HTML factsheet to `reports/factsheets/{YYYYMM}_{portfolio_id}_factsheet.html`.

