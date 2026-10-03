# Pre-Phase-7 Audit Report — Remediation Rerun

Audit date: 2026-10-03

Remediation baseline: `550d206` on `feat/portfolio-optimization`

Market-data window: 2005-01-01 (inclusive) to 2025-01-01 (exclusive)

## Verdict

**The implemented core now passes the corrected audit, but do not start Phase 7
yet.** F-01, F-02, and F-04 through F-10 are resolved with regression coverage.
Phase 6 remains incomplete because seven of the nine roadmap optimizers do not
exist (F-03); those optimizers were explicitly outside this remediation task.
F-11 through F-13 also remain deferred as requested.

Severity means: **critical** = invalidates a stated Phase deliverable or common
research result; **high** = can materially bias realistic results; **medium** =
incorrect edge behavior or a meaningful validation/API gap; **low** = usability,
documentation, or maintainability concern.

## Scope and Method

All modules under `src/portfolio_engine` and all tests were rerun after the
fixes. The suite produced 142 passes and no xfails. Independent checks used
manual examples, NumPy/pandas identities, closed-form optimization, Euler
decomposition, and direct scikit-learn 1.9.1 comparisons. Live smoke tests used
Yahoo raw Close for 60/40 execution and a separate adjusted Close for realized
total returns. SPY and optimizer analytics continue to use adjusted Close as
explicit total-return proxies without simulated execution.

| Component | Independent reference or invariant | Result |
|---|---|---|
| Simple/log/cumulative returns, CAGR, volatility | Manual compounding, logarithm, elapsed-time CAGR, sample standard deviation | Pass |
| Drawdown and Calmar | Wealth path including initial wealth of 1.0 | Pass; F-01 resolved |
| Sharpe and Sortino | Manual periodic risk-free conversion and downside deviation | Pass under documented convention |
| Portfolio valuation/rebalance | Cash plus quantity times price; positive-NAV requirement | Pass; F-07 resolved |
| Orders/execution/financing | Cash feasibility, raw fills, proportional costs, elapsed-day rates | Pass; F-04/F-05/F-09 resolved |
| Backtest timing and returns | Next-observation raw execution plus separate return adjustment | Pass |
| Validation splits/walk-forward | Strict chronological train/test and combined OOS order | Pass; F-08 resolved |
| Sample covariance | `pandas.DataFrame.cov()` | Pass |
| EWMA covariance | Manual normalized exponential weights | Pass for stated biased convention |
| Ledoit-Wolf covariance | `sklearn.covariance.ledoit_wolf`, including `n < p` | Pass; F-02 resolved |
| Historical VaR/CVaR | Manual discrete loss quantiles/tail means | Pass under documented tie convention |
| Portfolio risk contributions | Euler identity and positive-semidefinite covariance | Pass; F-10 resolved |
| Equal weight | Exact `1 / n`, sum to one | Pass |
| Minimum variance | Closed-form global minimum; unique labels | Pass within `3.1e-7`; F-06 resolved |
| Other roadmap optimizers | Existence/public API | **Absent (F-03)** |

## Expected Versus Obtained

| Check | Expected | Obtained |
|---|---:|---:|
| Immediate `[-20%, +10%]` drawdowns | `[-20%, -12%]` | `[-20%, -12%]` |
| Immediate-loss Max Drawdown / Calmar | `-20% / -0.60` | `-20% / -0.60` |
| Ledoit-Wolf, ordinary and `n < p` matrices | equal to scikit-learn | max absolute error `1.08e-19` |
| Cost/slippage-constrained $1,000 buy | cash `0`; quantity `9.70685` | cash `0`; quantity `9.70685` |
| Raw execution + separate total return | fill `100`; terminal NAV `1,010` | fill `100`; terminal NAV `1,010` |
| Duplicate optimizer labels / nonpositive NAV | rejected | rejected |
| Reversed OOS folds / indefinite covariance | rejected | rejected |
| SPY NAV vs normalized SPY price | max error approximately `0` | `$0.0000000000` |
| 60/40 post-trade weights | `60% / 40%` | max error `1.11e-16` |
| Minimum-variance real-data weights vs analytic | equal within `1e-6` | max error about `3.1e-7` |

