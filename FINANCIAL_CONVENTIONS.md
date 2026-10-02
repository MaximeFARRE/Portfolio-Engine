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

The data source and adjustment methodology must be recorded.


## Execution

A signal calculated using closing information from day t is assumed executable no earlier than t+1 unless the strategy explicitly models another execution convention.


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

## Phase 2 Portfolio Core

Portfolio valuation uses the supplied price at each timestamp and a single
explicit base currency. No FX conversion is inferred. Portfolio positions,
cash, and allocation weights are long-only in this phase; borrowing and
leverage are deferred to the execution and financing model in phase 3.

Phase 2 rebalances are idealized, instantaneous, and zero-cost at supplied
prices. This convention must not be used as a backtest execution assumption.
