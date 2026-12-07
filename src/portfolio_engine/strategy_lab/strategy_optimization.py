"""Bounded, chronological strategy parameter search using the existing engine."""

from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR
from itertools import product
import math
from time import perf_counter
import warnings

import optuna
import ffn
import numpy as np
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


def _allocation_nav(prices, weights, *, frequency, fee_rate, _values=None, _periods=None):
    """Candidate NAV paths; BT remains the execution reference.

    Call with bounded batches: memory scales with sessions times batch size,
    plus batch size times assets, never sessions times candidates times assets.
    """
    values = prices.to_numpy(dtype=float) if _values is None else _values
    weights = np.asarray(weights, dtype=float)
    if (weights.ndim != 2 or weights.shape[1] != values.shape[1]
            or not np.isfinite(weights).all() or (weights < 0).any()
            or not np.allclose(weights.sum(axis=1), 1, atol=1e-10, rtol=0)):
        raise ValueError('Expected fully invested nonnegative weights')
    if frequency not in {'monthly', 'quarterly', 'yearly'} or not 0 <= fee_rate < 1:
        raise ValueError('Invalid frequency or fee rate')
    if _values is None:
        data.validate_levels(prices)
    nav = np.empty((len(values), len(weights)))
    holdings = weights / (1 + fee_rate)
    nav[0] = holdings.sum(axis=1)
    fees = 1 - nav[0]
    periods = (prices.index.to_period({'monthly': 'M', 'quarterly': 'Q', 'yearly': 'Y'}[frequency])
               if _periods is None else _periods)
    for i in range(1, len(values)):
        holdings *= values[i] / values[i - 1]
        before = holdings.sum(axis=1)
        if periods[i] != periods[i - 1]:
            if fee_rate:
                low, high = np.zeros(len(weights)), before.copy()
                for _ in range(46):
                    middle = (low + high) / 2
                    excess = middle + fee_rate * np.abs(weights * middle[:, None] - holdings).sum(axis=1) - before
                    high = np.where(excess > 0, middle, high)
                    low = np.where(excess > 0, low, middle)
                after = (low + high) / 2
                fees += before - after
            else:
                after = before
            holdings = weights * after[:, None]
        nav[i] = holdings.sum(axis=1)
    return nav, fees


class _GridBudgetExceeded(ValueError):
    """Exact allocation grid enumeration exceeded its candidate or node budget."""


def _parse_allocation_spec(assets, spec):
    """Parse and validate allocation grid step, asset bounds and class bounds once."""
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
        max_assets = spec.get('max_assets')
        if max_assets is None:
            max_assets = len(assets)
        if type(max_assets) is not int or not 1 <= max_assets <= len(assets):
            raise ValueError('max_assets must be between one and the universe size')
        class_rules = []
        for name, rule in groups.items():
            members = rule.get('assets', [])
            if not members or len(set(members)) != len(members) or set(members) - set(assets):
                raise ValueError(f'Invalid assets in class {name}')
            lo, hi = interval(rule)
            class_rules.append(([assets.index(a) for a in members], lo, hi))
    except (KeyError, TypeError, InvalidOperation, ArithmeticError) as exc:
        raise ValueError('Invalid allocation grid') from exc
    return step, units, asset_bounds, max_assets, class_rules


