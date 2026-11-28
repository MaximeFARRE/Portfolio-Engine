"""Analytical references for BT integration and execution timing."""
import json
import sys

import pandas as pd
import pytest

from portfolio_engine.strategy_lab.backtest import _simulate, run_backtest


def prices(values, dates=None):
    return pd.DataFrame(values, index=pd.to_datetime(dates or ['2024-01-02', '2024-01-03', '2024-01-04']))


def test_buy_and_hold_and_benchmark():
    p = prices({'A': [100, 110, 99]})
    r = _simulate(p, {'A': 1}, benchmark=p.A)
    assert r.nav.tolist() == pytest.approx([1e6, 1.1e6, 990000])
    assert (r.nav / r.nav.cummax() - 1).min() == pytest.approx(-0.1)
    assert r.benchmark.tolist() == pytest.approx(r.nav.tolist())
    assert len(r.transactions) == 1


def test_60_40_drift_and_cash():
    p = prices({'A': [100, 120, 120], 'B': [100, 100, 100]})
    r = _simulate(p, {'A': .6, 'B': .4})
    assert r.nav.iloc[-1] == pytest.approx(1_120_000)
    assert r.weights.iloc[-1].tolist() == pytest.approx([72/112, 40/112])
    c = _simulate(p, {'A': .4, 'B': .3})
    assert c.cash.iloc[-1] == pytest.approx(300000)
    assert c.nav.iloc[-1] == pytest.approx(1080000)


def test_periodic_rebalance_executes_next_observation():
    p = prices({'A': [100, 120, 120], 'B': [100, 100, 100]},
               ['2024-01-30', '2024-01-31', '2024-02-01'])
    r = _simulate(p, {'A': .5, 'B': .5}, rebalance='monthly')
    assert r.weights.loc['2024-01-31', 'A'] == pytest.approx(60/110)
    assert r.weights.loc['2024-02-01', 'A'] == pytest.approx(.5)
    assert len(r.transactions.loc['2024-02-01']) == 2


def test_signal_rotation_and_real_leverage_exposure():
    p = prices({'X1': [100, 110, 121], 'X2': [100, 120, 144]})
    r = _simulate(p, {'X1': 1, 'X2': 0}, decisions={'2024-01-03': {'X2': 1}},
                  leverage={'X1': 1, 'X2': 2})
    assert r.nav.tolist() == pytest.approx([1e6, 1.1e6, 1.21e6])
    assert r.weights.loc['2024-01-03', 'X1'] == pytest.approx(1)
    assert r.weights.loc['2024-01-04', 'X2'] == pytest.approx(1)
    assert r.exposure.tolist() == pytest.approx([1, 1, 2])
    assert len(r.transactions.loc['2024-01-04']) == 2


def test_fees_and_positions_reconcile():
    p = prices({'A': [100, 100, 100]})
    r = _simulate(p, {'A': 1}, fee_rate=.01)
    assert r.nav.iloc[-1] == pytest.approx(1_000_000 / 1.01)
    assert r.transactions.commission.sum() == pytest.approx(1e6 - r.nav.iloc[-1])
    assert r.cash.iloc[-1] + r.positions.iloc[-1, 0] * 100 == pytest.approx(r.nav.iloc[-1])


def test_rotation_with_fees_and_cash_only():
    p = prices({'A': [100, 100, 100], 'B': [100, 100, 100]})
    r = _simulate(p, {'A': 0, 'B': 1}, decisions={'2024-01-03': {'A': 1}}, fee_rate=.01)
    # Initial purchase costs 1%; the rotation sells B then buys A, each at 1%.
    expected = 1_000_000 / 1.01 * .99 / 1.01
    assert r.nav.iloc[-1] == pytest.approx(expected)
    assert r.cash.iloc[-1] == pytest.approx(0, abs=1e-6)
    assert r.weights.loc['2024-01-04', 'A'] == pytest.approx(1)
    assert r.transactions.commission.sum() == pytest.approx(1_000_000 - expected)
    cash = _simulate(p, {'A': 0, 'B': 0})
    assert cash.nav.tolist() == [1_000_000] * 3
    assert cash.cash.tolist() == [1_000_000] * 3
    assert cash.transactions.empty


