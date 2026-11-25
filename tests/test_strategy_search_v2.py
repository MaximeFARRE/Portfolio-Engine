"""Chronological strategy search references with deterministic synthetic prices."""
from copy import deepcopy
import json
import sys

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.strategy_lab.backtest import _simulate
from portfolio_engine.strategy_lab.strategy_optimization import _dominates, search_strategies


PERIODS = {'research': ['2020-01-01', '2020-02-28'],
           'validation': ['2020-03-02', '2020-04-30'],
           'test': ['2020-05-01', '2020-06-30']}
BASE = {'initial_weights': {'A': .5, 'B': .5}, 'currency': 'USD'}
SPACE = {'initial_weights.A': [0.0, 1.0], 'initial_weights.B': [0.0, 1.0]}


@pytest.fixture
def setup_prices(monkeypatch):
    from portfolio_engine.strategy_lab import strategy_optimization as module
    dates = pd.bdate_range('2020-01-01', '2020-06-30')
    prices = pd.DataFrame({'A': 100 * (1.002 ** np.arange(len(dates))),
                           'B': 100 * (1.001 ** np.arange(len(dates)))}, index=dates)
    calls = []
    def backtest(initial_weights, start, end, currency):
        calls.append((start, end))
        frame = prices.loc[start:end]
        result = _simulate(frame, initial_weights)
        result.metadata.update({'currency': currency, 'input_hash_sha256': start, 'warning': 'synthetic'})
        return result
    monkeypatch.setattr(module, 'run_backtest', backtest)
    return prices, calls


def test_grid_is_complete_and_test_only_selected_once(setup_prices):
    _, calls = setup_prices
    result = search_strategies(BASE, SPACE, PERIODS, objectives=['cagr', 'max_drawdown'])
    assert len(result['trials']) == 4
    assert [x['status'] for x in result['trials']].count('failed') == 1
    assert len(result['heatmap_cells']) == 3
    assert len(result['sensitivity']) == 4
    assert result['selected'] in result['pareto']
    assert result['final_test']['metadata']['warning'] == 'synthetic'
    assert calls.count(tuple(PERIODS['test'])) == 1
    assert result['provenance']['research']['warning'] == 'synthetic'


def test_final_period_cannot_change_selection(setup_prices):
    prices, _ = setup_prices
    before = search_strategies(BASE, SPACE, PERIODS, objectives=['cagr'])
    mask = prices.index >= '2020-05-01'
    prices.loc[mask, 'A'] *= np.linspace(1, .2, mask.sum())
    after = search_strategies(BASE, SPACE, PERIODS, objectives=['cagr'])
    assert before['selected'] == after['selected']
    assert before['ranking'] == after['ranking']
    assert before['trials'] == after['trials']
    assert before['final_test']['metrics']['total_return'] != after['final_test']['metrics']['total_return']


def test_optuna_seed_reproduces_choices_and_selection(setup_prices):
    options = dict(objectives=['cagr', 'max_drawdown'], method='optuna', n_trials=8, seed=19)
    a = search_strategies(BASE, SPACE, PERIODS, **options)
    b = search_strategies(BASE, SPACE, PERIODS, **options)
    assert [x['parameters'] for x in a['trials']] == [x['parameters'] for x in b['trials']]
    assert a['selected'] == b['selected']


def test_optuna_single_objective(setup_prices):
    result = search_strategies(BASE, SPACE, PERIODS, objectives=['cagr'],
                               method='optuna', n_trials=4, seed=12)
    assert len(result['trials']) == 4
    assert result['selected'] is not None


def test_constraints_and_failures_are_preserved(setup_prices):
    result = search_strategies(BASE, SPACE, PERIODS, objectives=['cagr'],
                               constraints=[{'metric': 'cagr', 'op': '>=', 'value': 1000}])
    assert result['selected'] is None
    assert result['final_test'] is None
    assert any(x['status'] == 'rejected' and x['error'] for x in result['trials'])
    assert any(x['status'] == 'failed' and x['error'] for x in result['trials'])


def test_periods_and_parameter_paths_are_strict(setup_prices):
    bad = deepcopy(PERIODS)
    bad['test'] = ['2020-04-30', '2020-06-30']
    with pytest.raises(ValueError, match='chronological'):
        search_strategies(BASE, SPACE, bad)
    with pytest.raises(ValueError, match='Unsupported'):
        search_strategies(BASE, {'start': ['2020-01-01']}, PERIODS)
    with pytest.raises(ValueError, match='universe'):
        search_strategies(BASE, {'initial_weights.C': [1]}, PERIODS)


def test_revision_during_search_is_not_silently_compared(setup_prices, monkeypatch):
    from portfolio_engine.strategy_lab import strategy_optimization as module
    original = module.run_backtest
    count = 0
    def revised(*args, **kwargs):
        nonlocal count
        count += 1
        result = original(*args, **kwargs)
        result.metadata['input_hash_sha256'] += str(count)
        return result
    monkeypatch.setattr(module, 'run_backtest', revised)
    with pytest.raises(RuntimeError, match='Data changed'):
        search_strategies(BASE, SPACE, PERIODS, objectives=['cagr'])


def test_pareto_respects_min_and_max_directions():
    a = {'validation': {'cagr': .1, 'turnover': .3}}
    b = {'validation': {'cagr': .2, 'turnover': .2}}
    c = {'validation': {'cagr': .3, 'turnover': .4}}
    assert _dominates(b, a, ['cagr', 'turnover'])
    assert not _dominates(b, c, ['cagr', 'turnover'])
    assert not _dominates(c, b, ['cagr', 'turnover'])


def test_cli_reports_rejected_trials(setup_prices, monkeypatch, tmp_path, capsys):
    from portfolio_engine import cli
    config = tmp_path / 'search.json'
    config.write_text(json.dumps({'base_config': BASE, 'space': SPACE,
                                  'periods': PERIODS, 'objectives': ['cagr']}))
    monkeypatch.setattr(sys, 'argv', ['pe', 'strategy-search', str(config)])
    cli.main()
    result = json.loads(capsys.readouterr().out)
    assert len(result['trials']) == 4
    assert any(t['status'] == 'failed' for t in result['trials'])
