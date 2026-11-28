"""Bounded, chronological strategy parameter search using the existing engine."""

from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR
from itertools import product
import math
from time import perf_counter

import optuna
import pandas as pd

from portfolio_engine import data
from portfolio_engine.strategy_lab.analytics import analyze
from portfolio_engine.strategy_lab.backtest import run_backtest


DIRECTIONS = {
    'cagr': 'maximize', 'sharpe': 'maximize', 'sortino': 'maximize',
    'calmar': 'maximize', 'max_drawdown': 'maximize', 'volatility': 'minimize',
    'turnover': 'minimize', 'turnover_annualized': 'minimize',
    'rebalance_dates': 'minimize', 'rebalance_dates_annualized': 'minimize',
}
CONSTRAINT_METRICS = set(DIRECTIONS) | {'total_return', 'volatility', 'fees', 'max_exposure', 'min_exposure'}


def allocation_grid(assets, spec, *, limit=10000):
    """Enumerate bounded integer compositions, pruning infeasible partial allocations."""
    try:
        step = Decimal(str(spec['step']))
        if not step.is_finite() or step <= 0 or step > 1 or Decimal(1) % step:
            raise ValueError('Step must divide one exactly')
        units = int(1 / step)
        if units > 10000:
            raise ValueError('Step is too small')
        bounds = spec.get('assets') or {}
        groups = spec.get('classes') or {}
        if set(bounds) - set(assets):
            raise ValueError('Unknown asset in bounds')
        def interval(rule):
            low, high = Decimal(str(rule.get('min', 0))), Decimal(str(rule.get('max', 1)))
            if not low.is_finite() or not high.is_finite() or not 0 <= low <= high <= 1:
                raise ValueError('Invalid allocation bounds')
            return (int((low / step).to_integral_value(rounding=ROUND_CEILING)),
                    int((high / step).to_integral_value(rounding=ROUND_FLOOR)))
        asset_bounds = [interval(bounds.get(a, {})) for a in assets]
        class_rules = []
        for name, rule in groups.items():
            members = rule.get('assets', [])
            if not members or len(set(members)) != len(members) or set(members) - set(assets):
                raise ValueError(f'Invalid assets in class {name}')
            lo, hi = interval(rule)
            class_rules.append((set(members), lo, hi))
    except (KeyError, TypeError, InvalidOperation, ArithmeticError) as exc:
        raise ValueError('Invalid allocation grid') from exc
    output = []
    def visit(index, remaining, chosen):
        if index == len(assets):
            if remaining == 0:
                output.append({a: float(step * n) for a, n in zip(assets, chosen)})
                if len(output) > limit:
                    raise ValueError(f'Allocation grid exceeds {limit} candidates')
            return
        low, high = asset_bounds[index]
        rest = asset_bounds[index + 1:]
        low = max(low, remaining - sum(hi for _, hi in rest))
        high = min(high, remaining - sum(lo for lo, _ in rest))
        for value in range(low, high + 1):
            partial = chosen + [value]
            valid = True
            for members, lo, hi in class_rules:
                current = sum(n for a, n in zip(assets, partial) if a in members)
                possible = [asset_bounds[j] for j in range(index + 1, len(assets)) if assets[j] in members]
                if current + sum(x[0] for x in possible) > hi or current + sum(x[1] for x in possible) < lo:
                    valid = False
                    break
            if valid:
                visit(index + 1, remaining - value, partial)
    visit(0, units, [])
    if not output:
        raise ValueError('No admissible allocations')
    return output


def _periods(periods):
    if set(periods) != {'research', 'validation', 'test'}:
        raise ValueError('Provide research, validation and test periods')
    parsed = {}
    for name in ('research', 'validation', 'test'):
        bounds = periods[name]
        if not isinstance(bounds, (list, tuple)) or len(bounds) != 2:
            raise ValueError('Each period needs start and end dates')
        start, end = (date.fromisoformat(x) for x in bounds)
        if start >= end:
            raise ValueError('Each period must cover at least two calendar dates')
        parsed[name] = (start, end)
    if parsed['research'][1] >= parsed['validation'][0] or parsed['validation'][1] >= parsed['test'][0]:
        raise ValueError('Research, validation and test must be strictly chronological and disjoint')
    return parsed


