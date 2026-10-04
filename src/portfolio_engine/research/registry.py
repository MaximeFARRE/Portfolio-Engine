"""Reproducible DuckDB-backed storage for research experiments and candidates."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from portfolio_engine.data.store import DataStore, get_default_datastore


@dataclass(frozen=True, slots=True)
class CandidateRecord:
    """Evaluation record of a single portfolio candidate in an experiment."""

    candidate_id: str
    experiment_id: str
    name: str
    method: str
    parameters: dict[str, Any] = field(default_factory=dict)
    train_metrics: dict[str, float] = field(default_factory=dict)
    val_metrics: dict[str, float] | None = None
    oos_metrics: dict[str, float] | None = None
    holdout_metrics: dict[str, float] | None = None
    is_pareto: bool = False
    pareto_rank: int = 1
    status: str = "QUALIFIED"  # PARETO_OPTIMAL, QUALIFIED, REJECTED, FAILED


@dataclass(frozen=True, slots=True)
class ExperimentRecord:
    """Top-level record of a research tournament run."""

    experiment_id: str
    name: str
    created_at: datetime
    universe: list[str]
    benchmark: str | None
    train_start: str
    train_end: str
    val_start: str | None = None
    val_end: str | None = None
    oos_start: str | None = None
    oos_end: str | None = None
    holdout_start: str | None = None
    holdout_end: str | None = None
    holdout_revealed: bool = False
    config: dict[str, Any] = field(default_factory=dict)
    candidates: list[CandidateRecord] = field(default_factory=list)


class ExperimentRegistry:
    """DuckDB registry for saving and retrieving research experiments."""

    def __init__(self, datastore: DataStore | None = None) -> None:
        self._store = datastore or get_default_datastore()
        self._conn = self._store._conn
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS experiments (
                experiment_id VARCHAR PRIMARY KEY,
                name VARCHAR,
                created_at TIMESTAMPTZ,
                universe VARCHAR,
                benchmark VARCHAR,
                train_start VARCHAR,
                train_end VARCHAR,
                val_start VARCHAR,
                val_end VARCHAR,
                oos_start VARCHAR,
                oos_end VARCHAR,
                holdout_start VARCHAR,
                holdout_end VARCHAR,
                holdout_revealed BOOLEAN,
                config_json VARCHAR
            );
            CREATE TABLE IF NOT EXISTS experiment_candidates (
                candidate_id VARCHAR PRIMARY KEY,
                experiment_id VARCHAR,
                name VARCHAR,
                method VARCHAR,
                params_json VARCHAR,
                train_metrics_json VARCHAR,
                val_metrics_json VARCHAR,
                oos_metrics_json VARCHAR,
                holdout_metrics_json VARCHAR,
                is_pareto BOOLEAN,
                pareto_rank INTEGER,
                status VARCHAR
            );
            """
        )

    def save_experiment(
        self,
        experiment: ExperimentRecord,
    ) -> None:
        """Persist an experiment and all its candidate records atomically."""
        self._conn.execute(
            """
            INSERT OR REPLACE INTO experiments (
                experiment_id, name, created_at, universe, benchmark,
                train_start, train_end, val_start, val_end,
                oos_start, oos_end, holdout_start, holdout_end,
                holdout_revealed, config_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                experiment.experiment_id,
                experiment.name,
                experiment.created_at,
                json.dumps(experiment.universe),
                experiment.benchmark,
                experiment.train_start,
                experiment.train_end,
                experiment.val_start,
                experiment.val_end,
                experiment.oos_start,
                experiment.oos_end,
                experiment.holdout_start,
                experiment.holdout_end,
                experiment.holdout_revealed,
                json.dumps(experiment.config),
            ],
        )

        for c in experiment.candidates:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO experiment_candidates (
                    candidate_id, experiment_id, name, method, params_json,
                    train_metrics_json, val_metrics_json, oos_metrics_json,
                    holdout_metrics_json, is_pareto, pareto_rank, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    c.candidate_id,
                    c.experiment_id,
                    c.name,
                    c.method,
                    json.dumps(c.parameters),
                    json.dumps(c.train_metrics),
                    json.dumps(c.val_metrics) if c.val_metrics is not None else None,
                    json.dumps(c.oos_metrics) if c.oos_metrics is not None else None,
                    json.dumps(c.holdout_metrics)
                    if c.holdout_metrics is not None
                    else None,
                    c.is_pareto,
                    c.pareto_rank,
                    c.status,
                ],
            )

    def get_experiment(self, experiment_id: str) -> ExperimentRecord | None:
        """Load an experiment and all candidates by experiment_id."""
        row = self._conn.execute(
            """
            SELECT experiment_id, name, created_at, universe, benchmark,
                   train_start, train_end, val_start, val_end,
                   oos_start, oos_end, holdout_start, holdout_end,
                   holdout_revealed, config_json
            FROM experiments WHERE experiment_id = ?
            """,
            [experiment_id],
        ).fetchone()

        if not row:
            return None

        (
            exp_id,
            name,
            dt,
            u_json,
            bench,
            tr_s,
            tr_e,
            v_s,
            v_e,
            oos_s,
            oos_e,
            h_s,
            h_e,
            h_rev,
            cfg_json,
        ) = row

        cand_rows = self._conn.execute(
            """
            SELECT candidate_id, experiment_id, name, method, params_json,
                   train_metrics_json, val_metrics_json, oos_metrics_json,
                   holdout_metrics_json, is_pareto, pareto_rank, status
            FROM experiment_candidates
            WHERE experiment_id = ?
            ORDER BY pareto_rank ASC, name ASC
            """,
            [experiment_id],
        ).fetchall()

        candidates: list[CandidateRecord] = []
        for cr in cand_rows:
            (
                c_id,
                _,
                c_name,
                method,
                params_str,
                tr_m_str,
                val_m_str,
                oos_m_str,
                h_m_str,
                is_p,
                p_rank,
                status,
            ) = cr
            candidates.append(
                CandidateRecord(
                    candidate_id=str(c_id),
                    experiment_id=str(experiment_id),
                    name=str(c_name),
                    method=str(method),
                    parameters=json.loads(params_str) if params_str else {},
                    train_metrics=json.loads(tr_m_str) if tr_m_str else {},
                    val_metrics=json.loads(val_m_str) if val_m_str else None,
                    oos_metrics=json.loads(oos_m_str) if oos_m_str else None,
                    holdout_metrics=json.loads(h_m_str) if h_m_str else None,
                    is_pareto=bool(is_p),
                    pareto_rank=int(p_rank),
                    status=str(status),
                )
            )

        return ExperimentRecord(
            experiment_id=str(exp_id),
            name=str(name),
            created_at=dt if isinstance(dt, datetime) else datetime.now(UTC),
            universe=json.loads(u_json) if u_json else [],
            benchmark=bench,
            train_start=str(tr_s),
            train_end=str(tr_e),
            val_start=v_s,
            val_end=v_e,
            oos_start=oos_s,
            oos_end=oos_e,
            holdout_start=h_s,
            holdout_end=h_e,
            holdout_revealed=bool(h_rev),
            config=json.loads(cfg_json) if cfg_json else {},
            candidates=candidates,
        )

    def list_experiments(self, limit: int = 50) -> list[ExperimentRecord]:
        """List summary records of recent experiments."""
        rows = self._conn.execute(
            """
            SELECT experiment_id FROM experiments ORDER BY created_at DESC LIMIT ?
            """,
            [limit],
        ).fetchall()

        experiments: list[ExperimentRecord] = []
        for (exp_id,) in rows:
            exp = self.get_experiment(str(exp_id))
            if exp is not None:
                experiments.append(exp)
        return experiments

    def reveal_holdout(
        self,
        experiment_id: str,
        holdout_metrics_by_candidate: dict[str, dict[str, float]],
    ) -> None:
        """Mark holdout as revealed and persist actual holdout metrics."""
        self._conn.execute(
            """
            UPDATE experiments SET holdout_revealed = TRUE WHERE experiment_id = ?
            """,
            [experiment_id],
        )

        for candidate_id, h_metrics in holdout_metrics_by_candidate.items():
            self._conn.execute(
                """
                UPDATE experiment_candidates
                SET holdout_metrics_json = ?
                WHERE candidate_id = ? AND experiment_id = ?
                """,
                [json.dumps(h_metrics), candidate_id, experiment_id],
            )
