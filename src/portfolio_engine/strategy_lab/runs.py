"""Local, immutable experiment records and replay through the existing research engines."""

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


def execute(kind, config):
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
            return {**json_ready(result), "analytics": analyze(result)}
        raise ValueError("mode must be single or historical")
    if kind == "strategy-search":
        from portfolio_engine.strategy_lab.strategy_optimization import search_strategies

        return search_strategies(**config)
    if kind == "validate":
        from portfolio_engine.strategy_lab.validation import validate_strategy

        return validate_strategy(**config)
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


def _summary(kind, result):
    if kind == "strategy":
        return {}
    if kind == "analytics":
        return {group: {name: _summary("backtest", item) for name, item in result[group].items()}
                for group in ("runs", "reference_runs")}
    if kind in {"validate", "strategy-search"}:
        study = result["study"] if kind == "validate" else result
        selected = next((trial for trial in study["trials"] if trial["id"] == study["selected"]), {})
        return {"periods": study["periods"], "objectives": study["objectives"],
                "risk_free": study["risk_free"], "annualization": study["annualization"],
                "trial_count": len(study["trials"]), "selected_parameters": selected.get("parameters"),
                "research": selected.get("research"), "validation": selected.get("validation"),
                "final_test": _summary("backtest", final) if (final := result["final_test"]) else None}
    if kind == "optimize" and "analytics" not in result:
        return {key: result[key] for key in ("weights", "expected_return", "volatility")}
    report = result.get("analytics", result)
    metadata = report.get("metadata", {})
    context = {key: metadata.get(key) for key in
               ("currency", "benchmark", "risk_free", "annualization", "index_proxy", "availability")}
    series = report.get("base_100", {})
    context["observed_range"] = [next(iter(series)), next(reversed(series))] if series else None
    nav = result.get("nav")
    return {"metrics": report.get("metrics"), "context": context,
            "nav_range": [next(iter(nav)), next(reversed(nav))] if nav else None,
            "error": report.get("error")}


class ExperimentStore:
    """One SQLite row per completed experiment, including its derived results."""

    def __init__(self, path=None):
        self.path = Path(path or os.environ.get("PORTFOLIO_ENGINE_EXPERIMENTS_DB")
                         or "~/.portfolio_engine/experiments.db").expanduser()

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
            result = execute(kind, config)
        messages = [f"{item.category.__name__}: {item.message}" for item in captured]
        return self.save(kind, config, result, name=name, parent_id=parent_id, runtime_warnings=messages)

    def get(self, identifier):
        """Read the saved result, including nested trials and time series."""
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM experiments WHERE id = ?", (identifier,)).fetchone()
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
            rows = conn.execute("""SELECT id, kind, name, created_at, parent_id, config, details
                FROM experiments WHERE (? IS NULL OR kind = ?)
                AND (? IS NULL OR instr(lower(name || ' ' || config), lower(?)) > 0)
                AND (? IS NULL OR created_at >= ?)
                ORDER BY created_at DESC, id DESC LIMIT ?""",
                (kind, kind, query, query, since, since, limit)).fetchall()
        return [self._decode(row) for row in rows]

    def compare(self, *identifiers):
        """Return saved summaries side by side, with no cross-period ranking."""
        if len(identifiers) < 2:
            raise ValueError("At least two experiments are required")
        with self._connect() as conn:
            conn.execute("BEGIN")
            rows = [conn.execute("""SELECT id, kind, name, created_at, parent_id, config, details
                FROM experiments WHERE id = ?""", (identifier,)).fetchone() for identifier in identifiers]
        if any(row is None for row in rows):
            raise KeyError(identifiers[rows.index(None)])
        return {"experiments": [self._decode(row) for row in rows],
                "note": "Descriptive comparison. Check currency, benchmark, costs, dates and data provenance before interpreting differences."}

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

    def rerun(self, identifier):
        """Replay against current inputs and compare recorded evidence with the original."""
        original = self.get(identifier)
        kind, config = original["kind"], original["config"]
        new = self.run(kind, config, name=original["name"], parent_id=identifier)
        old_data, new_data = original["data_fingerprints"], new["data_fingerprints"]
        return {"experiment": new, "replay": {
            "data_inputs": ("match" if old_data == new_data else "changed") if old_data and new_data else "unknown",
            "versions_match": original["versions"] == new["versions"],
            "recorded_result_matches": original["result_sha256"] == new["result_sha256"],
        }}