def _parameters(base, space):
    if not space:
        raise ValueError('Search space must not be empty')
    for path, choices in space.items():
        allowed = (path in {'strategy.name', 'strategy.frequency', 'rebalance',
                            'allocation_optimizer.method', 'allocation_optimizer.lookback',
                            'allocation_optimizer.frequency'}
                   or path.startswith('strategy.params.') or path.startswith('initial_weights.'))
        if not allowed or path.count('.') > 2:
            raise ValueError(f'Unsupported parameter path: {path}')
        if base.get('allocation_optimizer') is not None and not path.startswith('allocation_optimizer.'):
            raise ValueError('Search rolling allocations through allocation_optimizer parameters')
        if path.startswith('allocation_optimizer.') and base.get('allocation_optimizer') is None:
            raise ValueError('Rolling allocation search requires allocation_optimizer in base_config')
        if path.startswith('initial_weights.') and path.split('.')[1] not in base.get('initial_weights', {}):
            raise ValueError('Search cannot change the asset universe')
        if not isinstance(choices, list) or not choices:
            raise ValueError(f'Parameter {path} needs a nonempty list of choices')
        if any(not isinstance(v, (str, int, float, bool, type(None))) or isinstance(v, float) and not math.isfinite(v) for v in choices):
            raise ValueError('Choices must be finite JSON scalars')
        if len(set(choices)) != len(choices):
            raise ValueError(f'Duplicate choices for {path}')


def _candidate(base, values):
    config = deepcopy(base)
    for path, value in values.items():
        parts = path.split('.')
        node = config
        for part in parts[:-1]:
            node = node.setdefault(part, {})
            if not isinstance(node, dict):
                raise ValueError(f'Cannot assign parameter {path}')
        node[parts[-1]] = value
    return config


def _dominates(a, b, objectives):
    better_or_equal, strictly_better = True, False
    for name in objectives:
        x, y = a['validation'][name], b['validation'][name]
        if DIRECTIONS[name] == 'minimize':
            x, y = -x, -y
        better_or_equal &= x >= y
        strictly_better |= x > y
    return better_or_equal and strictly_better


def _satisfies(metrics, rule):
    value = metrics.get(rule['metric'])
    return (value is not None and math.isfinite(value)
            and (value <= rule['value'] if rule['op'] == '<=' else value >= rule['value']))


def _run_candidate(config, start, end, inputs):
    settings = dict(config)
    optimizer = settings.pop("allocation_optimizer", None)
    if (optimizer is not None or settings.get("strategy")) and settings.get("warmup_start") is None:
        settings["warmup_start"] = inputs.levels.index[0].date().isoformat()
    if optimizer is None:
        return run_backtest(**settings, start=start, end=end, _inputs=inputs)
    from portfolio_engine.strategy_lab.optimization import historical_backtest

    settings["assets"] = list(settings.pop("initial_weights"))
    return historical_backtest(**settings, **optimizer, start=start, end=end, _inputs=inputs)


def _development_inputs(config, ranges):
    start = config.get("warmup_start") or ranges["research"][0].isoformat()
    if date.fromisoformat(start) > ranges["research"][0]:
        raise ValueError("Warmup must start on or before research")
    return data.load_market_inputs(config["initial_weights"], start, ranges["validation"][1].isoformat(),
                                   config["currency"], config.get("benchmark"),
                                   config.get("allow_index_proxy", False), config.get("expected_sessions"))


def _research_protocol(store, name, bounds, *, opening, development=None):
    from portfolio_engine.strategy_lab.runs import ExperimentStore, ProtocolConflict

    store = ExperimentStore() if store is None else store
    dates = [bound.isoformat() for bound in bounds]
    protocol = store.register_protocol(name, dates, development=development)
    if opening and protocol["consumed_at"] is not None:
        raise ProtocolConflict(f"Final test already consumed for research protocol {name!r}")
    return store, protocol


