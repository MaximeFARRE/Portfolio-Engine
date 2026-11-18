"""Tests for DuckDB-backed DataStore."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

import pandas as pd
import pytest

from portfolio_engine.data import (
    CorporateAction,
    DataStore,
    InstrumentRecord,
    MacroPoint,
    MarketBar,
)


@pytest.mark.parametrize("provider", ["yahoo", "test_raw"])
@pytest.mark.parametrize("split", [2.0, 0.5])
def test_aligned_returns_apply_splits_once_and_keep_dividends(
    provider: str, split: float
) -> None:
    store = DataStore(":memory:")
    dates = pd.date_range("2024-01-02", periods=3, tz="UTC")
    # Adjusted price 50 -> 49 with a dividend of 1 is a flat total return.
    prices = [50.0 if provider == "yahoo" else 50.0 * split, 49.0, 50.0]
    store.insert_market_bars([
        MarketBar("TEST", dt.to_pydatetime(), p, p, p, p, 100, provider)
        for dt, p in zip(dates, prices, strict=True)
    ])
    # Raw-price dividends are expressed per pre-split share in this convention.
    store.insert_corporate_actions([
        CorporateAction("TEST", dates[1].to_pydatetime(), "split", split, provider),
        CorporateAction(
            "TEST", dates[1].to_pydatetime(), "dividend",
            1.0 if provider == "yahoo" else split, provider,
        ),
    ])
    _, tr = store.get_aligned_prices(
        "TEST", "2024-01-02", "2024-01-05", ensure_cached=False
    )
    assert tr["TEST"].iloc[1] / tr["TEST"].iloc[0] == pytest.approx(1.0)
    assert tr["TEST"].iloc[2] / tr["TEST"].iloc[1] == pytest.approx(50 / 49)
    assert len(store.get_corporate_actions("TEST")) == 2


def test_aligned_prices_reject_mixed_yahoo_price_bases() -> None:
    store = DataStore(":memory:")
    dates = pd.date_range("2024-01-02", periods=2, tz="UTC")
    store.insert_market_bars([
        MarketBar("TEST", dates[0].to_pydatetime(), 100, 100, 100, 100, 1, "raw"),
        MarketBar("TEST", dates[1].to_pydatetime(), 50, 50, 50, 50, 1, "yahoo"),
    ])
    with pytest.raises(ValueError, match="Mixed price bases"):
        store.get_aligned_prices(
            "TEST", "2024-01-02", "2024-01-04", ensure_cached=False
        )


def test_data_store_initialization_and_instrument_roundtrip() -> None:
    store = DataStore()
    instruments = [
        InstrumentRecord(
            symbol="SPY",
            name="SPDR S&P 500 ETF Trust",
            asset_class="etf",
            currency="USD",
            exchange="XNYS",
        ),
        InstrumentRecord(
            symbol="TLT",
            name="iShares 20+ Year Treasury Bond ETF",
            asset_class="etf",
            currency="USD",
            exchange="XNAS",
        ),
    ]
    store.insert_instruments(instruments)

    # Upsert test
    store.insert_instruments(
        [
            InstrumentRecord(
                symbol="SPY",
                name="SPDR S&P 500 ETF Trust Updated",
                asset_class="etf",
                currency="USD",
                exchange="XNYS",
            )
        ]
    )

    df = store._conn.execute("SELECT * FROM instruments ORDER BY symbol").df()
    assert len(df) == 2
    assert (
        df.loc[df["symbol"] == "SPY", "name"].iloc[0]
        == "SPDR S&P 500 ETF Trust Updated"
    )


def test_data_store_market_bars_and_get_prices() -> None:
    store = DataStore()
    t1 = datetime(2024, 1, 2, 16, 0, tzinfo=UTC)
    t2 = datetime(2024, 1, 3, 16, 0, tzinfo=UTC)
    t3 = datetime(2024, 1, 4, 16, 0, tzinfo=UTC)

    bars = [
        MarketBar("SPY", t1, 470.0, 475.0, 469.0, 472.0, 1000.0, "stooq"),
        MarketBar("SPY", t2, 472.0, 476.0, 471.0, 474.0, 1200.0, "stooq"),
        MarketBar("SPY", t3, 474.0, 478.0, 473.0, 477.0, 1100.0, "stooq"),
        MarketBar("TLT", t1, 98.0, 99.0, 97.5, 98.5, 500.0, "stooq"),
        MarketBar("TLT", t2, 98.5, 99.5, 98.0, 99.0, 600.0, "stooq"),
    ]
    store.insert_market_bars(bars)

    # Single series retrieval
    spy_close = store.get_prices("SPY", field="close")
    assert isinstance(spy_close, pd.Series)
    assert len(spy_close) == 3
    assert spy_close.iloc[-1] == 477.0

    # Multi-symbol pivot
    prices = store.get_prices(["SPY", "TLT"], start="2024-01-02", end="2024-01-04")
    assert isinstance(prices, pd.DataFrame)
    assert list(prices.columns) == ["SPY", "TLT"]
    assert len(prices) == 2
    ts2 = pd.Timestamp(t2)
    assert prices.loc[ts2, "SPY"] == 474.0
    assert prices.loc[ts2, "TLT"] == 99.0


def test_data_store_corporate_actions() -> None:
    store = DataStore()
    t1 = datetime(2024, 3, 15, 9, 30, tzinfo=UTC)
    actions = [
        CorporateAction("SPY", t1, "dividend", 1.58, "yahoo"),
        CorporateAction("AAPL", t1, "split", 4.0, "yahoo"),
    ]
    store.insert_corporate_actions(actions)

    res = store.get_corporate_actions(["SPY", "AAPL"])
    assert len(res) == 2
    spy_act = res[res["symbol"] == "SPY"].iloc[0]
    assert spy_act["action_type"] == "dividend"
    assert spy_act["value"] == 1.58


def test_data_store_macro_point_in_time_filtering() -> None:
    store = DataStore()
    obs_date = date(2024, 1, 1)

    # First release of GDP on Jan 30
    p1 = MacroPoint(
        series_id="GDP",
        observation_date=obs_date,
        publication_date=datetime(2024, 1, 30, 14, 30, tzinfo=UTC),
        value=2.5,
        provider="fred",
    )
    # Revised release of GDP on Feb 28
    p2 = MacroPoint(
        series_id="GDP",
        observation_date=obs_date,
        publication_date=datetime(2024, 2, 28, 14, 30, tzinfo=UTC),
        value=2.8,
        provider="fred",
    )
    store.insert_macro_series([p1, p2])

    # Query as of Feb 15 (before revision was published):
    # must return original release 2.5!
    as_of_mid_feb = datetime(2024, 2, 15, 0, 0, tzinfo=UTC)
    res_pit = store.get_macro_series("GDP", as_of=as_of_mid_feb)
    assert len(res_pit) == 1
    assert res_pit.iloc[0]["value"] == 2.5

    # Query as of March 1: must return revised release 2.8!
    as_of_march = datetime(2024, 3, 1, 0, 0, tzinfo=UTC)
    res_revised = store.get_macro_series("GDP", as_of=as_of_march)
    assert len(res_revised) == 1
    assert res_revised.iloc[0]["value"] == 2.8


def test_data_store_routes_vix_to_cboe_with_close_availability() -> None:
    store = DataStore()
    point = MacroPoint(
        series_id="VIX",
        observation_date=date(2026, 1, 2),
        publication_date=datetime(2026, 1, 2, 21, 15, tzinfo=UTC),
        value=17.5,
        provider="cboe",
    )

    with patch(
        "portfolio_engine.data.providers.CboeProvider.fetch_macro_series",
        return_value=[point],
    ) as fetch:
        store.ensure_macro_series("VIX", "2026-01-01", "2026-01-03")

    fetch.assert_called_once_with("VIX", date(2026, 1, 1), date(2026, 1, 3))
    before_close = store.get_macro_series(
        "VIX", as_of=datetime(2026, 1, 2, 21, 14, tzinfo=UTC)
    )
    after_close = store.get_macro_series(
        "VIX", as_of=datetime(2026, 1, 2, 21, 15, tzinfo=UTC)
    )
    assert before_close.empty
    assert after_close.iloc[0]["value"] == 17.5
    assert after_close.iloc[0]["provider"] == "cboe"


def test_data_store_routes_vix9d_to_cboe_with_close_availability() -> None:
    store = DataStore()
    point = MacroPoint(
        series_id="VIX9D",
        observation_date=date(2026, 1, 2),
        publication_date=datetime(2026, 1, 2, 21, 15, tzinfo=UTC),
        value=22.5,
        provider="cboe",
    )

    with patch(
        "portfolio_engine.data.providers.CboeProvider.fetch_macro_series",
        return_value=[point],
    ) as fetch:
        store.ensure_macro_series("VIX9D", "2026-01-01", "2026-01-03")

    fetch.assert_called_once_with("VIX9D", date(2026, 1, 1), date(2026, 1, 3))
    assert store.get_macro_series(
        "VIX9D", as_of=datetime(2026, 1, 2, 21, 14, tzinfo=UTC)
    ).empty
    assert store.get_macro_series(
        "VIX9D", as_of=datetime(2026, 1, 2, 21, 15, tzinfo=UTC)
    ).iloc[0]["value"] == 22.5


def test_data_store_isolates_concurrent_macro_reads_by_thread() -> None:
    store = DataStore()
    expected_values = {
        "VIXCLS": 15.41,
        "DGS10": 5.22,
        "T10Y2Y": 0.44,
        "FEDFUNDS": 3.75,
    }
    store.insert_macro_series(
        [
            MacroPoint(
                series_id=series_id,
                observation_date=date(2026, 10, 8),
                publication_date=datetime(2026, 10, 8, 14, 30, tzinfo=UTC),
                value=value,
                provider="test",
            )
            for series_id, value in expected_values.items()
        ]
    )

    barrier = Barrier(len(expected_values))

    def read_repeatedly(series_id: str) -> int:
        connection_id = id(store._conn)
        for _ in range(25):
            barrier.wait()
            result = store.get_macro_series(series_id)
            assert len(result) == 1
            assert result.iloc[0]["series_id"] == series_id
            assert result.iloc[0]["value"] == expected_values[series_id]
        return connection_id

    with ThreadPoolExecutor(max_workers=len(expected_values)) as executor:
        connection_ids = list(executor.map(read_repeatedly, expected_values))

    assert len(set(connection_ids)) == len(expected_values)


def test_data_store_ensure_macro_series() -> None:
    from portfolio_engine.data.providers import BaseDataProvider

    class DummyMacroProvider(BaseDataProvider):
        @property
        def name(self) -> str:
            return "dummy_macro"

        def fetch_bars(self, symbol: str, start: date, end: date) -> list[MarketBar]:
            return []

        def fetch_macro_series(
            self, series_id: str, start: date, end: date
        ) -> list[MacroPoint]:
            return [
                MacroPoint(
                    series_id=series_id,
                    observation_date=date(2026, 10, 8),
                    publication_date=datetime(2026, 10, 8, 14, 30, tzinfo=UTC),
                    value=0.42,
                    provider="dummy_macro",
                ),
                MacroPoint(
                    series_id=series_id,
                    observation_date=date(2026, 10, 9),
                    publication_date=datetime(2026, 10, 9, 14, 30, tzinfo=UTC),
                    value=0.44,
                    provider="dummy_macro",
                ),
            ]

    store = DataStore()
    provider = DummyMacroProvider()

    # Query before caching: empty
    assert store.get_macro_series("T10Y2Y").empty

    # Ensure cached via provider
    store.ensure_macro_series(
        ["T10Y2Y"], date(2026, 10, 1), date(2026, 10, 10), provider=provider
    )

    # Query after caching: should contain 2 observations
    df = store.get_macro_series("T10Y2Y")
    assert len(df) == 2
    assert df.iloc[-1]["value"] == 0.44
    assert pd.to_datetime(df.iloc[-1]["observation_date"]).date() == date(2026, 10, 9)


def test_data_store_routes_estr_to_ecb_provider() -> None:
    store = DataStore()
    point = MacroPoint(
        series_id="ESTR",
        observation_date=date(2026, 10, 2),
        publication_date=datetime(2026, 10, 5, 6, 0, tzinfo=UTC),
        value=2.44,
        provider="ecb",
    )

    with patch(
        "portfolio_engine.data.providers.EcbProvider.fetch_macro_series",
        return_value=[point],
    ) as fetch_macro_series:
        store.ensure_macro_series("ESTR", date(2026, 10, 1), date(2026, 10, 6))

    fetch_macro_series.assert_called_once()
    cached = store.get_macro_series("ESTR")
    assert len(cached) == 1
    assert cached.iloc[0]["provider"] == "ecb"


def test_data_store_routes_euro_yield_curve_to_ecb_provider() -> None:
    store = DataStore()
    point = MacroPoint(
        series_id="ECB_EUR_YC_10Y",
        observation_date=date(2026, 10, 2),
        publication_date=datetime(2026, 10, 2, 11, 0, tzinfo=UTC),
        value=3.12,
        provider="ecb",
    )

    with patch(
        "portfolio_engine.data.providers.EcbProvider.fetch_macro_series",
        return_value=[point],
    ) as fetch_macro_series:
        store.ensure_macro_series(
            "ECB_EUR_YC_10Y", date(2026, 10, 1), date(2026, 10, 3)
        )

    fetch_macro_series.assert_called_once()
    cached = store.get_macro_series("ECB_EUR_YC_10Y")
    assert len(cached) == 1
    assert cached.iloc[0]["provider"] == "ecb"


def test_data_store_hides_euro_yield_curve_until_noon_release() -> None:
    store = DataStore()
    point = MacroPoint(
        series_id="ECB_EUR_YC_10Y",
        observation_date=date(2026, 10, 2),
        publication_date=datetime(2026, 10, 2, 11, 0, tzinfo=UTC),
        value=3.12,
        provider="ecb",
    )
    store.insert_macro_series([point])

    before_release = store.get_macro_series(
        "ECB_EUR_YC_10Y", as_of=datetime(2026, 10, 2, 10, 59, tzinfo=UTC)
    )
    at_release = store.get_macro_series(
        "ECB_EUR_YC_10Y", as_of=datetime(2026, 10, 2, 11, 0, tzinfo=UTC)
    )

    assert before_release.empty
    assert len(at_release) == 1


def test_data_store_hides_estr_until_final_publication() -> None:
    store = DataStore()
    point = MacroPoint(
        series_id="ESTR",
        observation_date=date(2026, 4, 2),
        publication_date=datetime(2026, 4, 7, 8, 0, tzinfo=UTC),
        value=2.44,
        provider="ecb",
    )
    store.insert_macro_series([point])

    before_publication = store.get_macro_series(
        "ESTR", as_of=datetime(2026, 4, 7, 7, 59, tzinfo=UTC)
    )
    at_publication = store.get_macro_series(
        "ESTR", as_of=datetime(2026, 4, 7, 8, 0, tzinfo=UTC)
    )

    assert before_publication.empty
    assert len(at_publication) == 1


def test_data_store_hides_eurusd_until_next_target_business_day() -> None:
    store = DataStore()
    point = MacroPoint(
        series_id="EURUSD",
        observation_date=date(2026, 4, 2),
        publication_date=datetime(2026, 4, 6, 23, 0, tzinfo=UTC),
        value=1.1298,
        provider="ecb",
    )
    store.insert_macro_series([point])

    before_publication = store.get_macro_series(
        "EURUSD", as_of=datetime(2026, 4, 6, 22, 59, tzinfo=UTC)
    )
    at_publication = store.get_macro_series(
        "EURUSD", as_of=datetime(2026, 4, 6, 23, 0, tzinfo=UTC)
    )

    assert before_publication.empty
    assert len(at_publication) == 1



def test_data_store_export_to_parquet(tmp_path: Path) -> None:
    store = DataStore()
    t1 = datetime(2024, 1, 2, 16, 0, tzinfo=UTC)
    store.insert_market_bars(
        [MarketBar("SPY", t1, 470.0, 475.0, 469.0, 472.0, 1000.0, "stooq")]
    )

    parquet_dir = tmp_path / "lake"
    store.export_to_parquet(parquet_dir)

    assert (parquet_dir / "market_bars.parquet").exists()
    assert (parquet_dir / "instruments.parquet").exists()


def test_data_store_ensure_market_data_and_get_aligned_prices() -> None:
    from portfolio_engine.data.providers import BaseDataProvider

    class DummyProvider(BaseDataProvider):
        @property
        def name(self) -> str:
            return "dummy"

        def fetch_bars(self, symbol: str, start: date, end: date) -> list[MarketBar]:
            t1 = datetime(2024, 1, 2, 16, 0, tzinfo=UTC)
            t2 = datetime(2024, 1, 3, 16, 0, tzinfo=UTC)
            t3 = datetime(2024, 1, 4, 16, 0, tzinfo=UTC)
            base_p = 100.0 if symbol == "SPY" else 50.0
            return [
                MarketBar(
                    symbol, t1, base_p, base_p + 1, base_p - 1, base_p, 1000.0, "dummy"
                ),
                MarketBar(
                    symbol,
                    t2,
                    base_p + 1,
                    base_p + 2,
                    base_p,
                    base_p + 1,
                    1000.0,
                    "dummy",
                ),
                MarketBar(
                    symbol,
                    t3,
                    base_p + 2,
                    base_p + 3,
                    base_p + 1,
                    base_p + 2,
                    1000.0,
                    "dummy",
                ),
            ]

        def fetch_corporate_actions(
            self, symbol: str, start: date, end: date
        ) -> list[CorporateAction]:
            if symbol == "SPY":
                t2 = datetime(2024, 1, 3, 16, 0, tzinfo=UTC)
                return [CorporateAction("SPY", t2, "dividend", 1.0, "dummy")]
            return []

    store = DataStore()
    prov = DummyProvider()
    market_df, tr_df = store.get_aligned_prices(
        ["SPY", "TLT"], "2024-01-02", "2024-01-05", provider=prov
    )
    assert isinstance(market_df, pd.DataFrame)
    assert isinstance(tr_df, pd.DataFrame)
    assert list(market_df.columns) == ["SPY", "TLT"]
    assert list(tr_df.columns) == ["SPY", "TLT"]
    assert len(market_df) == 3
    # Check that dividend raised SPY total return higher than price return
    assert tr_df["SPY"].iloc[-1] > market_df["SPY"].iloc[-1]


def test_ensure_market_data_backfills_missing_actions_for_cached_prices() -> None:
    from portfolio_engine.data.providers import BaseDataProvider

    class DummyProvider(BaseDataProvider):
        def __init__(self) -> None:
            self.bar_requests: list[tuple[date, date]] = []

        @property
        def name(self) -> str:
            return "dummy"

        def fetch_bars(self, symbol: str, start: date, end: date) -> list[MarketBar]:
            self.bar_requests.append((start, end))
            return []

        def fetch_corporate_actions(
            self, symbol: str, start: date, end: date
        ) -> list[CorporateAction]:
            return [
                CorporateAction(
                    symbol,
                    datetime(2024, 1, 3, 16, 0, tzinfo=UTC),
                    "dividend",
                    1.0,
                    "dummy",
                )
            ]

    store = DataStore()
    store.insert_market_bars(
        [
            MarketBar(
                "SPY", datetime(2024, 1, 2, 16, 0, tzinfo=UTC),
                100.0, 101.0, 99.0, 100.0, 1000.0, "dummy",
            ),
            MarketBar(
                "SPY", datetime(2024, 1, 3, 16, 0, tzinfo=UTC),
                101.0, 102.0, 100.0, 101.0, 1000.0, "dummy",
            ),
        ]
    )

    provider = DummyProvider()
    store.ensure_market_data("SPY", "2024-01-02", "2024-01-05", provider=provider)

    actions = store.get_corporate_actions("SPY")
    assert len(actions) == 1
    assert actions.iloc[0]["action_type"] == "dividend"
    assert provider.bar_requests == [(date(2024, 1, 3), date(2024, 1, 5))]


def test_ensure_market_data_refreshes_only_from_latest_cached_bar() -> None:
    from portfolio_engine.data.providers import BaseDataProvider

    class TrackingProvider(BaseDataProvider):
        def __init__(self) -> None:
            self.bar_requests: list[tuple[date, date]] = []

        @property
        def name(self) -> str:
            return "tracking"

        def fetch_bars(
            self, symbol: str, start: date, end: date
        ) -> list[MarketBar]:
            self.bar_requests.append((start, end))
            return []

    store = DataStore(":memory:")
    store.insert_market_bars(
        [
            MarketBar(
                "SPY", datetime(2024, 1, 3, 16, tzinfo=UTC),
                100.0, 100.0, 100.0, 100.0, 1.0, "test",
            ),
            MarketBar(
                "SPY", datetime(2024, 1, 4, 16, tzinfo=UTC),
                101.0, 101.0, 101.0, 101.0, 1.0, "test",
            ),
        ]
    )
    provider = TrackingProvider()

    store.ensure_market_data("SPY", "2024-01-02", "2024-01-05", provider=provider)
    store.ensure_market_data("SPY", "2024-01-03", "2024-01-12", provider=provider)

    assert provider.bar_requests == [
        (date(2024, 1, 2), date(2024, 1, 5)),
        (date(2024, 1, 4), date(2024, 1, 12)),
    ]


def test_ensure_macro_series_refreshes_only_from_latest_observation() -> None:
    from portfolio_engine.data.providers import BaseDataProvider

    class TrackingProvider(BaseDataProvider):
        def __init__(self) -> None:
            self.requests: list[tuple[date, date]] = []

        @property
        def name(self) -> str:
            return "tracking"

        def fetch_bars(self, symbol: str, start: date, end: date) -> list[MarketBar]:
            return []

        def fetch_macro_series(
            self, series_id: str, start: date, end: date
        ) -> list[MacroPoint]:
            self.requests.append((start, end))
            return []

    store = DataStore(":memory:")
    store.insert_macro_series(
        [
            MacroPoint(
                "VIX", date(2024, 1, day),
                datetime(2024, 1, day, 16, 15, tzinfo=UTC), 15.0, "test",
            )
            for day in range(2, 8)
        ]
    )
    provider = TrackingProvider()

    store.ensure_macro_series("VIX", date(2024, 1, 2), date(2024, 1, 12), provider=provider)

    assert provider.requests == [(date(2024, 1, 7), date(2024, 1, 12))]


def test_ensure_market_data_fetches_corporate_action_history_once() -> None:
    from portfolio_engine.data.providers import BaseDataProvider

    class TrackingProvider(BaseDataProvider):
        def __init__(self) -> None:
            self.action_requests: list[tuple[date, date]] = []

        @property
        def name(self) -> str:
            return "tracking"

        def fetch_bars(self, symbol: str, start: date, end: date) -> list[MarketBar]:
            return []

        def fetch_corporate_actions(
            self, symbol: str, start: date, end: date
        ) -> list[CorporateAction]:
            self.action_requests.append((start, end))
            return []

    store = DataStore(":memory:")
    store.insert_market_bars(
        [
            MarketBar(
                "SPY", datetime(2024, 1, day, 16, tzinfo=UTC),
                100.0, 100.0, 100.0, 100.0, 1.0, "test",
            )
            for day in range(2, 7)
        ]
    )
    provider = TrackingProvider()

    store.ensure_market_data("SPY", date(2024, 1, 2), date(2024, 1, 7), provider=provider)
    store.ensure_market_data("SPY", date(2024, 1, 2), date(2024, 1, 7), provider=provider)

    assert provider.action_requests == [
        (date(2024, 1, 2), date(2024, 1, 7)),
        (date(2024, 1, 6), date(2024, 1, 7)),
    ]


def test_get_default_datastore_singleton(tmp_path: Path) -> None:
    from portfolio_engine.data.store import get_default_datastore

    db_file = tmp_path / "app_test.duckdb"
    store1 = get_default_datastore(db_file)
    store2 = get_default_datastore()
    assert store1 is store2


def test_market_feature_values_preserve_point_in_time_availability() -> None:
    store = DataStore(":memory:")
    values = pd.DataFrame(
        [
            {
                "feature_key": "world_momentum_252d",
                "observation_date": "2024-01-02",
                "available_at": "2024-01-02T21:00:00Z",
                "value": 0.12,
                "unit": "%",
                "source_series": "MSCI:990100:NETR",
                "calculation_version": "market_features_v1",
                "computed_at": "2024-01-03T00:00:00Z",
            },
            {
                "feature_key": "world_momentum_252d",
                "observation_date": "2024-01-03",
                "available_at": "2024-01-03T21:00:00Z",
                "value": 0.13,
                "unit": "%",
                "source_series": "MSCI:990100:NETR",
                "calculation_version": "market_features_v1",
                "computed_at": "2024-01-04T00:00:00Z",
            },
        ]
    )
    store.insert_market_feature_values(values)

    available = store.get_market_feature_values(
        available_at="2024-01-03T12:00:00Z",
        calculation_version="market_features_v1",
    )

    assert len(available) == 1
    assert available.iloc[0]["value"] == 0.12
    assert available.iloc[0]["available_at"].isoformat() == "2024-01-02T21:00:00+00:00"
    assert store.get_latest_market_feature_observation("market_features_v1") == date(
        2024, 1, 3
    )


def test_import_alfred_vintages_uses_explicit_snapshots(monkeypatch: pytest.MonkeyPatch) -> None:
    from portfolio_engine.data.providers import AlfredProvider

    calls = []

    def fetch(self, series_id, start, end, *, vintage_date):
        calls.append((series_id, vintage_date))
        return [MacroPoint(series_id, date(2024, 1, 1),
                           datetime(2024, 2, 16, tzinfo=UTC), 3.0,
                           "alfred_next_day")]

    monkeypatch.setattr(AlfredProvider, "fetch_macro_series", fetch)
    store = DataStore(":memory:")
    count = store.import_alfred_vintages(
        ["CPIAUCSL"], date(2024, 1, 1), date(2024, 2, 1), [date(2024, 2, 15)]
    )
    assert count == 1
    assert calls == [("CPIAUCSL", date(2024, 2, 15))]
    assert store.get_macro_series("CPIAUCSL", as_of="2024-02-15").empty
    assert len(store.get_macro_series("CPIAUCSL", as_of="2024-02-16")) == 1


def test_macro_provider_filter_precedes_revision_selection() -> None:
    store = DataStore(":memory:")
    store.insert_macro_series([
        MacroPoint("CPI", date(2024, 1, 1), datetime(2024, 2, 1, tzinfo=UTC), 100.0, "alfred_next_day"),
        MacroPoint("CPI", date(2024, 1, 1), datetime(2024, 3, 1, tzinfo=UTC), 110.0, "fred"),
    ])
    selected = store.get_macro_series("CPI", as_of="2024-04-01", provider="alfred_next_day")
    assert selected.iloc[0]["value"] == 100.0


def test_macro_provider_collision_preserves_existing_observation() -> None:
    store = DataStore(":memory:")
    timestamp = datetime(2024, 2, 1, tzinfo=UTC)
    vintage = MacroPoint("CPI", date(2024, 1, 1), timestamp, 100.0, "alfred_next_day")
    revised = MacroPoint("CPI", date(2024, 1, 1), timestamp, 110.0, "fred")
    store.insert_macro_series([vintage])
    with pytest.raises(ValueError, match="another provider"):
        store.insert_macro_series([revised])
    assert store.get_macro_series("CPI", provider="alfred_next_day").iloc[0]["value"] == 100.0
    with pytest.raises(ValueError, match="another provider"):
        DataStore(":memory:").insert_macro_series([vintage, revised])


def test_macro_conflict_is_reported_after_reopening_and_refresh(tmp_path: Path) -> None:
    from portfolio_engine.data.store import MacroProviderConflict

    path = tmp_path / "legacy.duckdb"
    first = DataStore(path)
    old = MacroPoint("CPI", date(2024, 1, 1), datetime(2024, 2, 1, tzinfo=UTC), 100.0, "alfred_next_day")
    first.insert_macro_series([old])
    first.close()
    reopened = DataStore(path)

    class Provider:
        def fetch_macro_series(self, series_id, start, end):
            return [MacroPoint(series_id, date(2024, 1, 1), old.publication_date, 110.0, "fred")]

    with pytest.raises(MacroProviderConflict):
        reopened.ensure_macro_series("CPI", date(2024, 1, 1), date(2024, 3, 1), provider=Provider(), force=True)
    assert reopened.get_macro_series("CPI", provider="alfred_next_day").iloc[0]["value"] == 100.0
    reopened.close()
