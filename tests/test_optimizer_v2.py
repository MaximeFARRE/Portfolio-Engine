"""Analytical and causality checks for Skfolio and the BT boundary."""
import numpy as np
import pandas as pd
import pytest

from portfolio_engine.strategy_lab.optimization import historical_backtest, optimize_returns


@pytest.fixture
def returns():
    return pd.DataFrame({'A': [.01, .01, -.01, -.01]*12,
                         'B': [.02, -.02, .02, -.02]*12})


def test_reference_allocations_and_risk_contributions(returns):
    equal = optimize_returns(returns, 'equal_weight')
    assert list(equal.weights.values()) == pytest.approx([.5, .5])
    for method, expected in [('min_variance', [.8, .2]), ('markowitz', [.8, .2]),
                             ('risk_parity', [2/3, 1/3]), ('hrp', [.8, .2]),
                             ('max_diversification', [2/3, 1/3]), ('min_cvar', [1, 0])]:
        result = optimize_returns(returns, method)
        assert list(result.weights.values()) == pytest.approx(expected, abs=.002)
        assert sum(result.risk_contributions.values()) == pytest.approx(result.volatility)


def test_max_sharpe_against_analytical_tangency(returns):
    x = returns + pd.Series({'A': .003, 'B': .001})
    expected = np.linalg.solve(x.cov().to_numpy(), x.mean().to_numpy())
    expected /= expected.sum()
    result = optimize_returns(x, 'max_sharpe')
    assert list(result.weights.values()) == pytest.approx(expected, abs=.002)


def test_constraints_and_turnover(returns):
    r = optimize_returns(returns, 'min_variance', max_weights={'A': .6, 'B': 1})
    assert r.weights['A'] == pytest.approx(.6, abs=1e-4)
    r = optimize_returns(returns, 'min_variance', exposure_factors={'A': 1, 'B': 2}, min_exposure=1.5)
    assert r.weights['B'] >= .5 - 1e-5
    r = optimize_returns(returns, 'min_variance', previous_weights={'A': 0, 'B': 1}, max_turnover=.1)
    assert sum(abs(r.weights[k] - {'A': 0, 'B': 1}[k]) for k in r.weights) / 2 <= .10001
    with pytest.raises(ValueError, match='not supported'):
        optimize_returns(returns, 'hrp', previous_weights={'A': 0, 'B': 1}, max_turnover=.1)
    with pytest.raises(ValueError, match='bounds'):
        optimize_returns(returns, 'min_variance', max_weights=.4)
    with pytest.raises(ValueError, match='exposure'):
        optimize_returns(returns, 'equal_weight', exposure_factors={'A': 1, 'B': 2}, max_exposure=1.1)


def test_efficient_frontier(returns):
    x = returns + pd.Series({'A': .003, 'B': .001})
    result = optimize_returns(x, 'min_variance', frontier_size=4)
    frontier = result.metadata['frontier']
    assert len(frontier) == 4
    for point in frontier:
        assert sum(point['weights'].values()) == pytest.approx(1)
        assert point['volatility'] > 0
    assert frontier[-1]['expected_return'] > frontier[0]['expected_return']


def test_invalid_returns_are_rejected(returns):
    returns.iloc[1, 0] = float('nan')
    with pytest.raises(ValueError, match='no gaps'):
        optimize_returns(returns, 'min_variance')
    with pytest.raises(ValueError, match='Unknown'):
        optimize_returns(returns, 'unknown')


def test_inaccurate_solver_result_is_not_accepted(returns, monkeypatch):
    import warnings
    from skfolio.optimization import MeanRisk
    def inaccurate(*args, **kwargs):
        warnings.warn('Solution may be inaccurate. Try changing the solver params or the scale.', UserWarning, stacklevel=2)
    monkeypatch.setattr(MeanRisk, 'fit', inaccurate)
    with pytest.raises(ValueError, match='inaccurate'):
        optimize_returns(returns, 'min_variance')