def _final_inputs(config, development, store, protocol, ranges, candidate):
    start, end = (bound.isoformat() for bound in ranges["test"])
    next_day_date = ranges["validation"][1] + timedelta(days=1)
    if next_day_date < ranges["test"][0]:
        gap_end = ranges["test"][0] - timedelta(days=1)
        store.register_protocol(protocol["name"], [start, end],
                                development=[next_day_date.isoformat(), gap_end.isoformat()])
    protocol.update(store.register_protocol(protocol["name"], [start, end], candidate=candidate))
    # Read only after consumption. Include any intervening sessions for causal warmup.
    next_day = next_day_date.isoformat()
    final = development.read(next_day, end, config.get("expected_sessions"))
    return data.MarketInputs(pd.concat([development.levels, final.levels]), development.series,
                             development.fields, development.calendar_verified)


def _study_metrics(result, *, risk_free, annualization):
    analysis = analyze(result, risk_free=risk_free, annualization=annualization)
    metrics = analysis.metrics
    for key, reduction in (("max_exposure", "max"), ("min_exposure", "min")):
        metrics[key] = None if result.exposure is None else float(getattr(result.exposure, reduction)())
    return metrics, analysis


def search_strategies(base_config: dict, space: dict, periods: dict, *, objectives=None,
                      constraints=None, method: str = 'grid', n_trials: int | None = None,
                      seed: int = 0, risk_free: float = 0.0, annualization: int = 252,
                      evaluate_test: bool = False, protocol: str = 'default',
                      allocation=None, profiles=None,
                      _store=None, _inputs=None, _research_returns=None) -> dict:
    """Search research and validation without reading the final test.

    Splits start in cash with earlier frozen observations available for warmup.
    The final period is sealed in the experiment registry before loading data.
    """
    started = perf_counter()
    ranges = _periods(periods)
    if allocation is None:
        _parameters(base_config, space)
        allocations = None
    else:
        if space or base_config.get('strategy') or base_config.get('allocation_optimizer') or base_config.get('rebalance') != 'quarterly':
            raise ValueError('Allocation search requires fixed weights, quarterly rebalancing and an empty space')
        allocations = allocation_grid(list(base_config['initial_weights']), allocation)
    if {'start', 'end', '_inputs', 'decisions'} & base_config.keys():
        raise ValueError('Use study periods and a reproducible strategy rule')
    if type(evaluate_test) is not bool:
        raise ValueError('evaluate_test must be a boolean')
    if evaluate_test:
        raise ValueError('Open the final test from a saved validation')
    if method not in {'grid', 'optuna'}:
        raise ValueError('method must be grid or optuna')
    objectives = list(objectives or ['sharpe'])
    if not objectives or len(set(objectives)) != len(objectives) or set(objectives) - set(DIRECTIONS):
        raise ValueError('Unknown or duplicate objective')
    constraints = list(constraints or [])
    profiles = dict(profiles or {})
    if profiles and allocations is None:
        raise ValueError('Profiles require an allocation search')
    for profile in profiles.values():
        if set(profile) - {'objective', 'constraints'} or profile.get('objective') not in DIRECTIONS:
            raise ValueError('Invalid profile objective')
    for rule in constraints + [r for p in profiles.values() for r in p.get('constraints', [])]:
        if set(rule) != {'metric', 'op', 'value'} or rule['metric'] not in CONSTRAINT_METRICS or rule['op'] not in {'<=', '>='} or not isinstance(rule['value'], (int, float)) or not math.isfinite(rule['value']):
            raise ValueError('Invalid financial constraint')
    if method == 'optuna' and (isinstance(n_trials, bool) or not isinstance(n_trials, int) or n_trials < 1):
        raise ValueError('Optuna needs a positive n_trials')
    if method == 'grid' and n_trials is not None:
        raise ValueError('Grid evaluates the complete space; omit n_trials')
    protocol_info = None
    capture_charts = _inputs is None and allocations is None
    if _inputs is None:
        development = [base_config.get('warmup_start') or ranges['research'][0].isoformat(),
                       ranges['validation'][1].isoformat()]
        _store, protocol_info = _research_protocol(_store, protocol, ranges['test'], opening=False,
                                                   development=development)
        _inputs = _development_inputs(base_config, ranges)
    records, provenance, cached, proposals = [], {}, {}, []
    keys = list(space)

    def evaluate(values):
        cache_key = tuple(values.items())
        if allocations is not None and cache_key in cached:
            return cached[cache_key]
        entry = {'id': len(records), 'parameters': dict(values), 'status': 'complete',
                 'research': None, 'validation': None, 'warnings': [], 'error': None}
        records.append(entry)
        if allocations is not None:
            cached[cache_key] = entry
        try:
            candidate = _candidate(base_config, values)
            if (candidate.get('strategy') or candidate.get('allocation_optimizer')) and not candidate.get('warmup_start'):
                candidate['warmup_start'] = _inputs.levels.index[0].date().isoformat()
            entry['effective_config'] = candidate
            for phase in ('research', 'validation'):
                start, end = ranges[phase]
                result = _run_candidate(candidate, start.isoformat(), end.isoformat(), _inputs)
                info = result.metadata
                provenance.setdefault(phase, {key: info.get(key) for key in (
                    'series', 'start', 'end', 'currency', 'benchmark', 'index_proxy',
                    'price_fields', 'coverage', 'input_hash_sha256', 'warning', 'availability')})
                if info.get('warning') and info['warning'] not in entry['warnings']:
                    entry['warnings'].append(info['warning'])
                metrics, analysis = _study_metrics(result, risk_free=risk_free, annualization=annualization)
                if capture_charts:
                    from portfolio_engine.strategy_lab.runs import json_ready

                    entry.setdefault("charts", {})[phase] = json_ready({
                        "base_100": analysis.base_100, "allocations": analysis.allocations,
                    })
                if phase == 'research' and _research_returns is not None:
                    _research_returns[str(entry['id'])] = analysis.returns.iloc[1:]
                retained = set(metrics) if allocations is not None else set(objectives) | {rule['metric'] for rule in constraints} | {
                    'cagr', 'sharpe', 'max_drawdown', 'turnover_annualized', 'rebalance_dates_annualized'}
                entry[phase] = {key: metrics.get(key) for key in sorted(retained)}
                for rule in constraints:
                    if not _satisfies(metrics, rule):
                        entry['status'] = 'rejected'
                        entry['error'] = f"{phase}: constraint {rule['metric']} {rule['op']} {rule['value']} not satisfied"
                        return entry
                if any(metrics.get(key) is None or not math.isfinite(metrics[key]) for key in objectives):
                    entry['status'] = 'rejected'
                    entry['error'] = f'{phase}: objective undefined'
                    return entry
        except (ValueError, TypeError, KeyError, RuntimeError, ArithmeticError) as exc:
            entry['status'] = 'failed'
            entry['error'] = f'{type(exc).__name__}: {exc}'
        return entry

    if method == 'grid':
        if allocations is not None:
            for weights in allocations:
                evaluate({f'initial_weights.{name}': value for name, value in weights.items()})
        else:
            for combo in product(*(space[key] for key in keys)):
                evaluate(dict(zip(keys, combo)))
    else:
        sampler = optuna.samplers.TPESampler(seed=seed)
        study = optuna.create_study(directions=[DIRECTIONS[x] for x in objectives], sampler=sampler)
        def objective(trial):
            if allocations is not None:
                weights = allocations[trial.suggest_int('allocation', 0, len(allocations) - 1)]
                values = {f'initial_weights.{name}': value for name, value in weights.items()}
            else:
                values = {key: trial.suggest_categorical(key, space[key]) for key in keys}
            entry = evaluate(values)
            proposals.append({'number': trial.number, 'candidate_id': entry['id'], 'status': entry['status']})
            if entry['status'] != 'complete':
                raise optuna.TrialPruned(entry['error'])
            return tuple(entry['validation'][key] for key in objectives)
        study.optimize(objective, n_trials=n_trials, n_jobs=1, show_progress_bar=False)

    eligible = [x for x in records if x['status'] == 'complete']
    if len(objectives) == 1 and eligible:
        metric = objectives[0]
        best = (max if DIRECTIONS[metric] == 'maximize' else min)(x['validation'][metric] for x in eligible)
        frontier = [x for x in eligible if x['validation'][metric] == best]
    elif len(objectives) == 2:
        def point(trial):
            return tuple(trial['validation'][m] * (1 if DIRECTIONS[m] == 'maximize' else -1)
                         for m in objectives)
        ordered = sorted(eligible, key=point, reverse=True)
        frontier, best_y, best_point = [], -math.inf, None
        for trial in ordered:
            x, y = point(trial)
            if y > best_y or (x, y) == best_point:
                frontier.append(trial)
            if y > best_y:
                best_y, best_point = y, (x, y)
    else:
        frontier = [x for x in eligible if not any(_dominates(y, x, objectives) for y in eligible if y is not x)]
    frontier.sort(key=lambda trial: trial['id'])
    # Prefer candidates with no weak objective in either research or validation.
    for phase in ('research', 'validation'):
        for metric in objectives:
            series = pd.Series({x['id']: x[phase][metric] for x in eligible}, dtype=float)
            ranks = series.rank(ascending=DIRECTIONS[metric] == 'minimize', method='min')
            for x in eligible:
                x.setdefault('ranks', []).append(float(ranks[x['id']]))
    for x in eligible:
        x['worst_rank'] = max(x.pop('ranks'))
    ranking = sorted(eligible, key=lambda x: (x['worst_rank'], x['id']))
    frontier_ids = {x['id'] for x in frontier}
    selection = next((x for x in ranking if x['id'] in frontier_ids), None)
    selected_profiles = {}
    for name, profile in profiles.items():
        metric = profile['objective']
        eligible_profile = [trial for trial in eligible if all(
            _satisfies(trial[phase], rule) for phase in ('research', 'validation')
            for rule in profile.get('constraints', []))
            and all(trial[phase].get(metric) is not None and math.isfinite(trial[phase][metric])
                    for phase in ('research', 'validation'))]
        eligible_profile.sort(key=lambda trial: (
            -trial['validation'][metric] if DIRECTIONS[metric] == 'maximize' else trial['validation'][metric],
            trial['id']))
        selected_profiles[name] = eligible_profile[0]['id'] if eligible_profile else None
    sensitivity = []
    for key in keys:
        for choice in space[key]:
            matching = [trial for trial in eligible if trial['parameters'][key] == choice]
            sensitivity.append({'parameter': key, 'value': choice, 'count': len(matching),
                                'validation_median': {metric: float(pd.Series([trial['validation'][metric] for trial in matching], dtype=float).median())
                                                      if matching else None for metric in objectives}})
    cells = [{'id': x['id'], 'parameters': x['parameters'],
              'validation': {metric: x['validation'][metric] for metric in objectives}} for x in eligible]
    return {'method': method, 'seed': seed, 'n_trials': n_trials, 'risk_free': risk_free,
            'annualization': annualization, 'optuna_version': optuna.__version__ if method == 'optuna' else None,
            'base_config': base_config, 'space': space,
            'allocation': allocation, 'profiles': profiles, 'selected_profiles': selected_profiles,
            'periods': {key: [v.isoformat() for v in value] for key, value in ranges.items()},
            'objectives': {x: DIRECTIONS[x] for x in objectives}, 'constraints': constraints,
            'trials': records, 'ranking': [x['id'] for x in ranking],
            'proposals': proposals,
            'pareto': [x['id'] for x in frontier], 'selected': None if selection is None else selection['id'],
            'final_test': None, 'evaluate_test': evaluate_test, 'provenance': provenance, 'protocol': protocol_info,
            'heatmap_cells': cells, 'sensitivity': sensitivity,
            'duration_seconds': perf_counter() - started,
            'limitations': ['Fresh-cash splits; warmup uses earlier frozen observations.',
                            'Current data revisions and publication timing are not verified point-in-time.']}
