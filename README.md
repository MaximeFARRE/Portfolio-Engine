# Portfolio Research Engine

A reproducible, testable foundation for quantitative portfolio research.

The project is in Phase 6 (Completed). It provides canonical simple, logarithmic,
cumulative, CAGR, arithmetic annualized return, volatility, drawdown, and
risk-adjusted return calculations, plus a long-only single-currency portfolio
core with positions, target weights, cash, valuation, rebalancing, and NAV.
It provides a deterministic backtesting engine with next-observation
execution, proportional costs, slippage, financing and explicit leverage.
It provides train/test, walk-forward and rolling out-of-sample validation,
parameter sensitivity, robustness summaries, and benchmark comparison.
It provides covariance estimation, historical VaR/CVaR, covariance risk
decomposition, Black-Litterman estimation, and eight portfolio optimizers:
Equal Weight, Minimum Variance, Mean-Variance, Maximum Sharpe,
Equal Risk Contribution, Maximum Diversification, Hierarchical Risk Parity (HRP),
and Minimum CVaR. Strategies are not yet included.

## Requirements

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/)

## Local setup

```bash
uv sync --all-groups
```

## Development checks

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv run pytest
```

## Releases

The `main` branch is released automatically after every merged pull request.
The release workflow increments the patch version, updates `pyproject.toml`,
creates a signed-off release commit, tags it as `vX.Y.Z`, and publishes GitHub
release notes. The repository starts at `v0.1.0`.

For an intentional minor or major release, run the release workflow manually
from GitHub after changing its bump type. Pull-request titles should follow
[Conventional Commits](https://www.conventionalcommits.org/).

## Project layout

```text
src/portfolio_engine/
├── core/            Instruments and logging configuration
├── data/            DuckDB store, providers (Stooq, Yahoo, FRED), and total return
├── analytics/       Returns, drawdown, volatility, Sharpe, Sortino, Calmar
├── portfolio/       Positions, allocation accounting, rebalancing, and NAV
├── backtest/        Order generation, execution, financing, and deterministic backtesting
├── risk/            Sample/EWMA/Ledoit-Wolf covariance, VaR, CVaR, Euler risk contributions
├── estimation/      Black-Litterman prior-view reverse optimization
├── optimization/    Equal Weight, MinVar, MVO, Max Sharpe, ERC, MaxDiv, HRP, Min CVaR
└── validation/      Chronological splits, sensitivity, walk-forward, benchmark comparison
tests/               Automated test suite
examples/            Executable research examples and smoke tests
```

## Return data convention

Return functions calculate the return of the exact series supplied to them.
They do not adjust raw prices or infer distributions, splits, or total returns.
For investment performance, callers must provide an explicitly documented
adjusted-price or total-return series; data-source and adjustment methodology
belong to the future data layer.

## SPY demonstration

```bash
uv run python examples/spy_summary.py
```

The demonstration downloads Yahoo Finance daily adjusted prices for SPY and
prints the currently implemented return metrics. Yahoo's requested end date is
exclusive; the data remains subject to Yahoo's adjustment methodology.

## Analytics conventions

- Volatility uses sample standard deviation (`ddof=1`) and square-root-of-time
  annualization.
- Sharpe and Sortino accept a scalar effective annual risk-free rate (zero by
  default), converted geometrically to the return frequency.
- Sortino uses downside deviation across all periods, with the risk-free rate
  as its target.
- Calmar is geometric annualized return divided by absolute maximum drawdown.
  It is undefined when there has been no drawdown.

## Portfolio-core conventions

- Instruments and portfolios use a single explicit base currency; no FX rate is
  inferred or applied.
- Phase 2 portfolios are long-only, with non-negative cash and weights that
  sum to 100% including cash.
- Rebalancing is instantaneous at the supplied prices, with zero transaction
  costs. Orders, execution timing, costs, financing, borrowing and leverage
  are deliberately deferred to Phase 3.
- NAV valuation requires positive, finite, timestamped prices and never
  forward-fills missing data.

## Backtest conventions

- A target allocation signalled using prices at `t` is executed at the next
  supplied observable market-price observation, never at `t`.
- Optional adjusted/total-return prices are kept separate from executable
  prices; their excess holding-period return is modeled as reinvestment.
- Transaction costs apply to absolute executed notional. Buys receive adverse
  upward slippage and sells adverse downward slippage.
- Non-leveraged buys are cash-feasible after costs and slippage; borrowing must
  be explicitly enabled by the target allocation.
- Cash borrowing and short borrowing are charged at configurable effective
  annual rates, compounded over actual calendar-day gaps in dated backtests.
- The engine records fills, holdings and NAV deterministically. It has no
  implicit forward filling, price inference, or cost-free same-bar execution.

## Validation conventions

- Train periods always precede their test periods. Walk-forward refits are
  evaluated only on their following OOS windows.
- OOS windows may not overlap when their returns are combined; this prevents an
  observation from being counted twice.
- Parameter grids are evaluated exhaustively and deterministically. The caller
  supplies the metric, so its financial interpretation remains explicit.
- Strategy and benchmark returns must use exactly the same complete timestamps;
  no calendar alignment or filling is inferred.

## Risk conventions

- Historical covariance uses the sample estimator. EWMA uses normalized
  exponential weights; its zero-mean second-moment variant is explicit.
- Ledoit-Wolf uses a scaled-identity shrinkage target and a maximum-likelihood
  empirical covariance. Annualization is opt-in for all covariance estimators.
- Historical VaR and CVaR are losses, using a conservative discrete quantile.
  A negative VaR therefore means the selected historical loss quantile is a gain.
- Marginal, component, and normalized risk contributions use the supplied
  covariance matrix and Euler decomposition of portfolio volatility.
