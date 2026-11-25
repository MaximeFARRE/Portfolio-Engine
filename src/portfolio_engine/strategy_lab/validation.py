"""Development diagnostics and chronological evaluation of a frozen strategy."""

from datetime import date
from itertools import product

import ffn
import numpy as np
import pandas as pd

from portfolio_engine.strategy_lab.analytics import analyze
from portfolio_engine.strategy_lab.backtest import _load_inputs
from portfolio_engine.strategy_lab.strategy_optimization import (
    _candidate, _periods, _run_candidate, search_strategies,
)


def walk_forward_splits(sessions, *, train_size, validation_size, test_size,
                        expanding=False, label_horizon=0, embargo=0):
    """Split observed sessions into research, selection and forward evaluation.

    A fixed label horizon is purged at both boundaries. The embargo adds a
    buffer before each evaluation and between successive forward windows.
    """
    sizes = (train_size, validation_size, test_size, label_horizon, embargo)
    if any(type(size) is not int for size in sizes) or min(sizes[:3]) < 2 or min(sizes[3:]) < 0:
        raise ValueError("Invalid walk-forward sizes or gaps")
    dates = pd.DatetimeIndex(sessions)
    if dates.hasnans or not dates.is_unique or not dates.is_monotonic_increasing:
        raise ValueError("Sessions must be unique and increasing")
    gap = label_horizon + embargo
    first_test = train_size + validation_size + 2 * gap
    for start in range(first_test, len(dates) - test_size + 1, test_size + embargo):
        validation_end = start - gap
        research_end = validation_end - validation_size - gap
        bounds = {
            "research": (0 if expanding else research_end - train_size, research_end),
            "validation": (validation_end - validation_size, validation_end),
            "test": (start, start + test_size),
        }
        yield {name: [dates[left].date().isoformat(), dates[right - 1].date().isoformat()]
               for name, (left, right) in bounds.items()}


def selection_bias(returns: pd.DataFrame, *, complete_cohort=False, dsr_assumptions=False,
                   n_blocks=8, annualization=252, risk_free=0.0):
    """Compute supervised selection diagnostics on a fixed development cohort."""
    if type(n_blocks) is not int or n_blocks < 4 or n_blocks > 16 or n_blocks % 2:
        raise ValueError("n_blocks must be even and between 4 and 16")
    if type(annualization) is not int or annualization < 1 or not np.isfinite(risk_free) or risk_free <= -1:
        raise ValueError("Invalid annualization or risk-free rate")
    reason = None
    if not complete_cohort:
        reason = "Requires the complete predeclared cohort, including underperformers"
    elif returns.shape[1] < 2 or len(returns) < 60:
        reason = "Requires at least two distinct trials and 60 aligned returns"
    elif (not returns.index.is_unique or not returns.index.is_monotonic_increasing
          or not returns.columns.is_unique or not np.isfinite(returns.to_numpy(dtype=float)).all()
          or (returns <= -1).any().any() or returns.T.duplicated().any()):
        reason = "Trials must be distinct, finite, aligned and chronological"
    if reason:
        return {"dsr": {"reason": reason}, "pbo": {"reason": reason}}
    sharpes = ffn.calc_sharpe(returns, rf=float(risk_free), nperiods=annualization)
    output = {"dsr": {"reason": "Requires approximately independent returns and a defensible trial count"},
              "pbo": {"reason": "Requires at least 10 observations per contiguous block"}}
    if not np.isfinite(sharpes).all():
        return {key: {"reason": "At least one trial has undefined Sharpe"} for key in output}
    if dsr_assumptions:
        winner = sharpes.idxmax()
        if (sharpes == sharpes.max()).sum() > 1 or np.isclose(sharpes.std(), 0):
            output["dsr"] = {"reason": "Requires a unique Sharpe winner and dispersed trial Sharpes"}
        else:
            value = ffn.calc_deflated_sharpe_ratio(returns[winner], sharpes,
                                                 rf=float(risk_free), nperiods=annualization)
            output["dsr"] = ({"probability": float(value), "winner": winner,
                              "trials": len(sharpes)} if np.isfinite(value)
                             else {"reason": "DSR undefined for this sample"})
    if len(returns) >= 10 * n_blocks:
        # A constant risk-free adjustment preserves the default CSCV implementation.
        excess = returns - ((1 + risk_free) ** (1 / annualization) - 1)
        result = ffn.calc_prob_backtest_overfitting(excess, n_blocks=n_blocks, full_output=True)
        if np.isfinite(result["pbo"]):
            output["pbo"] = {"probability": result["pbo"], "logits": result["logits"],
                             "blocks": n_blocks, "discarded_tail": len(returns) % n_blocks}
        else:
            output["pbo"] = {"reason": "At least one CSCV combination has undefined Sharpe"}
    return output


