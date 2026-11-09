import pandas as pd
import pytest

from portfolio_engine.research.leveraged_world import (
    LeveragedWorldAssumptions,
    align_financing_rates_asof,
    daily_reset_leveraged_proxy,
    implied_financing_rates,
)


def test_daily_reset_proxy_uses_mscis_calendar_day_financing_formula() -> None:
    dates = pd.to_datetime(["2024-01-05", "2024-01-08", "2024-01-09"])
    world = pd.Series([100.0, 101.0, 99.99], index=dates)
    proxy = daily_reset_leveraged_proxy(
        world,
        LeveragedWorldAssumptions(annual_financing_rate=0.036),
    )

    friday_to_monday = 1.0 + 2.0 * 0.01 - 0.036 * 3.0 / 360.0
    monday_to_tuesday = 1.0 + 2.0 * -0.01 - 0.036 / 360.0
    assert proxy.iloc[0] == pytest.approx(100.0)
    assert proxy.iloc[1] == pytest.approx(100.0 * friday_to_monday)
    assert proxy.iloc[2] == pytest.approx(100.0 * friday_to_monday * monday_to_tuesday)


def test_daily_reset_proxy_accepts_observation_matched_financing_curve() -> None:
    dates = pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"])
    world = pd.Series([100.0, 101.0, 102.01], index=dates)
    rates = pd.Series([0.01, 0.02, 0.03], index=dates)

    proxy = daily_reset_leveraged_proxy(
        world,
        LeveragedWorldAssumptions(annual_financing_rate=rates),
    )

    assert proxy.iloc[-1] == pytest.approx(
        100.0 * (1.0 + 0.02 - 0.01 / 360.0) * (1.0 + 0.02 - 0.02 / 360.0)
    )


def test_daily_reset_proxy_accrues_wrapper_fee_on_act_365() -> None:
    dates = pd.to_datetime(["2024-01-05", "2024-01-08"])
    world = pd.Series([100.0, 100.0], index=dates)

    proxy = daily_reset_leveraged_proxy(
        world,
        LeveragedWorldAssumptions(annual_fee_rate=0.006),
    )

    assert proxy.iloc[-1] == pytest.approx(100.0 * (1.0 - 0.006 * 3.0 / 365.0))


def test_daily_reset_proxy_rejects_missing_financing_rate() -> None:
    dates = pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"])
    world = pd.Series([100.0, 101.0, 102.0], index=dates)
    rates = pd.Series([0.01, 0.02], index=dates[:2])

    with pytest.raises(ValueError, match="missing an observation date"):
        daily_reset_leveraged_proxy(
            world,
            LeveragedWorldAssumptions(annual_financing_rate=rates),
        )


def test_implied_financing_rates_recovers_known_financing_rate() -> None:
    dates = pd.to_datetime(["2024-01-05", "2024-01-08", "2024-01-09"])
    world = pd.Series([100.0, 101.0, 99.99], index=dates)
    leveraged = daily_reset_leveraged_proxy(
        world,
        LeveragedWorldAssumptions(annual_financing_rate=0.036),
    )

    implied = implied_financing_rates(world, leveraged)

    assert implied.iloc[1:].tolist() == pytest.approx([0.036, 0.036])


def test_daily_reset_proxy_rejects_missing_price_observations() -> None:
    world = pd.Series(
        [100.0, None, 102.0],
        index=pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"]),
    )

    with pytest.raises(ValueError, match="complete, increasing observations"):
        daily_reset_leveraged_proxy(world, LeveragedWorldAssumptions())


def test_financing_rates_use_last_published_fixing_without_lookahead() -> None:
    level_dates = pd.to_datetime(["2024-01-05", "2024-01-08", "2024-01-09"])
    rate_dates = pd.to_datetime(["2024-01-04", "2024-01-08"])
    rates = pd.Series([0.05, 0.04], index=rate_dates)

    aligned = align_financing_rates_asof(level_dates, rates)

    assert aligned.tolist() == pytest.approx([0.05, 0.04, 0.04])


def test_financing_rates_reject_future_only_observations() -> None:
    with pytest.raises(ValueError, match="start on or before"):
        align_financing_rates_asof(
            pd.DatetimeIndex(["2024-01-05"]),
            pd.Series([0.05], index=pd.DatetimeIndex(["2024-01-08"])),
        )
