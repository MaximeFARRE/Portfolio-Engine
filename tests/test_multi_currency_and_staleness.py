"""Unit & financial correctness tests for multi-currency FX and business-day staleness.

Verifies:
1. Instrument currency resolution according to market suffixes and metadata.
2. Strict prohibition of silent par (1:1) substitutions for FX pairs.
3. Accurate multi-currency NAV valuation (e.g. EUR base fund holding USD assets).
4. Market business-day staleness tracking (no Monday false alarms after weekends).
5. Protection against virtual rebalancing or trading on stale market data.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
import pytest

from portfolio_engine.data.fx import (
    MissingFxRateError,
    get_fx_rate,
    get_instrument_currency,
)
from portfolio_engine.data.store import DataStore
from portfolio_engine.data.types import InstrumentRecord, MarketBar
from portfolio_engine.portfolio.mandate import MandateRules, UcitsMode
from portfolio_engine.portfolio.managed import (
    create_managed_portfolio,
    execute_portfolio_rebalance,
    get_portfolio_live_status,
)
from portfolio_engine.portfolio.storage import as_portfolio_storage
from portfolio_engine.portfolio.runner import (
    DataStalenessError,
    LiveRunnerConfig,
    count_business_days,
    execute_live_eod_run,
)


def test_get_instrument_currency_resolution():
    """Validates exchange ticker suffix conventions and currency detection."""
    assert get_instrument_currency("CW8.PA") == "EUR"
    assert get_instrument_currency("AIR.DE") == "EUR"
    assert get_instrument_currency("ISF.L") == "GBP"
    assert get_instrument_currency("NESN.SW") == "CHF"
    assert get_instrument_currency("7203.T") == "JPY"
    assert get_instrument_currency("SPY") == "USD"
    assert get_instrument_currency("QQQ") == "USD"
    assert get_instrument_currency("CASH") == "EUR"
    assert get_instrument_currency("CURR:USD") == "USD"
    assert get_instrument_currency("CURR:GBP") == "GBP"


def test_missing_fx_rate_error_never_defaults_to_one():
    """Quantitative Rule: Never invent an exchange rate or assume 1.0 parity."""
    with pytest.raises(MissingFxRateError, match="Taux de change introuvable"):
        # Without any store or live source on historical date, non-identical currencies must fail explicitly
        get_fx_rate("GBP", "JPY", as_of="2020-01-01", store=None)

    # Identical currencies must return exactly 1.0 without lookup
    assert get_fx_rate("EUR", "EUR") == 1.0
    assert get_fx_rate("USD", "USD") == 1.0
    assert get_fx_rate("CASH", "EUR") == 1.0


def test_fx_conversion_direct_and_inverse():
    """Tests direct and inverse rate retrieval from historical bars."""
    store = DataStore(":memory:")
    ts = datetime(2026, 10, 15, 17, 30, tzinfo=UTC)
    # 1 EUR = 1.25 USD  (EURUSD=X)
    store.insert_market_bars([
        MarketBar(symbol="EURUSD=X", timestamp=ts, open=1.25, high=1.25, low=1.25, close=1.25, volume=0.0, provider="test")
    ])

    # Convert EUR to USD: 1 EUR * 1.25 = 1.25 USD
    eur_to_usd = get_fx_rate("EUR", "USD", as_of=ts, store=store)
    assert pytest.approx(eur_to_usd, rel=1e-5) == 1.25

    # Convert USD to EUR: 1 USD / 1.25 = 0.80 EUR
    usd_to_eur = get_fx_rate("USD", "EUR", as_of=ts, store=store)
    assert pytest.approx(usd_to_eur, rel=1e-5) == 0.80


def test_multi_currency_nav_calculation():
    """Verify that a EUR base portfolio holding USD assets is marked-to-market at the correct FX rate."""
    store = DataStore(":memory:")
    ts = datetime(2026, 10, 15, 17, 30, tzinfo=UTC)

    # SPY at $500, EURUSD=X at 1.25 (so 1 USD = 0.80 EUR)
    store.insert_instruments([
        InstrumentRecord(symbol="SPY", name="S&P 500 ETF", asset_class="etf", currency="USD", exchange="NYSE Arca"),
        InstrumentRecord(symbol="EURUSD=X", name="EUR/USD FX", asset_class="fx", currency="USD", exchange="FX"),
    ])
    store.insert_market_bars([
        MarketBar(symbol="SPY", timestamp=ts, open=500.0, high=500.0, low=500.0, close=500.0, volume=100.0, provider="test"),
        MarketBar(symbol="EURUSD=X", timestamp=ts, open=1.25, high=1.25, low=1.25, close=1.25, volume=0.0, provider="test"),
    ])

    port = create_managed_portfolio(
        store=store,
        name="EUR Multi-Currency Fund",
        strategy_type="semi_active",
        base_currency="EUR",
        initial_cash=10_000.0,
        target_weights={"SPY": 0.40, "CASH": 0.60},
        benchmark="SPY",
        mandate_rules=MandateRules(ucits_mode=UcitsMode.DISABLED, max_cash_pct=1.0),
        execute_initial_allocation=False,
    )

    # Manually allocate 10 shares of SPY (worth 10 * $500 = $5,000 USD).
    # In EUR: $5,000 * 0.80 = 4,000.00 EUR.
    # Cash remaining: 6,000.00 EUR.
    # Total NAV in EUR: 4,000 + 6,000 = 10,000.00 EUR.
    # (If 1:1 error occurred, invested would be 5,000 EUR and NAV 11,000 EUR).
    storage = as_portfolio_storage(store)
    storage.set_position(portfolio_id=port.portfolio_id, symbol="SPY", quantity=10.0, average_cost=400.0, updated_at=ts)
    storage.update_portfolio(portfolio_id=port.portfolio_id, current_cash=6_000.0)

    status = get_portfolio_live_status(store, port.portfolio_id, as_of_date=ts)
    assert pytest.approx(status.invested_value, rel=1e-4) == 4_000.0
    assert pytest.approx(status.nav, rel=1e-4) == 10_000.0
    assert pytest.approx(status.current_weights["SPY"], rel=1e-4) == 0.40
    assert pytest.approx(status.current_weights["CASH"], rel=1e-4) == 0.60


def test_staleness_business_days_prevents_monday_false_alarms():
    """Friday bar on Monday run is only 1 business day old: must not trigger staleness error."""
    friday = date(2026, 10, 9)
    monday = date(2026, 10, 12)
    b_days = count_business_days(friday, monday)
    assert b_days == 1

    # Over 4 business days
    prev_monday = date(2026, 10, 5)
    b_days_two_weeks = count_business_days(prev_monday, monday)
    assert b_days_two_weeks == 5  # Mon->Mon = 5 business days


def test_staleness_blocks_virtual_rebalance():
    """Stale market data allows read-only viewing but blocks virtual rebalancing."""
    store = DataStore(":memory:")
    # Stale bar from 10 business days ago
    stale_ts = datetime(2026, 10, 1, 17, 30, tzinfo=UTC)
    current_run_d = date(2026, 10, 16)  # 11 business days later

    store.insert_instruments([
        InstrumentRecord(symbol="CW8.PA", name="World ETF", asset_class="etf", currency="EUR", exchange="Euronext Paris"),
    ])
    store.insert_market_bars([
        MarketBar(symbol="CW8.PA", timestamp=stale_ts, open=500.0, high=500.0, low=500.0, close=500.0, volume=100.0, provider="test"),
    ])

    port = create_managed_portfolio(
        store=store,
        name="Staleness Test Portfolio",
        strategy_type="semi_active",
        initial_cash=10_000.0,
        target_weights={"CW8.PA": 0.50, "CASH": 0.50},
        benchmark="CW8.PA",
        mandate_rules=MandateRules(ucits_mode=UcitsMode.DISABLED, max_cash_pct=1.0),
        execute_initial_allocation=False,
    )
    storage = as_portfolio_storage(store)
    storage.set_position(portfolio_id=port.portfolio_id, symbol="CW8.PA", quantity=10.0, average_cost=500.0, updated_at=stale_ts)
    storage.update_portfolio(portfolio_id=port.portfolio_id, current_cash=5_000.0)

    # 1. Read-only status succeeds and includes a clear warning alert
    status = get_portfolio_live_status(store, port.portfolio_id, as_of_date=current_run_d)
    assert any("DONNÉE PÉRIMÉE" in alert for alert in status.alerts)
    assert status.nav == 10_000.0

    # 2. Virtual rebalancing must be blocked
    with pytest.raises(ValueError, match="Arbitrage virtuel impossible : DONNÉE PÉRIMÉE"):
        execute_portfolio_rebalance(
            store=store,
            portfolio_id=port.portfolio_id,
            new_target_weights={"CW8.PA": 0.80, "CASH": 0.20},
            rationale="Attempting to rebalance on stale data",
            as_of_date=current_run_d.isoformat(),
        )
