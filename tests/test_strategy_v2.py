"""Independent examples for decisions, warm-up, causality and BT integration."""
import pandas as pd
import pytest

from portfolio_engine.strategy_lab.strategies import generate_targets
from portfolio_engine.strategy_lab.backtest import _simulate, run_backtest


def panel():
    return pd.DataFrame({'A': [100., 110., 90., 120., 130., 110., 150.],
                         'B': [100., 105., 110., 100., 90., 120., 125.]},
                        index=pd.date_range('2024-01-01', periods=7))


def targets(name, **kwargs):
    return generate_targets(panel(), name, {'A': .6, 'B': .4}, frequency='daily', **kwargs)


def test_passive_families():
    assert targets('buy_hold') == {}
    assert next(iter(targets('equal_weight').values())) == {'A': .5, 'B': .5}
    assert next(iter(targets('fixed_allocation').values())) == {'A': .6, 'B': .4}


@pytest.mark.parametrize('family', ['sma', 'ema'])
def test_trend_warmup_and_available_observation(family):
    t = targets(family, params={'window': 2})
    assert '2024-01-02' not in t
    assert t['2024-01-03'] == {'A': 1., 'B': 0.}  # Jan 2: 110 > SMA 105 / EMA 106.67
    assert t['2024-01-04'] == {'A': 0., 'B': 0.}  # Jan 3: 90 below average


def test_momentum_and_rotation():
    p = {'window': 1}
    assert targets('absolute_momentum', params=p)['2024-01-03'] == {'A': 1., 'B': 0.}
    assert targets('relative_momentum', params=p)['2024-01-04'] == {'A': 0., 'B': 1.}
    assert targets('dual_momentum', params=p)['2024-01-04'] == {'A': 0., 'B': 1.}
    assert targets('leveraged_rotation', params=p)['2024-01-03'] == {'A': 0., 'B': 1.}
    assert targets('leveraged_rotation', params=p)['2024-01-04'] == {'A': 1., 'B': 0.}


def test_dual_momentum_uses_independent_absolute_window():
    p = pd.DataFrame({'A': [100., 90., 95., 96., 97.], 'B': [100., 80., 81., 82., 83.]},
                     index=pd.date_range('2024-01-01', periods=5))
    result = generate_targets(p, 'dual_momentum', {'A': .5, 'B': .5}, frequency='daily',
                              params={'window': 1, 'absolute_window': 2})
    # Jan 3 relative momentum selects A, but A is below its Jan 1 price.
    assert result['2024-01-04'] == {'A': 0., 'B': 0.}


def test_volatility_target_independent_calculation():
    t = targets('volatility_targeting', params={'window': 2, 'annualization': 1, 'target_volatility': .1})
    # Jan 3: returns .1 and -2/11, sample standard deviation = |r1-r2| / sqrt(2).
    expected = .1 / ((.1 + 2/11) / 2**.5)
    assert t['2024-01-04']['A'] == pytest.approx(expected)
    assert '2024-01-03' not in t


def test_zero_volatility_goes_to_cash():
    p = panel() * 0 + 100
    result = generate_targets(p, 'volatility_targeting', {'A': 1., 'B': 0.},
                              params={'window': 2}, frequency='daily')
    assert result['2024-01-04'] == {'A': 0., 'B': 0.}


@pytest.mark.parametrize('family', ['sma', 'ema', 'absolute_momentum', 'relative_momentum', 'dual_momentum', 'volatility_targeting', 'leveraged_rotation'])
def test_future_values_cannot_change_past_decisions(family):
    p = panel()
    before = generate_targets(p, family, {'A': .6, 'B': .4}, frequency='daily', params={'window': 2})
    p.loc['2024-01-05':] *= 10
    after = generate_targets(p, family, {'A': .6, 'B': .4}, frequency='daily', params={'window': 2})
    for day in before:
        if day <= '2024-01-05':
            assert before[day] == after[day]


def test_signal_executes_once_after_decision():
    p = panel()
    t = targets('sma', params={'window': 2})
    r = _simulate(p, {'A': 0., 'B': 0.}, decisions=t)
    assert r.weights.loc['2024-01-03', 'A'] == 0
    assert r.weights.loc['2024-01-04', 'A'] == pytest.approx(1)
    assert r.transactions.index[0][0] == pd.Timestamp('2024-01-04')


def test_limits_fail_explicitly():
    with pytest.raises(ValueError, match='Maximum exposure'):
        targets('leveraged_rotation', params={'window': 1}, exposure_factors={'A': 1, 'B': 2}, max_exposure=1.5)
    with pytest.raises(ValueError, match='Maximum weight'):
        targets('relative_momentum', params={'window': 1}, max_weights={'A': .5, 'B': .5})
    with pytest.raises(ValueError, match='Minimum exposure'):
        targets('absolute_momentum', params={'window': 1}, exposure_factors={'A': 1, 'B': 0}, min_exposure=.7)
    with pytest.raises(ValueError, match='availability_lag'):
        targets('sma', availability_lag=0)


