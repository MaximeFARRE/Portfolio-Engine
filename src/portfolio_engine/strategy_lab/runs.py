"""Local, immutable experiment records and replay through the existing research engines."""

from collections import Counter
from contextlib import closing, contextmanager
from dataclasses import fields, is_dataclass
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
from importlib.util import find_spec
import json
import os
from pathlib import Path
import platform
import sqlite3
from uuid import uuid4
import warnings
import zlib

import pandas as pd

from portfolio_engine.strategy_lab.backtest import BacktestResult, run_backtest

KINDS = ("strategy", "backtest", "analytics", "optimize", "strategy-search", "validate")
_EXPERIMENT_COLUMNS = "id, kind, name, created_at, parent_id, config, details"


class ProtocolConflict(ValueError):
    """A protocol period was changed, previously accessed or already consumed."""


def json_ready(value):
    """Convert engine outputs to the JSON representation shared with the CLI."""
    if isinstance(value, BacktestResult):
        result = {field.name: json_ready(getattr(value, field.name))
                  for field in fields(value) if field.name != "transactions"}
        result["transactions"] = json.loads(value.transactions.reset_index().to_json(
            orient="records", date_format="iso", double_precision=15))
        return result
    if isinstance(value, pd.DataFrame):
        return json.loads(value.to_json(orient="index", date_format="iso", double_precision=15))
    if isinstance(value, pd.Series):
        return json.loads(value.to_json(date_format="iso", double_precision=15))
    if is_dataclass(value):
        return {field.name: json_ready(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, dict):
        return {key: json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_ready(item) for item in value]
    return value


def execute(kind, config, *, store=None, details=True):
    """Execute the same JSON specification from Python or the command line."""
    if kind == "strategy":
        return {"strategy_config": config}
    if kind == "backtest":
        return run_backtest(**config)
    if kind == "analytics":
        from portfolio_engine.strategy_lab.analytics import compare

        options = dict(config)
        runs = {name: run_backtest(**spec) for name, spec in options.pop("runs").items()}
        benchmarks = {name: run_backtest(**spec) for name, spec in options.pop("benchmarks", {}).items()}
        return compare(runs, benchmark_runs=benchmarks, **options)
    if kind == "optimize":
        from portfolio_engine.strategy_lab.analytics import analyze
        from portfolio_engine.strategy_lab.optimization import historical_backtest, optimize

        options = dict(config)
        mode = options.pop("mode", "single")
        if mode == "single":
            return optimize(**options)
        if mode == "historical":
            result = historical_backtest(**options)
            analysis = {"analytics": analyze(result, risk_free=options.get("risk_free", 0.0),
                                             annualization=options.get("annualization", 252))}
            return {**json_ready(result), **analysis} if details else analysis
        raise ValueError("mode must be single or historical")
    if kind == "strategy-search":
        from portfolio_engine.strategy_lab.strategy_optimization import search_strategies

        return search_strategies(**({"space": {}, **config} if config.get("allocation") else config), _store=store)
    if kind == "validate":
        from portfolio_engine.strategy_lab.validation import validate_strategy

        return validate_strategy(**({"space": {}, **config} if config.get("allocation") else config), _store=store)
    raise ValueError(f"Unknown experiment kind: {kind}")


def _dump(value, *, canonical=False):
    return json.dumps(value, ensure_ascii=False, allow_nan=False,
                      sort_keys=canonical, separators=(",", ":"))


def _source_digest(source):
    digest = sha256()
    for path in sorted(source.rglob("*.py")):
        digest.update(path.relative_to(source).as_posix().encode() + b"\0")
        digest.update(sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def _versions():
    packages = ("portfolio-engine", "financial-data-engine", "bt", "ffn", "pandas",
                "numpy", "scipy", "skfolio", "scikit-learn", "cvxpy-base", "clarabel", "optuna")
    return {"python": platform.python_version(), "platform": platform.platform(),
            "source_sha256": {
                "portfolio_engine": _source_digest(Path(__file__).resolve().parents[1]),
                "financial_data": _source_digest(Path(find_spec("financial_data").origin).resolve().parent),
            },
            "packages": {name: version(name) for name in packages}}


def _audit(value, path, fingerprints, warnings):
    """Record the actual input digests and warning messages emitted by the engines."""
    if isinstance(value, dict):
        if value.get("input_hash_sha256"):
            fingerprints[_dump(path)] = value["input_hash_sha256"]
        for key, item in value.items():
            if key in {"warning", "warnings", "limitations"}:
                warnings.update(message for message in (item if isinstance(item, list) else [item])
                                if isinstance(message, str))
            if isinstance(item, (dict, list)):
                _audit(item, [*path, key], fingerprints, warnings)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            if isinstance(item, (dict, list)):
                _audit(item, [*path, index], fingerprints, warnings)


def _stable_result(value):
    if isinstance(value, dict):
        return {key: _stable_result(item) for key, item in value.items() if key != "duration_seconds"}
    if isinstance(value, list):
        return [_stable_result(item) for item in value]
    return value


def summarize(kind, result):
    """Return metrics and provenance for the CLI without encoding time series."""
    if isinstance(result, BacktestResult):
        from portfolio_engine.strategy_lab.analytics import analyze

        analysis = analyze(result) if len(result.nav) >= 2 else None
        return {"metrics": None if analysis is None else analysis.metrics,
                "coverage": result.metadata.get("coverage"),
                "observations": len(result.nav),
                "currency": result.metadata.get("currency"),
                "index_proxy": result.metadata.get("index_proxy"),
                "price_fields": result.metadata.get("price_fields"),
                "input_hash_sha256": result.metadata.get("input_hash_sha256"),
                "warning": result.metadata.get("warning")}
    if kind == "optimize" and not isinstance(result, dict):
        return {"weights": result.weights, "expected_return": result.expected_return,
                "volatility": result.volatility, "risk_contributions": result.risk_contributions,
                "metadata": {key: value for key, value in result.metadata.items() if key != "frontier"},
                "frontier_points": len(result.metadata.get("frontier") or [])}
    summary = _summary(kind, result)
    if kind == "validate":
        summary["assessment"] = result["assessment"]
        summary["walk_forward_folds"] = len(result["walk_forward"])
        if "selection_bias" in result:
            summary["selection_bias"] = {
                name: {key: value for key, value in diagnostic.items() if key != "logits"}
                if isinstance(diagnostic, dict) else diagnostic
                for name, diagnostic in result["selection_bias"].items()
            }
    return summary


def _summary(kind, result):
    if kind == "strategy":
        return {"status": "draft"}
    if kind == "analytics":
        return {**{group: {name: _summary("backtest", item) for name, item in result[group].items()}
                   for group in ("runs", "reference_runs")},
                "relative_metrics": result.get("relative_metrics", {})}
    if kind in {"validate", "strategy-search"}:
        study = result["study"] if kind == "validate" else result
        selected = next((trial for trial in study["trials"] if trial["id"] == study["selected"]), {})
        by_id = {trial["id"]: trial for trial in study["trials"]}
        profiles = {}
        for name, identifier in (study.get("selected_profiles") or {}).items():
            trial = by_id.get(identifier, {})
            profiles[name] = {"id": identifier, "parameters": trial.get("parameters"),
                              "research": trial.get("research"), "validation": trial.get("validation")}
        final = result["final_test"]
        final_summary = (
            {"period": final.get("period"),
             "profiles": {name: _summary("backtest", item) for name, item in final["profiles"].items()}}
            if isinstance(final, dict) and isinstance(final.get("profiles"), dict)
            else (_summary("backtest", final) if final else None)
        )
        return {"periods": study["periods"], "objectives": study["objectives"],
                "risk_free": study["risk_free"], "annualization": study["annualization"],
                "trial_count": len(study["trials"]), "selected_parameters": selected.get("parameters"),
                "selected_profiles": profiles, "profile_error": result.get("profile_error"),
                "protocol": result.get("protocol"),
                "trial_statuses": dict(Counter(trial["status"] for trial in study["trials"])),
                "research": selected.get("research"), "validation": selected.get("validation"),
                "final_test": final_summary}
    if kind == "optimize" and "analytics" not in result:
        return {key: result[key] for key in ("weights", "expected_return", "volatility")}
    report = result if is_dataclass(result) else result.get("analytics", result)
    if is_dataclass(report):
        report = {"metrics": report.metrics, "metadata": report.metadata, "base_100": report.base_100}
    metadata = report.get("metadata", {})
    context = {key: metadata.get(key) for key in
               ("currency", "benchmark", "risk_free", "annualization", "index_proxy", "availability",
                "coverage", "input_hash_sha256", "warning")}
    series = report.get("base_100", {})
    if isinstance(series, pd.Series):
        series = series.index.strftime("%Y-%m-%d")
    context["observed_range"] = [next(iter(series)), next(reversed(series))] if len(series) else None
    nav = result.get("nav") if isinstance(result, dict) else None
    return {"metrics": report.get("metrics"), "context": context,
            "nav_range": [next(iter(nav)), next(reversed(nav))] if nav else None,
            "error": report.get("error")}


class ExperimentStore:
    """One SQLite row per completed experiment, including its derived results."""

    def __init__(self, path=None):
        self.path = Path(path or os.environ.get("PORTFOLIO_ENGINE_EXPERIMENTS_DB")
                         or "~/.portfolio_engine/experiments.db").expanduser()

    def preflight(self, periods, *, protocol="default", warmup_start=None):
        """Check period conflicts without creating or changing the registry."""
        from datetime import date
        from portfolio_engine.strategy_lab.strategy_optimization import _periods

        if not isinstance(protocol, str) or not protocol.strip():
            raise ValueError("A named research protocol is required")
        ranges = _periods(periods)
        start = date.fromisoformat(warmup_start) if warmup_start else ranges["research"][0]
        if start > ranges["research"][0]:
            raise ValueError("Warmup must start on or before research")
        development = [start.isoformat(), ranges["validation"][1].isoformat()]
        final = [x.isoformat() for x in ranges["test"]]
        conflicts, warnings = [], []
        def overlaps(a, b):
            return a[0] <= b[1] and b[0] <= a[1]
        if self.path.is_file():
            with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
                tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if "research_protocols" in tables:
                    for name, first, last, consumed in conn.execute(
                            "SELECT name, test_start, test_end, consumed_at FROM research_protocols"):
                        bounds = [first, last]
                        if name == protocol and bounds != final:
                            conflicts.append(f"Protocol {name!r} has a different sealed test period")
                        if consumed and overlaps(bounds, development):
                            conflicts.append(f"Development overlaps consumed test {name!r}")
                        if consumed and overlaps(bounds, final):
                            conflicts.append(f"Final period overlaps consumed test {name!r}")
                        if not consumed and overlaps(bounds, development):
                            warnings.append(f"Development overlaps unconsumed sealed test {name!r}; opening it later will be blocked")
                if "research_development" in tables:
                    for name, first, last in conn.execute("SELECT protocol, start, end FROM research_development"):
                        if overlaps([first, last], final):
                            conflicts.append(f"Final period overlaps recorded development {name!r}")
                if "experiments" in tables:
                    for config_raw, details_raw in conn.execute(
                            "SELECT config, details FROM experiments WHERE kind IN ('strategy-search', 'validate')"):
                        config, summary = json.loads(config_raw), json.loads(details_raw).get("summary", {})
                        bounds = summary.get("periods") or {}
                        research, validation, test = bounds.get("research"), bounds.get("validation"), bounds.get("test")
                        if research and validation:
                            prior = [(config.get("base_config") or {}).get("warmup_start") or research[0], validation[1]]
                            if overlaps(prior, final):
                                conflicts.append("Final period overlaps a saved development period")
                        if test and summary.get("final_test") is not None:
                            if overlaps(test, final):
                                conflicts.append("Final period overlaps a saved final test")
                            if overlaps(test, development):
                                conflicts.append("Development overlaps a saved final test")
        conflicts, warnings = sorted(set(conflicts)), sorted(set(warnings))
        return {"compatible": not conflicts, "development": development, "test": final,
                "protocol": protocol, "conflicts": conflicts, "warnings": warnings,
                "note": "Read-only snapshot; the registry checks again at execution and final opening. Other registries and unrecorded reads are unknown."}

    @contextmanager
    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA secure_delete = ON")
            with conn:
                conn.execute("""CREATE TABLE IF NOT EXISTS experiments (
                    id TEXT PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL,
                    created_at TEXT NOT NULL, parent_id TEXT, config TEXT NOT NULL,
                    details TEXT NOT NULL, result BLOB NOT NULL)""")
                yield conn

    def register_protocol(self, name, bounds, *, candidate=None, development=None):
        """Seal one final period per protocol and atomically consume it before reading."""
        if not isinstance(name, str) or not name.strip():
            raise ValueError("A named research protocol is required")
        start, end = bounds
        with self._connect() as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS research_protocols (
                name TEXT PRIMARY KEY, test_start TEXT NOT NULL, test_end TEXT NOT NULL,
                consumed_at TEXT, candidate TEXT)""")
            conn.execute("""CREATE TABLE IF NOT EXISTS research_development (
                protocol TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL,
                PRIMARY KEY (protocol, start, end))""")
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM research_protocols WHERE name = ?", (name,)).fetchone()
            if row is not None and (row["test_start"], row["test_end"]) != (start, end):
                raise ProtocolConflict(f"Research protocol {name!r} has a different sealed test period")
            if row is None:
                conn.execute("INSERT INTO research_protocols VALUES (?, ?, ?, NULL, NULL)", (name, start, end))
            consumed_at = row["consumed_at"] if row else None
            if development is not None:
                dev_start, dev_end = development
                overlap = conn.execute("""SELECT 1 FROM research_protocols
                    WHERE consumed_at IS NOT NULL AND test_start <= ? AND test_end >= ? LIMIT 1""",
                    (dev_end, dev_start)).fetchone()
                if overlap:
                    raise ProtocolConflict("Development overlaps a consumed final period")
                legacy = conn.execute("""SELECT 1 FROM experiments
                    WHERE kind IN ('strategy-search', 'validate')
                    AND json_type(details, '$.summary.final_test') = 'object'
                    AND json_extract(details, '$.summary.periods.test[0]') <= ?
                    AND json_extract(details, '$.summary.periods.test[1]') >= ? LIMIT 1""",
                    (dev_end, dev_start)).fetchone()
                if legacy:
                    raise ProtocolConflict("Development overlaps a previously recorded final test")
                conn.execute("INSERT OR IGNORE INTO research_development VALUES (?, ?, ?)",
                             (name, dev_start, dev_end))
            if candidate is not None:
                if consumed_at is not None:
                    raise ProtocolConflict(f"Final test already consumed for research protocol {name!r}")
                overlap = conn.execute("""SELECT name FROM research_protocols
                    WHERE consumed_at IS NOT NULL AND test_start <= ? AND test_end >= ? LIMIT 1""",
                    (end, start)).fetchone()
                if overlap is not None:
                    raise ProtocolConflict("Final test overlaps a consumed test period")
                overlap = conn.execute("""SELECT 1 FROM research_development
                    WHERE start <= ? AND end >= ? LIMIT 1""", (end, start)).fetchone()
                if overlap:
                    raise ProtocolConflict("Final test overlaps previously accessed development data")
                previous = conn.execute("""SELECT 1 FROM experiments
                    WHERE kind IN ('strategy-search', 'validate')
                    AND coalesce(json_extract(config, '$.base_config.warmup_start'),
                                 json_extract(details, '$.summary.periods.research[0]')) <= ?
                    AND json_extract(details, '$.summary.periods.validation[1]') >= ? LIMIT 1""",
                    (end, start)).fetchone()
                if previous:
                    raise ProtocolConflict("Final test overlaps a previously recorded development period")
                legacy = conn.execute("""SELECT 1 FROM experiments
                    WHERE kind IN ('strategy-search', 'validate')
                    AND json_type(details, '$.summary.final_test') = 'object'
                    AND json_extract(details, '$.summary.periods.test[0]') <= ?
                    AND json_extract(details, '$.summary.periods.test[1]') >= ? LIMIT 1""",
                    (end, start)).fetchone()
                if legacy is not None:
                    raise ProtocolConflict("Final test overlaps a previously recorded legacy test")
                consumed_at = datetime.now(timezone.utc).isoformat()
                conn.execute("UPDATE research_protocols SET consumed_at = ?, candidate = ? WHERE name = ?",
                             (consumed_at, _dump(candidate), name))
        return {"name": name, "test_period": list(bounds), "consumed_at": consumed_at}

    def save(self, kind, config, result=None, *, name=None, parent_id=None, runtime_warnings=()):
        """Save an already computed result, or register a strategy configuration."""
        if kind not in KINDS or not isinstance(config, dict):
            raise ValueError("Expected an experiment kind and a JSON configuration object")
        if result is None:
            if kind != "strategy":
                raise ValueError("A completed result is required")
            result = execute(kind, config)
        if isinstance(result, BacktestResult):
            from portfolio_engine.strategy_lab.analytics import analyze

            backtest = result
            result = json_ready(backtest)
            if len(backtest.nav) >= 2:
                result["analytics"] = analyze(backtest)
        # JSON key order is retained in config because some strategies use the first asset.
        config_json = _dump(config)
        result = json_ready(result)
        fingerprints, messages = {}, set(runtime_warnings)
        _audit(result, [], fingerprints, messages)
        details = {
            "versions": _versions(), "data_fingerprints": fingerprints,
            "warnings": sorted(messages), "summary": _summary(kind, result),
            "result_sha256": sha256(_dump(_stable_result(result), canonical=True).encode()).hexdigest(),
        }
        entry = (uuid4().hex, kind, name or kind, datetime.now(timezone.utc).isoformat(),
                 parent_id, config_json, _dump(details), zlib.compress(_dump(result).encode()))
        with self._connect() as conn:
            conn.execute("INSERT INTO experiments VALUES (?, ?, ?, ?, ?, ?, ?, ?)", entry)
        return self._decode(entry)

    @staticmethod
    def _decode(row):
        identifier, kind, name, created, parent, config, details, *result = row
        record = {"id": identifier, "kind": kind, "name": name, "created_at": created,
                  "parent_id": parent, "config": json.loads(config), **json.loads(details)}
        if result:
            record["result"] = json.loads(zlib.decompress(result[0]))
        return record

    def run(self, kind, config, *, name=None, parent_id=None):
        """Execute and save a research specification."""
        if not isinstance(config, dict):
            raise ValueError("Expected a JSON configuration object")
        config = json.loads(_dump(config))
        with warnings.catch_warnings(record=True) as captured:
            result = (execute(kind, config, store=self) if kind in {"strategy-search", "validate"}
                      else execute(kind, config))
        messages = [f"{item.category.__name__}: {item.message}" for item in captured]
        return self.save(kind, config, result, name=name, parent_id=parent_id, runtime_warnings=messages)

    def freeze_profiles(self, identifier, selections):
        """Freeze explicitly selected completed trials before any final-period read."""
        from portfolio_engine.strategy_lab.analytics import analyze
        from portfolio_engine.strategy_lab.strategy_optimization import (
            _development_inputs, _periods, _research_protocol, _run_candidate, _satisfies,
        )

        record = self.get(identifier)
        result, config = record["result"], record["config"]
        if (record["kind"] != "validate" or result.get("final_test") is not None
                or not config.get("allocation") or not result.get("development_fingerprint")):
            raise ProtocolConflict("A closed allocation validation with a fingerprint is required")
        if (not isinstance(selections, dict) or not 1 <= len(selections) <= 8
                or any(not isinstance(k, str) or not k.strip() or type(v) is not int for k, v in selections.items())
                or len(set(selections.values())) != len(selections)):
            raise ValueError("Choose one to eight distinct trial IDs with profile names")
        if config.get("profiles") and set(selections) != set(config["profiles"]):
            raise ValueError("Selections must use exactly the declared profile names")
        if record["versions"] != _versions():
            raise ProtocolConflict("Code or environment changed; selections were not frozen")
        ranges = _periods(config["periods"])
        _research_protocol(self, config.get("protocol", "default"), ranges["test"], opening=True)
        trials = {trial["id"]: trial for trial in result["study"]["trials"]}
        for name, identifier in selections.items():
            trial = trials.get(identifier)
            if not trial or trial["status"] != "complete":
                raise ValueError("Only completed eligible trials can be frozen")
            rules = (config.get("profiles") or {}).get(name, {}).get("constraints", [])
            if any(not _satisfies(trial[phase], rule) for phase in ("research", "validation") for rule in rules):
                raise ValueError(f"Trial does not satisfy the constraints for profile {name}")
        inputs = _development_inputs(config["base_config"], ranges)
        digest = inputs.provenance(inputs.levels.index[0].date().isoformat(),
                                   inputs.levels.index[-1].date().isoformat())["input_hash_sha256"]
        if digest != result["development_fingerprint"]:
            raise ProtocolConflict("Development data changed; selections were not frozen")
        selected = {name: trials[trial_id]["effective_config"] for name, trial_id in selections.items()}
        options = config.get("search") or {}
        details = {}
        for name, candidate in selected.items():
            details[name] = {}
            for phase in ("research", "validation"):
                bounds = result["study"]["periods"][phase]
                backtest = _run_candidate(candidate, *bounds, inputs)
                analysis = analyze(backtest, **{k: options[k] for k in ("risk_free", "annualization") if k in options})
                details[name][phase] = {"metrics": analysis.metrics, "base_100": analysis.base_100,
                                        "drawdown": analysis.drawdown, "period": bounds,
                                        "metadata": analysis.metadata,
                                        "backtest": json_ready(backtest), "analytics": json_ready(analysis)}
        result["study"]["selected_profiles"] = selections
        result["selected_configs"], result["profile_details"] = selected, details
        result.pop("profile_error", None)
        return self.save("validate", config, result, name=f"{record['name']} · profils figés",
                         parent_id=record["id"], runtime_warnings=record["warnings"])

    def open_final(self, identifier):
        """Evaluate the candidate saved in a validation after checking development data."""
        from portfolio_engine.strategy_lab.analytics import analyze
        from portfolio_engine.strategy_lab.strategy_optimization import (
            _development_inputs, _final_inputs, _periods, _research_protocol, _run_candidate,
        )

        record = self.get(identifier)
        result, config = record["result"], record["config"]
        if record["kind"] != "validate" or result.get("final_test") is not None:
            raise ProtocolConflict("A closed saved validation is required")
        selected = result.get("selected_configs") or result.get("selected_config")
        fingerprint = result.get("development_fingerprint")
        if not selected or not fingerprint:
            raise ProtocolConflict("Saved validation lacks a frozen candidate or development fingerprint")
        if record["versions"] != _versions():
            raise ProtocolConflict("Code or environment changed; final test was not consumed")
        ranges = _periods(config["periods"])
        store, protocol = _research_protocol(self, config.get("protocol", "default"), ranges["test"], opening=True)
        inputs = _development_inputs(config["base_config"], ranges)
        current = inputs.provenance(inputs.levels.index[0].date().isoformat(),
                                    inputs.levels.index[-1].date().isoformat())["input_hash_sha256"]
        if current != fingerprint:
            raise ProtocolConflict("Development data changed; final test was not consumed")
        final_inputs = _final_inputs(config["base_config"], inputs, store, protocol, ranges, selected)
        start, end = (day.isoformat() for day in ranges["test"])
        options = config.get("search") or {}
        def evaluate(candidate):
            try:
                backtest = _run_candidate(candidate, start, end, final_inputs)
                analysis = analyze(backtest, **{key: options[key] for key in ("risk_free", "annualization") if key in options})
                return {"metrics": analysis.metrics, "base_100": analysis.base_100,
                        "drawdown": analysis.drawdown, "period": [start, end], "metadata": analysis.metadata,
                        "backtest": json_ready(backtest), "analytics": json_ready(analysis)}
            except (ValueError, TypeError, KeyError, RuntimeError, ArithmeticError) as exc:
                return {"period": [start, end], "error": f"{type(exc).__name__}: {exc}"}
        final = ({"period": [start, end], "profiles": {name: evaluate(candidate)
                  for name, candidate in selected.items()}}
                 if result.get("selected_configs") else evaluate(selected))
        result["final_test"], result["protocol"] = final, protocol
        return self.save("validate", {**config, "evaluate_final": True}, result,
                         name=f"{record['name']} · test final", parent_id=identifier,
                         runtime_warnings=record["warnings"])

    def get(self, identifier, *, details=True):
        """Read the saved record and optionally its compressed result."""
        columns = f"{_EXPERIMENT_COLUMNS}, result" if details else _EXPERIMENT_COLUMNS
        with self._connect() as conn:
            row = conn.execute(f"SELECT {columns} FROM experiments WHERE id = ?", (identifier,)).fetchone()  # noqa: S608
        if row is None:
            raise KeyError(identifier)
        return self._decode(row)

    def list(self, *, kind=None, query=None, since=None, limit=50):
        """Search names and configuration text with optional kind and UTC date filters."""
        if kind is not None and kind not in KINDS:
            raise ValueError(f"Unknown experiment kind: {kind}")
        if type(limit) is not int or limit < 1:
            raise ValueError("limit must be a positive integer")
        if since is not None:
            since = datetime.strptime(since, "%Y-%m-%d").date().isoformat()
        with self._connect() as conn:
            rows = conn.execute(f"""SELECT {_EXPERIMENT_COLUMNS}
                FROM experiments WHERE (? IS NULL OR kind = ?)
                AND (? IS NULL OR instr(lower(id || ' ' || name || ' ' || config), lower(?)) > 0)
                AND (? IS NULL OR created_at >= ?)
                ORDER BY created_at DESC, id DESC LIMIT ?""",  # noqa: S608
                (kind, kind, query, query, since, since, limit)).fetchall()
        return [self._decode(row) for row in rows]

    def compare(self, *identifiers):
        """Return saved summaries side by side, with no cross-period ranking."""
        if len(identifiers) < 2:
            raise ValueError("At least two experiments are required")
        with self._connect() as conn:
            conn.execute("BEGIN")
            rows = [conn.execute(f"""SELECT {_EXPERIMENT_COLUMNS}
                FROM experiments WHERE id = ?""", (identifier,)).fetchone() for identifier in identifiers]  # noqa: S608
        if any(row is None for row in rows):
            raise KeyError(identifiers[rows.index(None)])
        return {"experiments": [self._decode(row) for row in rows],
                "note": "Descriptive comparison. Check currency, benchmark, costs, dates and data provenance before interpreting differences."}

    def trials(self, identifier, *, status=None, profile=None, phase="validation", sort=None,
               limit=20, offset=0, metrics=None):
        """Inspect saved trials without recomputing or returning chart histories."""
        from portfolio_engine.strategy_lab.strategy_optimization import CONSTRAINT_METRICS, DIRECTIONS, _satisfies

        if phase not in {"research", "validation"} or status not in {None, "complete", "rejected", "failed"}:
            raise ValueError("Invalid trial phase or status")
        if type(limit) is not int or not 1 <= limit <= 1000 or type(offset) is not int or offset < 0:
            raise ValueError("Invalid trial pagination")
        metrics = ["cagr", "volatility", "max_drawdown", "sharpe"] if metrics is None else list(metrics)
        if not metrics or len(set(metrics)) != len(metrics) or set(metrics) - CONSTRAINT_METRICS:
            raise ValueError("Unknown or duplicate metrics")
        if sort is not None and sort not in DIRECTIONS:
            raise ValueError("Unknown trial sort metric")
        record = self.get(identifier)
        if record["kind"] not in {"strategy-search", "validate"}:
            raise ValueError("Trials require a saved search or validation")
        study = record["result"]["study"] if record["kind"] == "validate" else record["result"]
        profiles = study.get("profiles") or {}
        if profile is not None and profile not in profiles:
            raise ValueError(f"Unknown profile: {profile}")
        rules = profiles[profile].get("constraints", []) if profile else []
        found = []
        for trial in study["trials"]:
            if status and trial["status"] != status:
                continue
            if profile and (trial["status"] != "complete" or any(
                not _satisfies(trial.get(section) or {}, rule)
                for section in ("research", "validation") for rule in rules)):
                continue
            found.append(trial)
        if sort:
            direction = -1 if DIRECTIONS[sort] == "maximize" else 1
            def order(trial):
                value = (trial.get(phase) or {}).get(sort)
                return (value is None, 0 if value is None else direction * value, trial["id"])
            found.sort(key=order)
        items = [{"id": t["id"], "status": t["status"], "parameters": t["parameters"],
                  "research": {k: (t.get("research") or {}).get(k) for k in metrics},
                  "validation": {k: (t.get("validation") or {}).get(k) for k in metrics},
                  "error": t.get("error")} for t in found[offset:offset + limit]]
        return {"experiment_id": identifier, "versions_match": record["versions"] == _versions(),
                "total": len(found), "items": items,
                "next_offset": offset + limit if offset + limit < len(found) else None}

    def export(self, identifier, path=None):
        """Export JSON, optionally to a new file."""
        payload = _dump(self.get(identifier)) + "\n"
        if path is not None:
            with Path(path).open("x", encoding="utf-8") as handle:
                handle.write(payload)
        return payload

    def delete(self, identifier):
        """Delete a record and its result together; replays retain the original ID as lineage."""
        with self._connect() as conn:
            if not conn.execute("DELETE FROM experiments WHERE id = ?", (identifier,)).rowcount:
                raise KeyError(identifier)

    def rerun(self, identifier, *, validate_config=None):
        """Replay against current inputs and compare recorded evidence with the original."""
        original = self.get(identifier, details=False)
        kind, config = original["kind"], original["config"]
        if kind in {"strategy-search", "validate"} and original["summary"].get("final_test") is not None:
            raise ProtocolConflict("This experiment consumed a final test. Use its saved result.")
        if validate_config is not None:
            validate_config(kind, config)
        new = (self.save(kind, config, self.get(identifier)["result"], name=original["name"], parent_id=identifier)
               if kind == "strategy" else self.run(kind, config, name=original["name"], parent_id=identifier))
        old_data, new_data = original["data_fingerprints"], new["data_fingerprints"]
        return {"experiment": new, "replay": {
            "data_inputs": ("match" if old_data == new_data else "changed") if old_data and new_data else "unknown",
            "versions_match": original["versions"] == new["versions"],
            "recorded_result_matches": original["result_sha256"] == new["result_sha256"],
        }}