The Ledoit-Wolf reference is the scaled-identity estimator documented by
[scikit-learn](https://scikit-learn.org/stable/modules/generated/sklearn.covariance.ledoit_wolf.html).
Direct ordinary and wide-matrix comparisons are preserved in
`tests/test_audit_regressions.py`.

## Real-Data Smoke-Test Results

Values below are from the audit run and can change if Yahoo revises history.
Ratios use risk-free rate 0; volatility uses 252 observations/year; CAGR uses
365 elapsed days. Turnover is one-way absolute traded notional divided by NAV.

| Portfolio | Evaluation | CAGR | Volatility | Max DD | Sharpe | Sortino | Calmar | Final value |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| SPY buy/hold | 2005-01-03–2024-12-31 | 10.29% | 19.03% | -55.19% | 0.6110 | 0.8596 | 0.1869 | $70,984.66 |
| 60% SPY / 40% TLT, annual | 2005-01-03–2024-12-31 | 8.23% | 10.42% | -28.43% | 0.8129 | 1.1542 | 0.2902 | $48,683.73 |
| Equal weight SPY/TLT/GLD | OOS 2015-01-02–2024-12-31 | 7.87% | 9.50% | -22.47% | 0.8465 | 1.1989 | 0.3511 | $21,335.05 |
| Minimum variance SPY/TLT/GLD | OOS 2015-01-02–2024-12-31 | 6.45% | 9.63% | -26.53% | 0.6983 | 0.9764 | 0.2435 | $18,678.24 |

The 60/40 test executed 20 allocations, including inception. Initial turnover
was 100.00%, later mean rebalance turnover was 8.46%, and cumulative turnover
was 260.83%. Optimizer training used 2005-01-04–2014-12-31. Resulting weights:

| Optimizer | SPY | TLT | GLD | OOS turnover |
|---|---:|---:|---:|---:|
| Equal weight | 33.33% | 33.33% | 33.33% | 100% initial, 0% later |
| Minimum variance | 32.97% | 54.38% | 12.65% | 100% initial, 0% later |

These OOS results test fixed weights estimated before 2015; they are not claims
that either optimizer is economically superior. Minimum variance had lower
in-sample estimated variance but worse realized OOS volatility in this sample.

## Findings

| ID | Severity | Finding and impact | Recommended correction |
|---|---|---|---|
| F-01 | Critical | `drawdown_series` omits initial wealth from the running peak. An initial loss becomes 0% drawdown; `maximum_drawdown` and `calmar_ratio` inherit the error. | Anchor wealth at 1.0, add immediate-loss/never-recovered regression cases, then recompute published results. |
| F-02 | Critical | Ledoit-Wolf shrinkage intensity disagrees with scikit-learn and commonly clips to 100%, erasing real covariance structure. | Implement the published/scikit-learn formula, expose/test shrinkage, and add multiple golden matrices including `n < p`. |
| F-03 | Critical | Phase 6 is incomplete: only equal weight and minimum variance exist. Mean-variance, maximum Sharpe, risk parity, maximum diversification, Black-Litterman, HRP, and CVaR optimization are absent. | Finish and independently validate Phase 6 before declaring it complete or starting Phase 7. |
| F-04 | High | Backtests trade Yahoo adjusted Close levels. They are synthetic total-return levels, not observable executable prices, and historical adjustment factors are not point-in-time data. Quantities, turnover, slippage, and costs are therefore not realistic. | Separate unadjusted execution prices from corporate-action/total-return accounting and record both data vintages. |
| F-05 | High | A 100% long target is sized before costs/slippage, so execution creates negative cash. A nominal long-only portfolio silently borrows and may incur financing. Existing tests explicitly accept this. | Use cost-aware sizing or a cash-feasibility policy; reject unintended borrowing unless leverage is enabled. |
| F-06 | Medium | `minimum_variance` accepts duplicate covariance labels and returns duplicate-labeled weights, while `equal_weight` rejects duplicates. | Apply one shared unique-asset validation rule. |
| F-07 | Medium | Idealized `rebalance` does not require positive NAV; a long-only target on negative NAV creates negative quantities. | Reject non-positive NAV or require explicit leveraged/insolvent handling. |
| F-08 | Medium | `walk_forward_evaluate` accepts folds in reverse order and concatenates a non-monotonic OOS series. | Require chronologically ordered folds and strictly increasing combined OOS output. |
| F-09 | Medium | Financing charges one fixed period per row rather than elapsed time. Irregular calendars change economics, and positive cash earns nothing. | Define a day-count/accrual convention and calculate financing from timestamps. |
| F-10 | Medium | Risk decomposition checks symmetry but not positive semidefiniteness; an invalid covariance can produce plausible risk values for selected weights. | Validate PSD with a scale-aware tolerance before covariance-based risk calculations. |
| F-11 | Medium | Yahoo loading is single-ticker, uncached, unversioned, and has no retry or data snapshot/hash. Results are not reproducible after vendor revisions; current tickers also do not address survivorship bias. | Add immutable local snapshots plus retrieval metadata before research-grade claims. |
| F-12 | Low | Optimizers are not exported from the package root; turnover is not a backtest result; multi-asset alignment is left to every caller. | Add a small documented public research API after correctness fixes. |
| F-13 | Low | README still reports Phase 5 and omits current optimizer status; portfolio convention text still describes long-only Phase 2 despite explicit shorts/borrowing. | Reconcile roadmap, README, and financial conventions with implemented scope. |

## Financial and Execution Assumptions

- Yahoo adjusted Close is treated as a total-return proxy, not a separately
  verified total-return index. The examples inner-join calendars and never fill.
- The buy/hold and optimizer examples make an idealized same-price initial
  purchase. The 60/40 example observes year-end adjusted Close and executes at
  the next observation, so it does not earn the signal-day-to-execution return.
- Fractional shares are allowed. Taxes, spreads, market impact, volume limits,
  management fees, and explicit costs are zero. ETF expenses embedded by Yahoo
  remain in observed returns. Currency is USD and no FX conversion is modeled.
- The examples use the engine's current metric conventions. Their long histories
  happen not to expose F-01 numerically because the worst drawdowns occur after
  a later wealth peak; the synthetic immediate-loss test does expose it.

## Reproduction and Definition of Done

Run `uv sync --all-groups`, then:

```bash
uv run python examples/buy_and_hold.py
uv run python examples/portfolio_60_40.py
uv run python examples/compare_optimizers.py
uv run pytest -q
uv run ruff format --check .
uv run ruff check .
uv run mypy
```

The two known calculation defects are strict expected failures. They must turn
into ordinary passing tests when corrected; an unexpected pass deliberately
fails pytest so that this report cannot silently become stale. Phase 7 readiness
requires F-01 through F-05 resolved, all intended Phase-6 optimizers present and
benchmarked, the live examples rerun, and the complete suite green without xfails.