def allocation_grid(assets, spec, *, limit=10000, node_limit=None):
    """Enumerate bounded integer compositions, pruning infeasible partial allocations."""
    step, units, asset_bounds, max_assets, class_rules = _parse_allocation_spec(assets, spec)
    class_sets = [(set(indices), lo, hi) for indices, lo, hi in class_rules]
    output = []
    visits = 0
    def visit(index, remaining, chosen):
        nonlocal visits
        visits += 1
        if node_limit is not None and visits > node_limit:
            raise _GridBudgetExceeded('Allocation grid exceeds enumeration budget')
        if index == len(assets):
            if remaining == 0:
                output.append({a: float(step * n) for a, n in zip(assets, chosen)})
                if len(output) > limit:
                    raise _GridBudgetExceeded(f'Allocation grid exceeds {limit} candidates')
            return
        low, high = asset_bounds[index]
        rest = asset_bounds[index + 1:]
        low = max(low, remaining - sum(hi for _, hi in rest))
        high = min(high, remaining - sum(lo for lo, _ in rest))
        for value in range(low, high + 1):
            partial = chosen + [value]
            if sum(n > 0 for n in partial) + sum(lo > 0 for lo, _ in rest) > max_assets:
                continue
            valid = True
            for members, lo, hi in class_sets:
                current = sum(n for idx, n in enumerate(partial) if idx in members)
                possible = [asset_bounds[j] for j in range(index + 1, len(assets)) if j in members]
                if current + sum(x[0] for x in possible) > hi or current + sum(x[1] for x in possible) < lo:
                    valid = False
                    break
            if valid:
                visit(index + 1, remaining - value, partial)
    visit(0, units, [])
    if not output:
        raise ValueError('No admissible allocations')
    return output


def _sample_allocations(assets, spec, seed, count=3000):
    """Bounded random compositions; every returned weight is feasible."""
    rng = np.random.default_rng(seed)
    _, units, intervals, max_assets, classes = _parse_allocation_spec(assets, spec)
    lower = np.array([x[0] for x in intervals]); upper = np.array([x[1] for x in intervals])
    def feasible(v):
        return (v.sum() == units and np.all(v >= lower) and np.all(v <= upper)
                and np.count_nonzero(v) <= max_assets
                and all(lo <= v[idx].sum() <= hi for idx, lo, hi in classes))
    rows = set()
    mandatory = np.flatnonzero(lower > 0)
    optional = np.flatnonzero(lower == 0)
    if len(mandatory) > max_assets or lower.sum() > units or upper.sum() < units:
        raise ValueError('Infeasible allocation bounds')
    for _ in range(count * 30):
        if len(rows) >= count:
            break
        k = int(rng.integers(max(1, len(mandatory)), max_assets + 1))
        selected = np.concatenate([mandatory, rng.choice(optional, k - len(mandatory), replace=False)])
        if upper[selected].sum() < units:
            continue
        rng.shuffle(selected)
        v = lower.copy()
        remaining = units - int(v.sum())
        for j, asset in enumerate(selected):
            capacity = int(upper[asset] - lower[asset])
            rest = selected[j + 1:]
            minimum = max(0, remaining - int((upper[rest] - lower[rest]).sum()))
            maximum = min(capacity, remaining)
            value = int(rng.integers(minimum, maximum + 1))
            v[asset] += value
            remaining -= value
        if feasible(v): rows.add(tuple(v))
    if not rows:
        raise ValueError('No admissible allocation found within the sampling budget')
    return rows, feasible, units


def _screen_allocations(inputs, ranges, assets, weights, base, risk_free, annualization):
    """Batched exploratory metrics. Final candidates are always re-run by BT."""
    frequency = base['rebalance']
    fee_rate = base.get('fee_rate', 0)
    initial_cash = base.get('initial_cash', 1_000_000)
    period_code = {'monthly': 'M', 'quarterly': 'Q', 'yearly': 'Y'}[frequency]
    prepared = []
    for phase in ('research', 'validation'):
        start, end = ranges[phase]
        prices = inputs.window(start.isoformat(), end.isoformat()).loc[:, assets]
        if len(prices) < 2:
            raise ValueError('At least two sessions are required for allocation screening')
        data.validate_levels(prices)
        values = prices.to_numpy(dtype=float)
        periods = prices.index.to_period(period_code)
        years = (prices.index[-1] - prices.index[0]).total_seconds() / (365.25 * 86400)
        prepared.append((prices, values, periods, years))
    output = []
    for offset in range(0, len(weights), 512):
        chunk = weights[offset:offset + 512]
        phases = []
        for prices, values, periods, years in prepared:
            nav, fees = _allocation_nav(prices, chunk, frequency=frequency, fee_rate=fee_rate,
                                        _values=values, _periods=periods)
            returns = pd.DataFrame(nav[1:] / nav[:-1] - 1)
            cagr = nav[-1] ** (1 / years) - 1
            vol = returns.std(ddof=1).to_numpy() * np.sqrt(annualization)
            sharpe = np.asarray(ffn.calc_sharpe(returns, rf=float(risk_free), nperiods=annualization))
            sortino = np.asarray(ffn.calc_sortino_ratio(returns, rf=float(risk_free), nperiods=annualization))
            peak = np.maximum.accumulate(np.vstack([np.ones((1, len(chunk))), nav]), axis=0)[1:]
            drawdown = (nav / peak - 1).min(axis=0)
            phases.append([{'cagr': cagr[i], 'volatility': vol[i], 'sharpe': sharpe[i],
                            'sortino': sortino[i], 'max_drawdown': drawdown[i],
                            'calmar': cagr[i] / abs(drawdown[i]) if drawdown[i] < 0 else None,
                            'total_return': nav[-1, i] - 1,
                            'fees': fees[i] * initial_cash} for i in range(len(chunk))])
        output.extend(zip(*phases))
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


