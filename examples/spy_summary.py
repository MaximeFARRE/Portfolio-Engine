"""Download SPY adjusted prices and print the currently available metrics."""

from __future__ import annotations

from portfolio_engine import (
    annualized_arithmetic_return,
    cagr,
    cumulative_returns,
    load_yahoo_adjusted_close,
    simple_returns,
)


def main() -> None:
    ticker = "SPY"
    start = "2020-01-01"
    end = "2025-01-01"

    prices = load_yahoo_adjusted_close(ticker, start, end)
    returns = simple_returns(prices)
    observed_returns = returns.dropna()
    cumulative = cumulative_returns(returns)

    print(f"{ticker} adjusted-price summary")
    print(f"Period: {prices.index[0].date()} to {prices.index[-1].date()}")
    print(f"Observations: {len(prices)}")
    print(f"Start price: {prices.iloc[0]:.2f}")
    print(f"End price: {prices.iloc[-1]:.2f}")
    print(f"Cumulative return: {cumulative.iloc[-1]:.2%}")
    print(f"CAGR (365-day convention): {cagr(prices):.2%}")
    print(
        "Arithmetic annualized return (252 periods/year): "
        f"{annualized_arithmetic_return(observed_returns):.2%}"
    )


if __name__ == "__main__":
    main()
