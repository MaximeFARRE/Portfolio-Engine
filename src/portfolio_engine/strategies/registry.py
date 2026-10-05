"""DuckDB-backed strategy registry for persisting and loading StrategyDefinitions."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from portfolio_engine.data.store import DataStore, get_default_datastore
from portfolio_engine.strategies.definition import (
    StrategyDefinition,
    validate_strategy_definition,
)


class StrategyRegistry:
    """Persistent registry for declarative strategies in DuckDB."""

    def __init__(self, datastore: DataStore | None = None) -> None:
        self._store = datastore or get_default_datastore()
        self._conn = self._store._conn
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS strategies (
                strategy_id VARCHAR PRIMARY KEY,
                name VARCHAR,
                created_at TIMESTAMPTZ,
                universe VARCHAR,
                method VARCHAR,
                rebalance VARCHAR,
                definition_json VARCHAR
            );
            """
        )

    def _next_strategy_id(self) -> str:
        row = self._conn.execute(
            "SELECT COUNT(*) FROM strategies"
        ).fetchone()
        count = int(row[0]) if row else 0
        return f"STRAT-{count + 1:05d}"

    def save_strategy(
        self,
        definition: StrategyDefinition,
        strategy_id: str | None = None,
    ) -> str:
        """Persist a strategy definition and return its canonical strategy_id."""
        valid, errors = validate_strategy_definition(definition)
        if not valid:
            raise ValueError(f"Cannot save invalid strategy: {'; '.join(errors)}")

        strat_id = (
            strategy_id.strip().upper()
            if strategy_id
            else self._next_strategy_id()
        )
        now_ts = datetime.now(UTC)

        self._conn.execute(
            """
            INSERT OR REPLACE INTO strategies (
                strategy_id, name, created_at, universe,
                method, rebalance, definition_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                strat_id,
                definition.name,
                now_ts,
                json.dumps(definition.universe),
                definition.allocation.type,
                definition.rebalance,
                definition.model_dump_json(),
            ],
        )
        return strat_id

    def get_strategy(self, strategy_id: str) -> StrategyDefinition | None:
        """Fetch and reconstruct a StrategyDefinition by its identifier."""
        clean_id = strategy_id.strip().upper()
        row = self._conn.execute(
            "SELECT definition_json FROM strategies WHERE strategy_id = ?",
            [clean_id],
        ).fetchone()
        if not row or not row[0]:
            return None
        data = json.loads(row[0])
        return StrategyDefinition.model_validate(data)

    def list_strategies(self, limit: int = 100) -> list[dict[str, Any]]:
        """List summary records of all registered strategies."""
        rows = self._conn.execute(
            """
            SELECT strategy_id, name, created_at, universe, method, rebalance
            FROM strategies
            ORDER BY created_at DESC
            LIMIT ?
            """,
            [limit],
        ).fetchall()

        results: list[dict[str, Any]] = []
        for r in rows:
            sid, name, dt, u_json, method, reb = r
            results.append(
                {
                    "strategy_id": str(sid),
                    "name": str(name),
                    "created_at": (
                        dt.isoformat()
                        if isinstance(dt, datetime)
                        else str(dt)
                    ),
                    "universe": json.loads(u_json) if u_json else [],
                    "method": str(method),
                    "rebalance": str(reb),
                }
            )
        return results

    def delete_strategy(self, strategy_id: str) -> bool:
        """Delete strategy record by ID."""
        clean_id = strategy_id.strip().upper()
        row = self._conn.execute(
            "SELECT COUNT(*) FROM strategies WHERE strategy_id = ?",
            [clean_id],
        ).fetchone()
        exists = int(row[0]) > 0 if row else False
        if not exists:
            return False
        self._conn.execute(
            "DELETE FROM strategies WHERE strategy_id = ?", [clean_id]
        )
        return True

    def clone_strategy(
        self,
        strategy_id: str,
        new_name: str | None = None,
        overrides: dict[str, Any] | None = None,
    ) -> tuple[str, StrategyDefinition]:
        """Clone an existing strategy with optional parameter overrides."""
        existing = self.get_strategy(strategy_id)
        if not existing:
            raise KeyError(f"Strategy '{strategy_id}' not found to clone.")

        data = existing.model_dump()
        if new_name:
            data["name"] = new_name
        else:
            data["name"] = f"{existing.name} (Clone)"

        if overrides:
            for k, v in overrides.items():
                if k == "universe" and isinstance(v, list):
                    data["universe"] = v
                elif k == "rebalance" and isinstance(v, str):
                    data["rebalance"] = v
                elif k == "allocation" and isinstance(v, dict):
                    data["allocation"].update(v)
                elif k == "constraints" and isinstance(v, dict):
                    data["constraints"].update(v)
                elif k == "metadata" and isinstance(v, dict):
                    data["metadata"].update(v)

        cloned_def = StrategyDefinition.model_validate(data)
        new_id = self.save_strategy(cloned_def)
        return new_id, cloned_def
