"""Tests for minimal external market-data loading."""

from __future__ import annotations

from typing import Any

import pandas as pd
import pytest

from portfolio_engine.analytics import simple_returns
from portfolio_engine.data import load_yahoo_adjusted_close, load_yahoo_close


def test_load_yahoo_adjusted_close_returns_clean_series(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    def fake_download(ticker: str, **kwargs: object) -> pd.DataFrame:
        captured["ticker"] = ticker
        captured.update(kwargs)
        return pd.DataFrame(
            {"Close": [100.0, 110.0]},
            index=pd.to_datetime(["2024-01-02", "2024-01-03"]),
        )

    monkeypatch.setattr("portfolio_engine.data.loaders.yf.download", fake_download)

    prices = load_yahoo_adjusted_close(" spy ", "2024-01-02", "2024-01-04")

    assert prices.name == "SPY"
    assert prices.tolist() == [100.0, 110.0]
    assert simple_returns(prices).iloc[-1] == pytest.approx(0.1)
    assert captured == {
        "ticker": "SPY",
        "start": "2024-01-02",
        "end": "2024-01-04",
        "interval": "1d",
        "auto_adjust": True,
        "progress": False,
        "threads": False,
        "multi_level_index": False,
    }


def test_load_yahoo_close_disables_adjustment_for_execution_prices(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    def fake_download(ticker: str, **kwargs: object) -> pd.DataFrame:
        captured["ticker"] = ticker
        captured.update(kwargs)
        return pd.DataFrame(
            {"Close": [100.0, 101.0]},
            index=pd.to_datetime(["2024-01-02", "2024-01-03"]),
        )

    monkeypatch.setattr("portfolio_engine.data.loaders.yf.download", fake_download)

    prices = load_yahoo_close("SPY", "2024-01-02", "2024-01-04")

    assert prices.tolist() == [100.0, 101.0]
    assert captured["auto_adjust"] is False


@pytest.mark.parametrize(
    "frame",
    [
        pd.DataFrame(),
        pd.DataFrame(
            {"Close": [100.0, float("nan")]},
            index=pd.to_datetime(["2024-01-02", "2024-01-03"]),
        ),
        pd.DataFrame(
            {"Close": [100.0, 0.0]},
            index=pd.to_datetime(["2024-01-02", "2024-01-03"]),
        ),
    ],
)
def test_load_yahoo_adjusted_close_rejects_invalid_data(
    monkeypatch: pytest.MonkeyPatch, frame: pd.DataFrame
) -> None:
    monkeypatch.setattr(
        "portfolio_engine.data.loaders.yf.download", lambda *_args, **_kwargs: frame
    )

    with pytest.raises(ValueError):
        load_yahoo_adjusted_close("SPY", "2024-01-02", "2024-01-04")


def test_load_yahoo_adjusted_close_validates_request_dates() -> None:
    with pytest.raises(ValueError, match="earlier"):
        load_yahoo_adjusted_close("SPY", "2024-01-04", "2024-01-04")
    with pytest.raises(ValueError, match="valid date"):
        load_yahoo_adjusted_close("SPY", "not-a-date", "2024-01-04")