def test_historical_causality_and_execution(market_prices):
    dates = pd.bdate_range('2024-01-01', periods=85)
    rng = np.random.default_rng(11)
    p = pd.DataFrame(100 * np.cumprod(1 + rng.normal(.0005, .01, (len(dates), 2)), axis=0), index=dates, columns=['A','B'])
    reads = market_prices(p)
    kwargs = dict(assets=['A','B'], start='2024-01-01', end='2024-04-30', currency='USD', method='min_variance',
                  lookback=10, frequency='monthly', availability='assumed_next_session')
    factors = {'A': 1., 'B': 2.}
    before = historical_backtest(**kwargs, exposure_factors=factors)
    assert len(reads) == 2
    pd.testing.assert_series_equal(before.exposure, (before.weights.A + 2 * before.weights.B).rename('exposure'))
    with pytest.raises(ValueError, match='must match'):
        historical_backtest(**kwargs, exposure_factors=factors, leverage={'A': 1., 'B': 1.})
    decisions = before.metadata['decisions']
    first = next(iter(decisions))
    i = p.index.get_loc(pd.Timestamp(first))
    expected = optimize_returns(p.pct_change(fill_method=None).iloc[i-10:i], 'min_variance').weights
    assert decisions[first] == pytest.approx(expected)
    assert before.transactions.index[0][0] == p.index[i+1]
    p.loc[p.index >= pd.Timestamp('2024-03-15')] *= 2
    after = historical_backtest(**kwargs)
    for day, weights in decisions.items():
        if day < '2024-03-15':
            assert after.metadata['decisions'][day] == pytest.approx(weights)
    with pytest.raises(ValueError, match='turnover'):
        historical_backtest(**kwargs, previous_weights={'A': .5, 'B': .5}, max_turnover=.2)
    with pytest.raises(ValueError, match='availability'):
        historical_backtest(**{**kwargs, 'availability': None})
    assert historical_backtest(**kwargs, calendar_policy='intersection').metadata['coverage']['calendar_policy'] == 'intersection'

def test_max_sharpe_rejects_non_positive_excess_and_reports_infeasible_domain(returns):
    shifted = returns - returns.mean() - .01
    with pytest.raises(ValueError, match="positive expected excess return"):
        optimize_returns(shifted, "max_sharpe")

    limited = shifted.copy()
    allowed = limited.columns[0]
    limited[allowed] += .02
    with pytest.raises(ValueError, match="positive expected excess return"):
        optimize_returns(limited, "max_sharpe", max_weights={allowed: 0.})


def test_skfolio_advanced_methods_nco_cdar_and_black_litterman():
    rng = np.random.default_rng(42)
    dates = pd.bdate_range("2022-01-03", periods=160)
    returns = pd.DataFrame(
        {
            "A": rng.normal(0.0003, 0.012, size=len(dates)),
            "B": rng.normal(0.0003, 0.012, size=len(dates)),
            "C": rng.normal(0.0002, 0.006, size=len(dates)),
        },
        index=dates,
    )

    nco = optimize_returns(returns, "nco")
    cdar = optimize_returns(returns, "min_cdar")
    assert np.isclose(sum(nco.weights.values()), 1.0, atol=1e-6)
    assert np.isclose(sum(cdar.weights.values()), 1.0, atol=1e-6)
    assert all(w >= -1e-6 for w in nco.weights.values())
    assert all(w >= -1e-6 for w in cdar.weights.values())

    with pytest.raises(ValueError, match="requires at least one non-empty view"):
        optimize_returns(returns, "black_litterman")

    bl_bull_a = optimize_returns(
        returns,
        "black_litterman",
        views=["A - B == 0.0020"],
        view_confidences=[0.85],
    )
    bl_bull_b = optimize_returns(
        returns,
        "black_litterman",
        views=["B - A == 0.0020"],
        view_confidences=[0.85],
    )
    assert np.isclose(sum(bl_bull_a.weights.values()), 1.0, atol=1e-6)
    assert bl_bull_a.weights["A"] > bl_bull_b.weights["A"]
    assert bl_bull_b.weights["B"] > bl_bull_a.weights["B"]