def bootstrap_paths(returns: pd.Series, *, block_size=10, simulations=500, seed=0):
    """Circular block bootstrap of realized simple returns on a fixed horizon."""
    if type(block_size) is not int or block_size < 2 or type(simulations) is not int or simulations < 2:
        raise ValueError("Invalid block size or simulation count")
    values = returns.to_numpy(dtype=float)
    if (not returns.index.is_unique or not returns.index.is_monotonic_increasing
            or not np.isfinite(values).all() or (values <= -1).any()):
        raise ValueError("Bootstrap requires ordered, unique and complete returns above -100%")
    if len(values) < max(30, block_size * 5):
        return {"reason": "Requires at least 30 returns and five blocks"}
    rng = np.random.default_rng(seed)
    paths = np.empty((simulations, len(values) + 1))
    paths[:, 0] = 1
    for path in paths:
        starts = rng.integers(len(values), size=(len(values) + block_size - 1) // block_size)
        indexes = (starts[:, None] + np.arange(block_size)).ravel()[:len(values)] % len(values)
        path[1:] = np.cumprod(1 + values[indexes])
    if not np.isfinite(paths).all():
        raise ValueError("Non-finite bootstrap wealth")
    quantiles = np.quantile(paths, [.05, .5, .95], axis=0)
    return {"wealth_quantiles": pd.DataFrame(quantiles.T, columns=["p05", "p50", "p95"]),
            "terminal_returns": (paths[:, -1] - 1).tolist(), "block_size": block_size,
            "simulations": simulations, "seed": seed,
            "assumption": "Historical blocks are representative of the simulated regime"}


def validate_strategy(base_config, space, periods, *, search=None, walk_forward=None,
                      label_horizon=0, embargo=0, stress_periods=None, subperiods=None,
                      sensitivity=None, bootstrap=None, selection_diagnostics=None,
                      evaluate_final=False):
    """Run diagnostics on development data and optionally evaluate one frozen final candidate."""
    requested = _periods(periods)
    if base_config.get("decisions") is not None:
        raise ValueError("Use a reproducible rule instead of externally supplied decisions")
    if any(type(value) is not int or value < 0 for value in (label_horizon, embargo)):
        raise ValueError("Label horizon and embargo must be nonnegative session counts")
    gap = label_horizon + embargo
    options = dict(search or {})
    if "evaluate_test" in options:
        raise ValueError("Use evaluate_final to control final evaluation")
    analytics_options = {key: options[key] for key in ("risk_free", "annualization") if key in options}
    splits = {name: [d.isoformat() for d in bounds] for name, bounds in requested.items()}
    if gap or walk_forward is not None:
        levels, _ = _load_inputs(base_config["initial_weights"], splits["research"][0],
                                splits["validation"][1], base_config["currency"],
                                base_config.get("benchmark"), base_config.get("allow_index_proxy", False))
        sessions = levels.index
        if levels.empty or levels.isna().any().any():
            raise ValueError("Walk-forward planning requires shared observed sessions")
        if gap:
            for phase in ("research", "validation"):
                left, right = splits[phase]
                available = sessions[(sessions >= left) & (sessions <= right)]
                if len(available) < gap + 2:
                    raise ValueError(f"Insufficient {phase} sessions after purging and embargo")
                splits[phase][1] = available[-gap - 1].date().isoformat()
    for section in (stress_periods or {}, subperiods or {}):
        for start, end in section.values():
            left, right = date.fromisoformat(start), date.fromisoformat(end)
            if not any(date.fromisoformat(low) <= left < right <= date.fromisoformat(high)
                       for low, high in (splits["research"], splits["validation"])):
                raise ValueError("Stress and stability scenarios must stay inside a development period")

    study = search_strategies(base_config, space, splits, evaluate_test=False, **options)
    report = {"study": study, "walk_forward": [], "stress": {}, "subperiods": {},
              "sensitivity": [], "final_test": None, "assessment": "diagnostic_only",
              "label_horizon": label_horizon, "embargo": embargo,
              "limitations": ["Independent fresh-cash windows without pre-window warmup",
                              "Historical data may be revised and is not established point-in-time",
                              "No persistent holdout quarantine across separate calls"]}

    def evaluate(config, bounds, *, include_bootstrap=False):
        try:
            result = _run_candidate(config, *bounds)
            analysis = analyze(result, **analytics_options)
        except (ValueError, TypeError, KeyError, RuntimeError, ArithmeticError) as exc:
            return {"period": bounds, "error": f"{type(exc).__name__}: {exc}"}
        if (bounds == splits["validation"] and "validation" in study["provenance"]
                and result.metadata.get("input_hash_sha256")
                != study["provenance"]["validation"]["input_hash_sha256"]):
            raise RuntimeError("Validation data changed before robustness diagnostics")
        output = {"metrics": analysis.metrics, "base_100": analysis.base_100,
                  "drawdown": analysis.drawdown, "period": bounds, "metadata": analysis.metadata}
        if include_bootstrap:
            output["bootstrap"] = bootstrap_paths(analysis.returns.iloc[1:], **bootstrap)
        return output

    if selection_diagnostics is not None:
        if label_horizon:
            report["selection_bias"] = {"reason": "CSCV does not purge overlapping forward labels"}
        elif study["method"] != "grid" or any(trial["research"] is None for trial in study["trials"]):
            report["selection_bias"] = {"reason": "Requires an exhaustive grid with every research trial evaluable"}
        else:
            cohort = {}
            for trial in study["trials"]:
                config = _candidate(base_config, trial["parameters"])
                result = _run_candidate(config, *splits["research"])
                if result.metadata["input_hash_sha256"] != study["provenance"]["research"]["input_hash_sha256"]:
                    raise RuntimeError("Research data changed before selection diagnostics")
                cohort[str(trial["id"])] = analyze(result, **analytics_options).returns.iloc[1:]
            report["selection_bias"] = selection_bias(pd.DataFrame(cohort), **analytics_options, **selection_diagnostics)

    if walk_forward is not None:
        # Only development data can enter these folds. Earlier forward windows
        # can feed a later fit once they are in its past.
        for fold in walk_forward_splits(sessions, label_horizon=label_horizon, embargo=embargo,
                                        **walk_forward):
            if fold["test"][0] < splits["validation"][0] or fold["test"][1] > splits["validation"][1]:
                continue
            fitted = search_strategies(base_config, space, fold, evaluate_test=False, **options)
            selection = fitted["selected"]
            evaluation = None
            if selection is not None:
                candidate = _candidate(base_config, fitted["trials"][selection]["parameters"])
                evaluation = evaluate(candidate, fold["test"])
            report["walk_forward"].append({"periods": fold, "selected": fitted["selected"],
                                           "trials": fitted["trials"], "provenance": fitted["provenance"],
                                           "evaluation": evaluation})
        if not report["walk_forward"]:
            raise ValueError("No complete walk-forward fold inside validation")

    if study["selected"] is None:
        return report
    selected = _candidate(base_config, study["trials"][study["selected"]]["parameters"])
    report["selected_config"] = selected
    winner = study["trials"][study["selected"]]
    report["parameter_neighbors"] = [
        {"id": trial["id"], "parameters": trial["parameters"], "status": trial["status"],
         "validation": trial["validation"]}
        for trial in study["trials"]
        if sum(trial["parameters"][key] != value for key, value in winner["parameters"].items()) == 1
    ]
    for name, bounds in (stress_periods or {}).items():
        report["stress"][name] = evaluate(selected, bounds)
    for name, bounds in (subperiods or {}).items():
        report["subperiods"][name] = evaluate(selected, bounds)
    if sensitivity is not None:
        path = ("allocation_optimizer.frequency" if "allocation_optimizer" in selected else
                "strategy.frequency" if selected.get("strategy") else "rebalance")
        default_frequency = (selected[path.split(".")[0]].get("frequency", "monthly")
                             if "." in path else selected.get("rebalance"))
        fees = sensitivity.get("fee_rates", [selected.get("fee_rate", 0.0)])
        frequencies = sensitivity.get("frequencies", [default_frequency])
        for fee, frequency in product(fees, frequencies):
            config = _candidate(selected, {"fee_rate": fee, path: frequency})
            report["sensitivity"].append({"fee_rate": fee, "frequency": frequency,
                                          **evaluate(config, splits["validation"])})
    if bootstrap is not None:
        report["validation_bootstrap"] = evaluate(selected, splits["validation"], include_bootstrap=True)
    if evaluate_final:
        report["final_test"] = evaluate(selected, splits["test"])
    return report