_CATEGORICAL_PATHS = {
    'strategy.name', 'strategy.frequency', 'rebalance',
    'allocation_optimizer.method', 'allocation_optimizer.frequency',
}


def _is_range(spec) -> bool:
    return isinstance(spec, dict)


def _expand_range(spec: dict, *, limit: int | None = None) -> list:
    if 'step' not in spec or spec['step'] is None:
        raise ValueError('Grid search requires a step for range parameters')
    low, high, step = Decimal(str(spec['min'])), Decimal(str(spec['max'])), Decimal(str(spec['step']))
    is_int = all(type(spec[k]) is int for k in ('min', 'max', 'step'))
    values = []
    current = low
    while current <= high:
        values.append(int(current) if is_int else float(current))
        if limit is not None and len(values) > limit:
            raise ValueError(f'Range exceeds {limit} values')
        current += step
    if not values:
        raise ValueError('Range produces no values')
    return values


def _parameters(base, space):
    if not space:
        raise ValueError('Search space must not be empty')
    for path, choices in space.items():
        allowed = (path in _CATEGORICAL_PATHS or path == 'allocation_optimizer.lookback'
                   or path.startswith('strategy.params.') or path.startswith('initial_weights.'))
        if not allowed or path.count('.') > 2:
            raise ValueError(f'Unsupported parameter path: {path}')
        if base.get('allocation_optimizer') is not None and not path.startswith('allocation_optimizer.'):
            raise ValueError('Search rolling allocations through allocation_optimizer parameters')
        if path.startswith('allocation_optimizer.') and base.get('allocation_optimizer') is None:
            raise ValueError('Rolling allocation search requires allocation_optimizer in base_config')
        if path.startswith('initial_weights.') and path.split('.')[1] not in base.get('initial_weights', {}):
            raise ValueError('Search cannot change the asset universe')
        if _is_range(choices):
            if path in _CATEGORICAL_PATHS:
                raise ValueError(f'Range specification is not supported for categorical parameter {path}')
            if not {'min', 'max'}.issubset(choices) or set(choices) - {'min', 'max', 'step'}:
                raise ValueError(f'Invalid range specification for {path}')
            low, high, step = choices['min'], choices['max'], choices.get('step')
            if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                   for v in (low, high) if True) or low >= high:
                raise ValueError(f'Range for {path} requires finite min < max')
            if step is not None and (isinstance(step, bool) or not isinstance(step, (int, float))
                                     or not math.isfinite(step) or step <= 0 or step > high - low):
                raise ValueError(f'Invalid range step for {path}')
            continue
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


