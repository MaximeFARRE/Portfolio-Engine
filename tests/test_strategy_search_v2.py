"""Chronological strategy search references with deterministic synthetic prices."""
from copy import deepcopy
import json
import sys

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.strategy_lab.strategy_optimization import _dominates, search_strategies


PERIODS = {'research': ['2020-01-01', '2020-02-28'],
           'validation': ['2020-03-02', '2020-04-30'],
           'test': ['2020-05-01', '2020-06-30']}
BASE = {'initial_weights': {'A': .5, 'B': .5}, 'currency': 'USD'}
SPACE = {'initial_weights.A': [0.0, 1.0], 'initial_weights.B': [0.0, 1.0]}


@pytest.fixture
def setup_prices(market_prices, research_db):
    dates = pd.bdate_range('2020-01-01', '2020-06-30')
    prices = pd.DataFrame({'A': 100 * (1.002 ** np.arange(len(dates))),
                           'B': 100 * (1.001 ** np.arange(len(dates)))}, index=dates)
    calls = market_prices(prices)
    return prices, calls


def test_grid_is_complete_and_test_only_selected_once(setup_prices):
    _, calls = setup_prices
    result = search_strategies(BASE, SPACE, PERIODS, objectives=['cagr', 'max_drawdown'])
    assert len(result['trials']) == 4
    assert [x['status'] for x in result['trials']].count('failed') == 1
    assert len(result['heatmap_cells']) == 3
    assert len(result['sensitivity']) == 4
    assert result['selected'] in result['pareto']
    assert result['final_test'] is None
    assert [args[1:] for args in calls] == [("2020-01-01", "2020-04-30")] * 2


def test_backtested_return_volatility_frontier(setup_prices):
    result = search_strategies(BASE, SPACE, PERIODS, objectives=['cagr', 'volatility'])
    eligible = [trial for trial in result['trials'] if trial['status'] == 'complete']
    expected = [trial['id'] for trial in eligible if not any(
        other['validation']['cagr'] >= trial['validation']['cagr']
        and other['validation']['volatility'] <= trial['validation']['volatility']
        and (other['validation']['cagr'] > trial['validation']['cagr']
             or other['validation']['volatility'] < trial['validation']['volatility'])
        for other in eligible)]
    assert result['pareto'] == expected
    assert result['objectives']['volatility'] == 'minimize'


def test_final_period_cannot_change_selection(setup_prices, tmp_path):
    from portfolio_engine.strategy_lab.runs import ExperimentStore
    prices, _ = setup_prices
    before = search_strategies(BASE, SPACE, PERIODS, objectives=['cagr'], protocol='before')
    mask = prices.index >= '2020-05-01'
    prices.loc[mask, 'A'] *= np.linspace(1, .2, mask.sum())
    after = search_strategies(BASE, SPACE, PERIODS, objectives=['cagr'], protocol='after',
                              _store=ExperimentStore(tmp_path / 'independent.db'))
    assert before['selected'] == after['selected']
    assert before['ranking'] == after['ranking']
    assert before['trials'] == after['trials']
    assert before['final_test'] is None and after['final_test'] is None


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


def test_effective_candidate_reproduces_validation_with_warmup(setup_prices):
    from portfolio_engine.strategy_lab.backtest import run_backtest
    from portfolio_engine.strategy_lab.analytics import analyze

    base = {**BASE, 'strategy': {'name': 'sma', 'frequency': 'monthly'},
            'availability': 'assumed_next_session'}
    result = search_strategies(base, {'strategy.params.window': [10]}, PERIODS,
                               objectives=['cagr'])
    trial = result['trials'][0]
    assert trial['effective_config']['warmup_start'] == PERIODS['research'][0]
    backtest = run_backtest(**trial['effective_config'], start=PERIODS['validation'][0],
                            end=PERIODS['validation'][1])
    assert analyze(backtest).metrics['cagr'] == pytest.approx(trial['validation']['cagr'])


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


