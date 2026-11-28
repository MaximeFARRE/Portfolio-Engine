"""Independent references for performance conventions and comparisons."""
from copy import deepcopy
import json
import sys

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.strategy_lab.analytics import analyze, compare
from portfolio_engine.strategy_lab.backtest import _simulate


def sample():
    dates = pd.to_datetime(['2024-01-30', '2024-01-31', '2024-02-01'])
    prices = pd.DataFrame({'A': [100., 110., 99.]}, index=dates)
    benchmark = pd.Series([100., 105., 110.], index=dates)
    result = _simulate(prices, {'A': 1}, benchmark=benchmark)
    result.metadata['currency'] = 'USD'
    return result


def test_performance_metrics_and_calendar_returns():
    result = sample()
    result.metadata.update({'currency': 'USD', 'index_proxy': True, 'availability': 'assumed_next_session'})
    a = analyze(result, risk_free=0.0, annualization=252, rolling_window=2)
    assert a.metrics['total_return'] == pytest.approx(-.01)
    assert a.metrics['max_drawdown'] == pytest.approx(-.1)
    assert a.metrics['volatility'] == pytest.approx(np.std([.1, -.1], ddof=1) * np.sqrt(252))
    assert a.metrics['sharpe'] == pytest.approx(0, abs=1e-12)
    assert a.metrics['benchmark_total_return'] == pytest.approx(.1)
    assert a.metrics['excess_total_return'] == pytest.approx(-.11)
    assert a.monthly_returns['2024-01'] == pytest.approx(.1)
    assert a.monthly_returns['2024-02'] == pytest.approx(-.1)
    assert a.annual_returns['2024'] == pytest.approx(-.01)
    assert a.rolling['volatility'].iloc[-1] == pytest.approx(np.std([.1, -.1], ddof=1) * np.sqrt(252))
    assert a.rolling['return'].iloc[-1] == pytest.approx(-.01)
    assert a.base_100.tolist() == pytest.approx([100, 110, 99])
    assert a.metadata['index_proxy'] is True
    assert a.metadata['availability'] == 'assumed_next_session'


def test_initial_fees_are_in_total_and_drawdown():
    p = pd.DataFrame({'A': [100., 100., 100.]}, index=pd.date_range('2024-01-01', periods=3))
    result = _simulate(p, {'A': 1}, fee_rate=.01)
    a = analyze(result, rolling_window=2)
    assert a.metrics['total_return'] == pytest.approx(1/1.01-1)
    assert a.metrics['max_drawdown'] == pytest.approx(1/1.01-1)
    assert a.monthly_returns.iloc[0] == pytest.approx(1/1.01-1)
    assert a.metrics['fees'] == pytest.approx(1_000_000 - result.nav.iloc[-1])
    assert a.metrics['rebalance_dates'] == 0
    assert a.metrics['sharpe'] is None


def test_turnover_half_weight_change_including_cash():
    p = pd.DataFrame({'A': [100., 120., 120.], 'B': [100., 100., 100.]},
                     index=pd.to_datetime(['2024-01-30', '2024-01-31', '2024-02-01']))
    r = _simulate(p, {'A': .5, 'B': .5}, rebalance='monthly')
    a = analyze(r)
    assert a.metrics['turnover'] == pytest.approx(5/110)
    assert a.metrics['orders'] == 4
    assert a.metrics['initial_orders'] == 2
    assert a.metrics['rebalance_dates'] == 1


def test_turnover_with_fees_for_full_rotation():
    p = pd.DataFrame({'A': [100., 100., 100.], 'B': [100., 100., 100.]},
                     index=pd.date_range('2024-01-01', periods=3))
    result = _simulate(p, {'A': 0, 'B': 1}, decisions={'2024-01-02': {'A': 1}}, fee_rate=.01)
    a = analyze(result)
    assert a.metrics['turnover'] == pytest.approx(1.)
    assert a.metrics['fees'] == pytest.approx(result.transactions.commission.sum())


def test_risk_free_conversion_and_benchmark_beta():
    a = analyze(sample(), risk_free=.05, annualization=252, rolling_window=2)
    rf = 1.05 ** (1/252) - 1
    returns = np.array([.1, -.1])
    bench = np.array([.05, 110/105-1])
    expected_beta = np.cov(returns, bench, ddof=1)[0, 1] / np.var(bench, ddof=1)
    assert a.metrics['sharpe'] == pytest.approx((returns.mean()-rf)/np.std(returns, ddof=1)*np.sqrt(252))
    assert a.metrics['beta'] == pytest.approx(expected_beta)
    assert a.metrics['alpha'] == pytest.approx(((returns.mean()-rf)-expected_beta*(bench.mean()-rf))*252)


def test_constant_returns_ratios_undefined():
    dates = pd.date_range('2024-01-01', periods=4)
    p = pd.DataFrame({'A': [100., 110., 121., 133.1]}, index=dates)
    a = analyze(_simulate(p, {'A': 1}, benchmark=p.A), rolling_window=2)
    assert a.metrics['volatility'] == 0
    assert a.metrics['sharpe'] is None
    assert a.metrics['beta'] is None
    assert a.metrics['information_ratio'] is None
    assert pd.isna(a.rolling['sharpe'].iloc[-1])