def _constraint_violation(metrics, rule):
    """Signed violation for Optuna constraints_func (<= 0 means feasible)."""
    if not isinstance(metrics, dict):
        return 1e6
    value = metrics.get(rule['metric'])
    if value is None or not math.isfinite(value):
        return 1e6
    return float(value - rule['value'] if rule['op'] == '<=' else rule['value'] - value)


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
                                   config.get("allow_index_proxy", False), config.get("expected_sessions"),
                                   config.get("calendar_policy", "strict"))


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
    gap = ([next_day_date.isoformat(), (ranges["test"][0] - timedelta(days=1)).isoformat()]
           if next_day_date < ranges["test"][0] else None)
    protocol.update(store.register_protocol(protocol["name"], [start, end],
                                            candidate=candidate, development=gap))
    # Read only after consumption. Include any intervening sessions for causal warmup.
    next_day = next_day_date.isoformat()
    final = development.read(next_day, end, config.get("expected_sessions"))
    exclusions = None
    if development.calendar_exclusions is not None or final.calendar_exclusions is not None:
        exclusions = {name: (development.calendar_exclusions or {}).get(name, [])
                      + (final.calendar_exclusions or {}).get(name, [])
                      for name in development.fields}
    return data.MarketInputs(pd.concat([development.levels, final.levels]), development.series,
                             development.fields, development.calendar_verified and final.calendar_verified,
                             development.calendar_policy, exclusions, development.fx)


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
        if space or base_config.get('strategy') or base_config.get('allocation_optimizer') or base_config.get('rebalance') not in {'monthly', 'quarterly', 'yearly'}:
            raise ValueError('Allocation search requires fixed weights, periodic rebalancing and an empty space')
        allocations = [] if method == 'auto' else allocation_grid(list(base_config['initial_weights']), allocation)
    if {'start', 'end', '_inputs', 'decisions'} & base_config.keys():
        raise ValueError('Use study periods and a reproducible strategy rule')
    if type(evaluate_test) is not bool:
        raise ValueError('evaluate_test must be a boolean')
    if evaluate_test:
        raise ValueError('Open the final test from a saved validation')
    if method not in {'grid', 'optuna', 'auto'} or (method == 'auto' and allocation is None):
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
        if set(rule) != {'metric', 'op', 'value'} or rule['metric'] not in CONSTRAINT_METRICS or rule['op'] not in {'<=', '>='} or isinstance(rule['value'], bool) or not isinstance(rule['value'], (int, float)) or not math.isfinite(rule['value']):
            raise ValueError('Invalid financial constraint')
    if method == 'optuna' and (isinstance(n_trials, bool) or not isinstance(n_trials, int) or n_trials < 1):
        raise ValueError('Optuna needs a positive n_trials')
    if method == 'auto' and n_trials is not None and (isinstance(n_trials, bool) or not isinstance(n_trials, int) or n_trials < 1):
        raise ValueError('Automatic allocation search needs a positive n_trials')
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
    screened_count = None
    keys = list(space)

    def evaluate(values, *, keep_evaluating_constraints=False):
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
                        if entry['status'] == 'complete':
                            entry['status'] = 'rejected'
                            entry['error'] = f"{phase}: constraint {rule['metric']} {rule['op']} {rule['value']} not satisfied"
                        if not keep_evaluating_constraints:
                            return entry
                if any(metrics.get(key) is None or not math.isfinite(metrics[key]) for key in objectives):
                    entry['status'] = 'rejected'
                    entry['error'] = f'{phase}: objective undefined'
                    return entry
        except (ValueError, TypeError, KeyError, RuntimeError, ArithmeticError) as exc:
            entry['status'] = 'failed'
            entry['error'] = f'{type(exc).__name__}: {exc}'
        return entry

    if method == 'auto':
        supported = {'cagr', 'sharpe', 'sortino', 'calmar', 'volatility', 'max_drawdown', 'total_return', 'fees'}
        if (set(objectives) | {r['metric'] for r in constraints} | {p['objective'] for p in profiles.values()}
                | {r['metric'] for p in profiles.values() for r in p.get('constraints', [])}) - supported:
            raise ValueError('Automatic allocation search does not support the requested metrics')
        assets = list(base_config['initial_weights'])
        screen_budget = 3000 if n_trials is None else n_trials
        sampled = False
        try:
            initial = allocation_grid(assets, allocation, limit=screen_budget, node_limit=max(200_000, screen_budget * 50))
            candidates = np.array([[row[a] for a in assets] for row in initial])
        except _GridBudgetExceeded:
            rows, feasible, units = _sample_allocations(assets, allocation, seed, count=screen_budget)
            candidates = np.array(sorted(rows), dtype=float) / units
            sampled = True
        screened = _screen_allocations(_inputs, ranges, assets, candidates, base_config, risk_free, annualization)
        def acceptable(pair, rules):
            def near_satisfies(metrics, rule):
                value = metrics.get(rule['metric'])
                if value is None or not np.isfinite(value):
                    return False
                tolerance = 1e-9 * max(1, abs(rule['value']))
                return value <= rule['value'] + tolerance if rule['op'] == '<=' else value >= rule['value'] - tolerance
            return all(near_satisfies(metrics, rule) for metrics in pair for rule in rules)
        chosen = set()
        # Keep multiple candidates for each objective and profile, then confirm with BT.
        targets = [(metric, constraints) for metric in objectives] + [
            (profile['objective'], constraints + profile.get('constraints', [])) for profile in profiles.values()]
        def rank_both(indices, metric):
            if not indices:
                return []
            asc = DIRECTIONS[metric] == 'minimize'
            r0 = pd.Series({i: screened[i][0][metric] for i in indices}, dtype=float).rank(ascending=asc, method='min')
            r1 = pd.Series({i: screened[i][1][metric] for i in indices}, dtype=float).rank(ascending=asc, method='min')
            return sorted(indices, key=lambda i: (max(r0[i], r1[i]), r0[i] + r1[i], i))

        if sampled:
            seen = set(rows)
            expanded = set()
            for _ in range(15):
                centers = set()
                for metric, rules in targets:
                    valid = [i for i, pair in enumerate(screened) if acceptable(pair, rules)
                             and all(pair[j].get(metric) is not None and np.isfinite(pair[j][metric]) for j in (0, 1))]
                    for idx in rank_both(valid, metric)[:8]:
                        key = tuple(np.rint(candidates[idx] * units).astype(int))
                        if key not in expanded:
                            centers.add((idx, key))
                if not centers:
                    break
                neighbors = set()
                for _center, center_key in centers:
                    expanded.add(center_key)
                    row = np.array(center_key, dtype=int)
                    for source in range(len(assets)):
                        if row[source] == 0:
                            continue
                        for target in range(len(assets)):
                            if source == target:
                                continue
                            proposal = row.copy()
                            proposal[source] -= 1
                            proposal[target] += 1
                            key = tuple(proposal)
                            if key not in seen and feasible(proposal):
                                neighbors.add(key)
                if not neighbors:
                    break
                seen.update(neighbors)
                extra = np.array(sorted(neighbors), dtype=float) / units
                candidates = np.vstack([candidates, extra])
                screened.extend(_screen_allocations(_inputs, ranges, assets, extra, base_config, risk_free, annualization))
        screened_count = len(screened)
        for metric, rules in targets:
            valid = [i for i, pair in enumerate(screened) if acceptable(pair, rules)
                     and all(pair[j].get(metric) is not None and np.isfinite(pair[j][metric]) for j in (0, 1))]
            chosen.update(rank_both(valid, metric)[:32])
            valid.sort(key=lambda i: screened[i][1][metric], reverse=DIRECTIONS[metric] == 'maximize')
            chosen.update(valid[:8])
        if len(objectives) > 1:
            valid = [i for i, pair in enumerate(screened) if acceptable(pair, constraints)
                     and all(pair[phase].get(metric) is not None and np.isfinite(pair[phase][metric])
                             for metric in objectives for phase in (0, 1))]
            if valid:
                ranks = []
                for metric in objectives:
                    for phase in (0, 1):
                        values = pd.Series({i: screened[i][phase][metric] for i in valid})
                        ranks.append(values.rank(ascending=DIRECTIONS[metric] == 'minimize', method='min'))
                balanced = pd.concat(ranks, axis=1).max(axis=1).sort_values()
                chosen.update(balanced.index[:32])
        for index in sorted(chosen):
            evaluate({f'initial_weights.{name}': float(value) for name, value in zip(assets, candidates[index])})
    elif method == 'grid':
        if allocations is not None:
            for weights in allocations:
                evaluate({f'initial_weights.{name}': value for name, value in weights.items()})
        else:
            expanded = {key: (_expand_range(space[key]) if _is_range(space[key]) else space[key]) for key in keys}
            for combo in product(*(expanded[key] for key in keys)):
                evaluate(dict(zip(keys, combo)))
    else:
        constraints_func = (
            (lambda trial: trial.user_attrs.get('constraints', [1e6] * (2 * len(constraints))))
            if constraints else None
        )
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=optuna.exceptions.ExperimentalWarning)
            sampler = optuna.samplers.TPESampler(seed=seed, constraints_func=constraints_func)
        study = optuna.create_study(directions=[DIRECTIONS[x] for x in objectives], sampler=sampler)
        def objective(trial):
            if allocations is not None:
                weights = allocations[trial.suggest_int('allocation', 0, len(allocations) - 1)]
                values = {f'initial_weights.{name}': value for name, value in weights.items()}
            else:
                values = {}
                for key in keys:
                    spec = space[key]
                    if _is_range(spec):
                        step = spec.get('step')
                        if type(spec['min']) is int and type(spec['max']) is int and (step is None or type(step) is int):
                            values[key] = trial.suggest_int(key, spec['min'], spec['max'], step=1 if step is None else step)
                        else:
                            values[key] = trial.suggest_float(
                                key, float(spec['min']), float(spec['max']),
                                step=None if step is None else float(step),
                            )
                    else:
                        values[key] = trial.suggest_categorical(key, spec)
            entry = evaluate(values, keep_evaluating_constraints=bool(constraints))
            proposals.append({'number': trial.number, 'candidate_id': entry['id'], 'status': entry['status']})
            if constraints:
                violations = [
                    _constraint_violation(entry[phase], rule)
                    for phase in ('research', 'validation') for rule in constraints
                ]
                trial.set_user_attr('constraints', violations)
            if entry['status'] == 'failed' or not entry['validation'] or any(
                entry['validation'].get(key) is None or not math.isfinite(entry['validation'][key])
                for key in objectives
            ):
                raise optuna.TrialPruned(entry['error'])
            if entry['status'] != 'complete' and not constraints:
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
        if eligible_profile:
            asc = DIRECTIONS[metric] == 'minimize'
            r_res = pd.Series({t['id']: t['research'][metric] for t in eligible_profile}, dtype=float).rank(ascending=asc, method='min')
            r_val = pd.Series({t['id']: t['validation'][metric] for t in eligible_profile}, dtype=float).rank(ascending=asc, method='min')
            eligible_profile.sort(key=lambda trial: (
                max(r_res[trial['id']], r_val[trial['id']]),
                r_res[trial['id']] + r_val[trial['id']],
                trial['id'],
            ))
            selected_profiles[name] = eligible_profile[0]['id']
        else:
            selected_profiles[name] = None
    sensitivity = []
    for key in keys:
        choices = (_expand_range(space[key]) if _is_range(space[key]) and method == 'grid'
                   else sorted({trial['parameters'][key] for trial in eligible}) if _is_range(space[key])
                   else space[key])
        for choice in choices:
            matching = [trial for trial in eligible if trial['parameters'][key] == choice]
            sensitivity.append({'parameter': key, 'value': choice, 'count': len(matching),
                                'validation_median': {metric: float(pd.Series([trial['validation'][metric] for trial in matching], dtype=float).median())
                                                      if matching else None for metric in objectives}})
    cells = [{'id': x['id'], 'parameters': x['parameters'],
              'validation': {metric: x['validation'][metric] for metric in objectives}} for x in eligible]
    return {'method': method, 'seed': seed, 'n_trials': n_trials, 'risk_free': risk_free,
            'coverage': ('exhaustive' if method == 'grid' and all(x['status'] != 'failed' for x in records)
                         else 'best_found'),
            'distinct_candidates': len(records),
            'screened_candidates': screened_count,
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