def test_active_real_data_requires_assumption(market_prices):
    market_prices(panel())
    args = ({'A': 1., 'B': 0.}, '2024-01-01', '2024-01-07')
    with pytest.raises(ValueError, match='not point-in-time'):
        run_backtest(*args, currency='USD', strategy={'name': 'sma', 'params': {'window': 2}, 'frequency': 'daily'})
    r = run_backtest(*args, currency='USD', strategy={'name': 'sma', 'params': {'window': 2}, 'frequency': 'daily'}, availability='assumed_next_session')
    assert r.weights.loc['2024-01-03', 'A'] == 0
    assert r.weights.loc['2024-01-04', 'A'] == pytest.approx(1)
    assert r.metadata['availability'] == 'assumed_next_session'


def test_rotation_requires_verified_etf_metadata(monkeypatch, market_prices):
    from portfolio_engine import data
    market_prices(panel())
    with pytest.raises(ValueError, match='ETF identity'):
        run_backtest({'A': 1., 'B': 0.}, '2024-01-01', '2024-01-07', currency='USD',
                     strategy={'name': 'leveraged_rotation', 'params': {'window': 1}, 'frequency': 'daily'},
                     leverage={'A': 1, 'B': 2}, availability='assumed_next_session')
    def metadata(asset):
        return {'currency': 'USD', 'frequency': 'D', 'kind': 'market', 'value_kind': 'price',
                'adjustment': 'total return', 'metadata': {'instrument_type': 'etf', 'adjusted_close': 'split and dividend adjusted',
                'leverage_factor': 1 if asset == 'A' else 2, 'leverage_reset': 'daily'}}
    monkeypatch.setattr(data, 'metadata', metadata)
    result = run_backtest({'A': 1., 'B': 0.}, '2024-01-01', '2024-01-07', currency='USD',
                          strategy={'name': 'leveraged_rotation', 'params': {'window': 1}, 'frequency': 'daily'},
                          leverage={'A': 1, 'B': 2}, availability='assumed_next_session')
    assert result.exposure.loc['2024-01-04'] == pytest.approx(2)

def test_warmup_uses_only_prior_observations_and_does_not_trade_before_window(market_prices):
    p = panel()
    p.loc['2024-01-03', 'A'] = 115.0
    market_prices(p)
    options = dict(initial_weights={'A': 1, 'B': 0}, start='2024-01-04', end='2024-01-07',
                   currency='USD', warmup_start='2024-01-01', availability='assumed_next_session',
                   strategy={'name': 'sma', 'params': {'window': 2}, 'frequency': 'daily'})
    result = run_backtest(**options)
    assert result.metadata['decisions']['2024-01-04']['A'] == 1
    assert str(result.transactions.index[0][0].date()) == '2024-01-05'
    assert result.nav.iloc[0] == 1_000_000
    p.loc['2024-01-04':, 'A'] *= .5
    changed = run_backtest(**options)
    assert changed.metadata['decisions']['2024-01-04'] == result.metadata['decisions']['2024-01-04']


def test_volatility_targeting_rejects_invalid_annualization():
    from portfolio_engine.strategy_lab.strategies import strategy_parameters

    for bad in (0, -1, True, "252", 367):
        with pytest.raises(ValueError, match="annualization"):
            strategy_parameters("volatility_targeting", {"annualization": bad})


def test_portfolio_volatility_targeting_scales_multi_asset_sleeve():
    p = panel()
    p["B"] = [100, 102, 99, 103, 101, 105, 104]
    sleeve = {"A": 0.6, "B": 0.4}
    targets = generate_targets(
        p, "portfolio_volatility_targeting", sleeve,
        params={"window": 3, "annualization": 252, "target_volatility": 0.15, "max_allocation": 1.0},
        frequency="daily",
    )
    assert targets
    day = next(iter(targets))
    idx = p.index.get_loc(pd.Timestamp(day)) - 1
    port_ret = (p.pct_change(fill_method=None) * pd.Series(sleeve)).sum(axis=1)
    expected_vol = port_ret.iloc[idx - 2:idx + 1].std(ddof=1) * (252 ** 0.5)
    expected_scale = min(0.15 / expected_vol, 1.0)
    assert targets[day]["A"] == pytest.approx(0.6 * expected_scale)
    assert targets[day]["B"] == pytest.approx(0.4 * expected_scale)