def test_reject_misalignment_and_invalid_data():
    result = sample()
    other = deepcopy(result)
    other.nav.index = other.nav.index + pd.Timedelta(days=1)
    with pytest.raises(ValueError, match='different session'):
        compare({'one': result, 'two': other})
    other = deepcopy(result)
    other.benchmark.iloc[1] = float('nan')
    with pytest.raises(ValueError, match='without gaps'):
        analyze(other)
    with pytest.raises(ValueError, match='risk-free'):
        analyze(result, risk_free=-1)
    other = deepcopy(result)
    other.metadata['currency'] = 'EUR'
    result.metadata['currency'] = 'USD'
    with pytest.raises(ValueError, match='currency'):
        compare({'one': result, 'two': other})


def test_cli_comparison_uses_shared_analytics(monkeypatch, tmp_path, capsys):
    from portfolio_engine import cli
    from portfolio_engine.strategy_lab import runs
    result = sample()
    monkeypatch.setattr(runs, 'run_backtest', lambda **kwargs: result)
    config = tmp_path / 'config.json'
    config.write_text(json.dumps({'runs': {'a': {}, 'b': {}}, 'rolling_window': 2}))
    monkeypatch.setattr(sys, 'argv', ['pe', 'analytics', str(config), '--details'])
    cli.main()
    out = json.loads(capsys.readouterr().out)
    assert out['runs']['a']['metrics']['total_return'] == pytest.approx(-.01)
    assert len(out['base_100']) == 3
    assert 'b' in out['benchmarks']


def test_multiple_benchmarks_keep_provenance_and_initial_fees():
    result = sample()
    result.metadata.update({'currency': 'USD', 'warning': 'exploratory'})
    benchmark = deepcopy(result)
    benchmark.nav = benchmark.nav * .99
    benchmark.metadata = {**benchmark.metadata, 'index_proxy': True}
    compared = compare({'strategy': result}, benchmark_runs={'reference': benchmark})
    metrics = compared['relative_metrics']['strategy']['reference']
    assert metrics['benchmark_total_return'] == pytest.approx(.99 * .99 - 1)
    assert compared['reference_runs']['reference'].metadata['index_proxy'] is True
    assert compared['runs']['strategy'].metadata['warning'] == 'exploratory'


def test_same_benchmark_must_not_change_between_runs():
    one = sample()
    one.metadata.update({'currency': 'USD', 'benchmark': 'INDEX'})
    two = deepcopy(one)
    two.benchmark.iloc[-1] *= 1.01
    with pytest.raises(ValueError, match='differs between runs'):
        compare({'a': one, 'b': two})


def test_recorded_cash_and_correlations_require_matching_sessions():
    from portfolio_engine.strategy_lab.analytics import recorded_comparison
    def record(cash, returns, currency="USD"):
        return {"result": {"cash": cash, "nav": {"a": 100, "b": 200, "c": 100},
                           "metadata": {"currency": currency}, "analytics": {"returns": returns}}}
    one = record({"a": 25, "b": 40, "c": 0}, {"a": None, "b": .1, "c": -.1})
    two = record({"a": 0, "b": 0, "c": 0}, {"a": None, "b": .2, "c": -.2})
    result = recorded_comparison({"one": one, "two": two})
    assert result["cash_weights"]["one"].tolist() == pytest.approx([.25, .2, 0])
    assert result["correlation"].loc["one", "two"] == pytest.approx(1)
    assert result["comparison_warning"] is None
    two["result"]["analytics"]["returns"] = {"a": None, "b": .2, "d": -.2}
    result = recorded_comparison({"one": one, "two": two})
    assert result["correlation"] is None
    assert "dates differ" in result["comparison_warning"]
    two["result"]["cash"] = {"a": 1}
    assert "two" not in recorded_comparison({"one": one, "two": two})["cash_weights"]


def test_recorded_comparison_rejects_missing_returns_and_currencies():
    from portfolio_engine.strategy_lab.analytics import recorded_comparison
    def run(currency, values):
        return {"result": {"metadata": {"currency": currency}, "analytics": {"returns": values}}}
    returns = {"2020-01-01": None, "2020-01-02": .01, "2020-01-03": None, "2020-01-04": .02}
    assert "missing observations" in recorded_comparison({"a": run("USD", returns), "b": run("USD", returns)})["comparison_warning"]
    assert "Currencies" in recorded_comparison({"a": run("USD", returns), "b": run("EUR", returns)})["comparison_warning"]


def test_recorded_comparison_reports_different_fees_and_provenance():
    from portfolio_engine.strategy_lab.analytics import recorded_comparison
    base = {"result": {"nav": {"2024-01-01": 100, "2024-01-02": 110, "2024-01-03": 99},
                       "cash": {"2024-01-01": 0, "2024-01-02": 0, "2024-01-03": 0},
                       "metadata": {"currency": "USD", "fee_rate": .001, "price_fields": {"A": "adjusted_close"},
                                    "input_hash_sha256": "first"},
                       "analytics": {"returns": {"2024-01-01": None, "2024-01-02": .1, "2024-01-03": -.1},
                                     "metadata": {"risk_free": 0, "annualization": 252}}}}
    other = deepcopy(base)
    other["result"]["metadata"].update(fee_rate=.002, input_hash_sha256="second")
    warning = recorded_comparison({"a": base, "b": other})["provenance_warning"]
    assert "fee_rate" in warning and "input_hash_sha256" in warning