def test_reject_invalid_inputs():
    p = prices({'A': [100, 110, 120]})
    for weights in ({'A': -1}, {'A': 1.1}, {'B': 1}):
        with pytest.raises(ValueError):
            _simulate(p, weights)
    with pytest.raises(ValueError, match='subsequent'):
        _simulate(p, {'A': 1}, decisions={'2024-01-04': {'A': 1}})
    with pytest.raises(ValueError, match='every asset'):
        _simulate(p, {'A': 1}, leverage={})
    with pytest.raises(ValueError, match='Benchmark'):
        _simulate(p, {'A': 1}, benchmark=p.A.iloc[:-1])
    p.iloc[1, 0] = float('nan')
    with pytest.raises(ValueError, match='present'):
        _simulate(p, {'A': 1})


def test_public_boundary_and_cli_same_output(monkeypatch, tmp_path):
    from portfolio_engine import data
    p = prices({'A': [100, 110, 99]})
    monkeypatch.setattr(data, 'metadata', lambda _: {'currency': 'USD', 'adjustment': 'total return', 'value_kind': 'index level', 'kind': 'macro', 'frequency': 'D'})
    monkeypatch.setattr(data, 'get', lambda identifier, **kwargs: p[identifier])
    monkeypatch.setattr(data, 'health', lambda: pd.DataFrame([{'series_id': 'A', 'issues': '', 'stale': False, 'last_sync_status': 'success'}]))
    config = {'initial_weights': {'A': 1}, 'start': '2024-01-02', 'end': '2024-01-04', 'currency': 'USD'}
    with pytest.raises(ValueError, match='index'):
        run_backtest(**config)
    config['allow_index_proxy'] = True
    expected = run_backtest(**config)
    from portfolio_engine import cli
    path = tmp_path / 'config.json'
    path.write_text(json.dumps(config))
    monkeypatch.setattr(sys, 'argv', ['pe', 'backtest', str(path), '--details'])
    from io import StringIO
    stdout = StringIO()
    monkeypatch.setattr(sys, 'stdout', stdout)
    cli.main()
    output = json.loads(stdout.getvalue())
    assert list(output['nav'].values()) == pytest.approx(expected.nav.tolist())
    assert len(output['transactions']) == 1
    assert output['exposure'] is None


def test_verified_field_coverage_and_no_raw_close_fallback(market_prices, monkeypatch):
    from portfolio_engine import data

    dates = pd.date_range("2024-01-01", periods=4)
    panel = pd.DataFrame({"A": [100., 105., 110., 120.]}, index=dates)
    market_prices(panel)
    spec = dict(initial_weights={"A": 1}, start="2024-01-01", end="2024-01-04",
                currency="USD", allow_index_proxy=True, expected_sessions=list(dates))
    result = run_backtest(**spec)
    assert result.nav.iloc[-1] == pytest.approx(1_200_000)
    assert result.metadata["price_fields"] == {"A": "adjusted_close"}
    assert not result.metadata["index_proxy"]
    assert result.metadata["coverage"]["calendar"] == "matches supplied sessions"

    market_prices(panel.drop(dates[1]))
    with pytest.raises(ValueError, match="expected sessions"):
        run_backtest(**spec)

    market_prices(panel.assign(A=[100., None, 110., 120.]))
    with pytest.raises(ValueError, match="finite, positive"):
        run_backtest(**spec)

    monkeypatch.setattr(data, "metadata", lambda name: {
        "kind": "market", "value_kind": "price", "currency": "USD", "frequency": "D",
        "adjustment": "not total return; unadjusted close",
    })
    with pytest.raises(ValueError, match="Total-return price field"):
        run_backtest(**spec)