def test_study_uses_one_snapshot_and_rejects_uninitialized_candidates(setup_prices, monkeypatch):
    from portfolio_engine.strategy_lab import strategy_optimization as module
    prices, reads = setup_prices
    original = module._run_candidate
    base = {**BASE, "availability": "assumed_next_session",
            "strategy": {"name": "sma", "frequency": "daily"}}
    space = {"strategy.params.window": [5, 10000]}
    baseline = search_strategies(base, space, PERIODS, objectives=["cagr"])
    reads.clear()

    def revise_source_after_snapshot(*args):
        result = original(*args)
        prices.loc['2020-03-10':, "A"] *= .5
        return result

    monkeypatch.setattr(module, "_run_candidate", revise_source_after_snapshot)
    result = search_strategies(base, space, PERIODS, objectives=["cagr"])
    assert len(reads) == 2  # one read per field for all trials and development phases
    assert result["trials"] == baseline["trials"]
    assert result["provenance"] == baseline["provenance"]
    assert result["selected"] == 0
    assert result["trials"][1]["status"] == "failed"
    assert "Insufficient warmup" in result["trials"][1]["error"]
    assert result["final_test"] is None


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
    assert 'trials' not in result
    assert result['trial_count'] == 4
    assert result['trial_statuses']['failed'] == 1
    monkeypatch.setattr(sys, 'argv', ['pe', 'strategy-search', str(config), '--details'])
    cli.main()
    details = json.loads(capsys.readouterr().out)
    assert any(t['status'] == 'failed' for t in details['trials'])


def test_development_charts_are_recorded_without_reading_final_period(setup_prices):
    prices, reads = setup_prices
    result = search_strategies(BASE, SPACE, PERIODS, objectives=['cagr'], protocol='charts')
    completed = next(t for t in result['trials'] if t['status'] == 'complete')
    assert set(completed['charts']) == {'research', 'validation'}
    for phase in ('research', 'validation'):
        history = completed['charts'][phase]
        assert history['base_100']
        assert history['allocations']
        assert list(history['base_100']) == list(history['allocations'])
        assert max(history['base_100'])[:10] <= PERIODS[phase][1]
    invested = next(t for t in result['trials'] if t['parameters'] == {
        'initial_weights.A': 1.0, 'initial_weights.B': 0.0})
    history = invested['charts']['research']['base_100']
    first, last = list(history)[0][:10], list(history)[-1][:10]
    assert history[list(history)[-1]] == pytest.approx(
        100 * prices.loc[last, 'A'] / prices.loc[first, 'A'])
    assert result['final_test'] is None
    assert all(end <= PERIODS['validation'][1] for _, _, end in reads)


def test_range_specs_and_optuna_constraints_func(setup_prices):
    base = {
        **BASE,
        'initial_weights': {'A': 0.6, 'B': 0.4},
        'availability': 'assumed_next_session',
        'strategy': {'name': 'portfolio_volatility_targeting', 'frequency': 'monthly', 'params': {'window': 10, 'target_volatility': 0.1}},
    }
    grid = search_strategies(
        base,
        {'strategy.params.window': {'min': 5, 'max': 15, 'step': 5}},
        PERIODS,
        objectives=['cagr'],
        protocol='range-grid',
    )
    assert [t['parameters']['strategy.params.window'] for t in grid['trials']] == [5, 10, 15]

    opt = search_strategies(
        base,
        {
            'strategy.params.window': {'min': 5, 'max': 20, 'step': 5},
            'strategy.params.target_volatility': {'min': 0.05, 'max': 0.30, 'step': 0.05},
        },
        PERIODS,
        method='optuna',
        n_trials=8,
        seed=42,
        objectives=['cagr'],
        constraints=[{'metric': 'volatility', 'op': '<=', 'value': 0.15}],
        protocol='optuna-constrained',
    )
    assert len(opt['trials']) == 8
    assert all(t['status'] in {'complete', 'rejected'} for t in opt['trials'])
    assert opt['selected'] is not None
    winner = opt['trials'][opt['selected']]
    assert winner['research']['volatility'] <= 0.15
    assert winner['validation']['volatility'] <= 0.15
