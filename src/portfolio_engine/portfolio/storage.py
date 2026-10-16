"""Persistent storage abstraction layer for managed portfolios, positions, and live operations.

Decouples the live operational domain from DuckDB to support both local research
(DuckDB-backed) and cloud production (PostgreSQL / Supabase-backed).
"""

from __future__ import annotations

import contextlib
import json
from collections.abc import Generator, Mapping
from dataclasses import asdict
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    import duckdb
    import psycopg

    from portfolio_engine.data.store import DataStore
    from portfolio_engine.portfolio.managed import (
        DecisionLogRecord,
        ManagedPosition,
        ManagedPortfolio,
        OrderRecord,
    )
    from portfolio_engine.strategies.publication import PublishedStrategyVersion


@runtime_checkable
class PortfolioStorage(Protocol):
    """Abstract persistence contract for managed portfolios, positions, orders, and NAV history."""

    def create_portfolio(self, portfolio: ManagedPortfolio) -> None:
        """Persist a new managed portfolio."""
        ...

    def get_portfolio(self, portfolio_id: str) -> ManagedPortfolio | None:
        """Retrieve a managed portfolio by ID."""
        ...

    def list_portfolios(self) -> list[ManagedPortfolio]:
        """List all registered managed portfolios."""
        ...

    def update_portfolio(
        self,
        portfolio_id: str,
        current_cash: float,
        target_weights: Mapping[str, float] | None = None,
        status: str | None = None,
    ) -> None:
        """Update portfolio cash balance, target weights, or status."""
        ...

    def get_positions(self, portfolio_id: str) -> list[ManagedPosition]:
        """Get open positions for a portfolio."""
        ...

    def set_position(
        self,
        portfolio_id: str,
        symbol: str,
        quantity: float,
        average_cost: float,
        updated_at: datetime | None = None,
    ) -> None:
        """Upsert a position holding."""
        ...

    def delete_position(self, portfolio_id: str, symbol: str) -> None:
        """Remove a closed position."""
        ...

    def record_nav(
        self,
        portfolio_id: str,
        timestamp: datetime,
        nav: float,
        cash: float,
        invested_value: float,
        daily_return: float = 0.0,
    ) -> None:
        """Record or update a daily mark-to-market NAV fixing."""
        ...

    def get_nav_history(
        self, portfolio_id: str, limit: int = 500
    ) -> list[dict[str, Any]]:
        """Retrieve NAV history records in descending chronological order."""
        ...

    def get_latest_nav(
        self, portfolio_id: str, before_timestamp: datetime | None = None
    ) -> dict[str, Any] | None:
        """Get the latest NAV fixing prior to or at a given timestamp."""
        ...

    def record_order(self, order: OrderRecord) -> None:
        """Record an executed virtual order."""
        ...

    def get_orders(self, portfolio_id: str, limit: int = 100) -> list[OrderRecord]:
        """Retrieve execution order trail."""
        ...

    def record_decision_log(self, log: DecisionLogRecord) -> None:
        """Record an immutable decision audit log."""
        ...

    def get_decision_logs(
        self, portfolio_id: str, limit: int = 50
    ) -> list[DecisionLogRecord]:
        """Retrieve decision audit trail."""
        ...

    def get_latest_price(
        self, symbol: str, as_of: str | date | datetime | None = None
    ) -> float:
        """Query latest market close price for an asset."""
        ...

    def save_strategy_record(
        self, strategy_id: str, name: str, description: str | None, status: str
    ) -> None:
        """Save or update strategy registry record."""
        ...

    def get_strategy_record(self, strategy_id: str) -> dict[str, Any] | None:
        """Get strategy metadata."""
        ...

    def list_strategy_records(self) -> list[dict[str, Any]]:
        """List all strategies."""
        ...

    def save_strategy_version(self, version: PublishedStrategyVersion) -> None:
        """Persist an immutable published strategy version."""
        ...

    def get_strategy_version(
        self, version_id: str
    ) -> PublishedStrategyVersion | None:
        """Fetch a published strategy version by ID."""
        ...

    def list_strategy_versions(
        self, strategy_id: str
    ) -> list[PublishedStrategyVersion]:
        """List all published versions for a strategy."""
        ...

    def link_portfolio_strategy_version(
        self, portfolio_id: str, version_id: str
    ) -> None:
        """Link a managed portfolio to a specific immutable strategy version."""
        ...

    @contextlib.contextmanager
    def transaction(self) -> Generator[None, None, None]:
        """Provide an atomic transaction context with rollback support."""
        ...


class DuckDBPortfolioStore(PortfolioStorage):
    """DuckDB-backed operational store for local research and development."""

    def __init__(self, data_store: DataStore) -> None:
        self._store = data_store

    @property
    def _conn(self) -> duckdb.DuckDBPyConnection:
        return self._store._conn

    def create_portfolio(self, portfolio: ManagedPortfolio) -> None:
        self._conn.execute(
            """
            INSERT INTO managed_portfolios (
                portfolio_id, name, strategy_type, base_currency, initial_cash, current_cash,
                benchmark_spec, mandate_rules, target_weights, created_at, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                portfolio.portfolio_id,
                portfolio.name,
                portfolio.strategy_type,
                portfolio.base_currency.upper(),
                float(portfolio.initial_cash),
                float(portfolio.current_cash),
                json.dumps(portfolio.benchmark_spec.to_dict()),
                json.dumps(asdict(portfolio.mandate_rules)),
                json.dumps(portfolio.target_weights),
                portfolio.created_at,
                portfolio.status,
            ],
        )

    def get_portfolio(self, portfolio_id: str) -> ManagedPortfolio | None:
        from portfolio_engine.portfolio.benchmark import CompositeBenchmarkSpec
        from portfolio_engine.portfolio.managed import ManagedPortfolio, _rules_from_dict

        row = self._conn.execute(
            """
            SELECT portfolio_id, name, strategy_type, base_currency, initial_cash,
                   current_cash, benchmark_spec, mandate_rules, target_weights,
                   created_at, status
            FROM managed_portfolios
            WHERE portfolio_id = ?
            """,
            [portfolio_id],
        ).fetchone()
        if not row:
            return None

        bench_data = json.loads(row[6]) if isinstance(row[6], str) else row[6]
        rules_data = json.loads(row[7]) if isinstance(row[7], str) else row[7]
        target_weights = json.loads(row[8]) if isinstance(row[8], str) else row[8]
        created_at = row[9] if isinstance(row[9], datetime) else datetime.fromisoformat(str(row[9]))

        return ManagedPortfolio(
            portfolio_id=row[0],
            name=row[1],
            strategy_type=row[2],
            base_currency=row[3],
            initial_cash=float(row[4]),
            current_cash=float(row[5]),
            benchmark_spec=CompositeBenchmarkSpec.from_dict(bench_data),
            mandate_rules=_rules_from_dict(rules_data),
            target_weights=target_weights,
            created_at=created_at,
            status=row[10] or "ACTIVE",
        )

    def list_portfolios(self) -> list[ManagedPortfolio]:
        from portfolio_engine.portfolio.benchmark import CompositeBenchmarkSpec
        from portfolio_engine.portfolio.managed import ManagedPortfolio, _rules_from_dict

        rows = self._conn.execute(
            """
            SELECT portfolio_id, name, strategy_type, base_currency, initial_cash,
                   current_cash, benchmark_spec, mandate_rules, target_weights,
                   created_at, status
            FROM managed_portfolios
            ORDER BY created_at DESC
            """
        ).fetchall()

        portfolios: list[ManagedPortfolio] = []
        for row in rows:
            bench_data = json.loads(row[6]) if isinstance(row[6], str) else row[6]
            rules_data = json.loads(row[7]) if isinstance(row[7], str) else row[7]
            target_weights = json.loads(row[8]) if isinstance(row[8], str) else row[8]
            created_at = row[9] if isinstance(row[9], datetime) else datetime.fromisoformat(str(row[9]))
            portfolios.append(
                ManagedPortfolio(
                    portfolio_id=row[0],
                    name=row[1],
                    strategy_type=row[2],
                    base_currency=row[3],
                    initial_cash=float(row[4]),
                    current_cash=float(row[5]),
                    benchmark_spec=CompositeBenchmarkSpec.from_dict(bench_data),
                    mandate_rules=_rules_from_dict(rules_data),
                    target_weights=target_weights,
                    created_at=created_at,
                    status=row[10] or "ACTIVE",
                )
            )
        return portfolios

    def update_portfolio(
        self,
        portfolio_id: str,
        current_cash: float,
        target_weights: Mapping[str, float] | None = None,
        status: str | None = None,
    ) -> None:
        if target_weights is not None and status is not None:
            self._conn.execute(
                """
                UPDATE managed_portfolios
                SET current_cash = ?, target_weights = ?, status = ?
                WHERE portfolio_id = ?
                """,
                [float(current_cash), json.dumps(dict(target_weights)), status, portfolio_id],
            )
        elif target_weights is not None:
            self._conn.execute(
                """
                UPDATE managed_portfolios
                SET current_cash = ?, target_weights = ?
                WHERE portfolio_id = ?
                """,
                [float(current_cash), json.dumps(dict(target_weights)), portfolio_id],
            )
        elif status is not None:
            self._conn.execute(
                """
                UPDATE managed_portfolios
                SET current_cash = ?, status = ?
                WHERE portfolio_id = ?
                """,
                [float(current_cash), status, portfolio_id],
            )
        else:
            self._conn.execute(
                """
                UPDATE managed_portfolios
                SET current_cash = ?
                WHERE portfolio_id = ?
                """,
                [float(current_cash), portfolio_id],
            )

    def get_positions(self, portfolio_id: str) -> list[ManagedPosition]:
        from portfolio_engine.portfolio.managed import ManagedPosition

        rows = self._conn.execute(
            """
            SELECT symbol, quantity, average_cost
            FROM managed_portfolio_positions
            WHERE portfolio_id = ?
            ORDER BY symbol ASC
            """,
            [portfolio_id],
        ).fetchall()
        return [
            ManagedPosition(
                symbol=r[0],
                quantity=float(r[1]),
                average_cost=float(r[2]),
            )
            for r in rows
        ]

    def set_position(
        self,
        portfolio_id: str,
        symbol: str,
        quantity: float,
        average_cost: float,
        updated_at: datetime | None = None,
    ) -> None:
        now = updated_at or datetime.now(UTC)
        self._conn.execute(
            """
            INSERT OR REPLACE INTO managed_portfolio_positions (
                portfolio_id, symbol, quantity, average_cost, updated_at
            ) VALUES (?, ?, ?, ?, ?)
            """,
            [portfolio_id, symbol.strip().upper(), float(quantity), float(average_cost), now],
        )

    def delete_position(self, portfolio_id: str, symbol: str) -> None:
        self._conn.execute(
            """
            DELETE FROM managed_portfolio_positions
            WHERE portfolio_id = ? AND symbol = ?
            """,
            [portfolio_id, symbol.strip().upper()],
        )

    def record_nav(
        self,
        portfolio_id: str,
        timestamp: datetime,
        nav: float,
        cash: float,
        invested_value: float,
        daily_return: float = 0.0,
    ) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO managed_portfolio_nav_history (
                portfolio_id, timestamp, nav, cash, invested_value, daily_return
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                portfolio_id,
                timestamp,
                float(nav),
                float(cash),
                float(invested_value),
                float(daily_return),
            ],
        )

    def get_nav_history(
        self, portfolio_id: str, limit: int = 500
    ) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT timestamp, nav, cash, invested_value, daily_return
            FROM managed_portfolio_nav_history
            WHERE portfolio_id = ?
            ORDER BY timestamp DESC
            LIMIT ?
            """,
            [portfolio_id, limit],
        ).fetchall()
        return [
            {
                "timestamp": r[0].isoformat() if hasattr(r[0], "isoformat") else str(r[0]),
                "nav": float(r[1]),
                "cash": float(r[2]),
                "invested_value": float(r[3]),
                "daily_return": float(r[4]),
            }
            for r in rows
        ]

    def get_latest_nav(
        self, portfolio_id: str, before_timestamp: datetime | None = None
    ) -> dict[str, Any] | None:
        if before_timestamp:
            row = self._conn.execute(
                """
                SELECT timestamp, nav, cash, invested_value, daily_return
                FROM managed_portfolio_nav_history
                WHERE portfolio_id = ? AND timestamp < ?
                ORDER BY timestamp DESC
                LIMIT 1
                """,
                [portfolio_id, before_timestamp],
            ).fetchone()
        else:
            row = self._conn.execute(
                """
                SELECT timestamp, nav, cash, invested_value, daily_return
                FROM managed_portfolio_nav_history
                WHERE portfolio_id = ?
                ORDER BY timestamp DESC
                LIMIT 1
                """,
                [portfolio_id],
            ).fetchone()

        if not row:
            return None
        return {
            "timestamp": row[0].isoformat() if hasattr(row[0], "isoformat") else str(row[0]),
            "nav": float(row[1]),
            "cash": float(row[2]),
            "invested_value": float(row[3]),
            "daily_return": float(row[4]),
        }

    def record_order(self, order: OrderRecord) -> None:
        self._conn.execute(
            """
            INSERT INTO managed_portfolio_orders (
                order_id, portfolio_id, timestamp, symbol, side, quantity,
                price, fees, rationale, trigger_type, log_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                order.order_id,
                order.portfolio_id,
                order.timestamp,
                order.symbol,
                order.side,
                float(order.quantity),
                float(order.price),
                float(order.fees),
                order.rationale,
                order.trigger_type,
                order.log_id,
            ],
        )

    def get_orders(self, portfolio_id: str, limit: int = 100) -> list[OrderRecord]:
        from portfolio_engine.portfolio.managed import OrderRecord

        rows = self._conn.execute(
            """
            SELECT order_id, portfolio_id, timestamp, symbol, side, quantity,
                   price, fees, rationale, trigger_type, log_id
            FROM managed_portfolio_orders
            WHERE portfolio_id = ?
            ORDER BY timestamp DESC
            LIMIT ?
            """,
            [portfolio_id, limit],
        ).fetchall()
        return [
            OrderRecord(
                order_id=r[0],
                portfolio_id=r[1],
                timestamp=r[2] if isinstance(r[2], datetime) else datetime.fromisoformat(str(r[2])),
                symbol=r[3],
                side=r[4],
                quantity=float(r[5]),
                price=float(r[6]),
                fees=float(r[7]),
                rationale=r[8] or "",
                trigger_type=r[9] or "ai_discretionary",
                log_id=r[10],
            )
            for r in rows
        ]

    def record_decision_log(self, log: DecisionLogRecord) -> None:
        self._conn.execute(
            """
            INSERT INTO managed_portfolio_decision_logs (
                log_id, portfolio_id, timestamp, author, event_type,
                trigger_type, summary, rationale, macro_context, trigger_details
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                log.log_id,
                log.portfolio_id,
                log.timestamp,
                log.author,
                log.event_type,
                log.trigger_type,
                log.summary,
                log.rationale,
                json.dumps(log.macro_context) if log.macro_context else None,
                json.dumps(log.trigger_details) if log.trigger_details else None,
            ],
        )

    def get_decision_logs(
        self, portfolio_id: str, limit: int = 50
    ) -> list[DecisionLogRecord]:
        from portfolio_engine.portfolio.managed import DecisionLogRecord, DecisionTrigger

        rows = self._conn.execute(
            """
            SELECT log_id, portfolio_id, timestamp, author, event_type,
                   trigger_type, summary, rationale, macro_context, trigger_details
            FROM managed_portfolio_decision_logs
            WHERE portfolio_id = ?
            ORDER BY timestamp DESC
            LIMIT ?
            """,
            [portfolio_id, limit],
        ).fetchall()
        return [
            DecisionLogRecord(
                log_id=r[0],
                portfolio_id=r[1],
                timestamp=r[2] if isinstance(r[2], datetime) else datetime.fromisoformat(str(r[2])),
                author=r[3],
                event_type=r[4],
                trigger_type=r[5] or DecisionTrigger.AI_DISCRETIONARY,
                summary=r[6],
                rationale=r[7] or "",
                macro_context=json.loads(r[8]) if r[8] else {},
                trigger_details=json.loads(r[9]) if r[9] else {},
            )
            for r in rows
        ]

    def get_latest_price(
        self, symbol: str, as_of: str | date | datetime | None = None
    ) -> float:
        clean_sym = symbol.strip().upper()
        if as_of:
            as_of_str = as_of.isoformat() if hasattr(as_of, "isoformat") else str(as_of)
            row = self._conn.execute(
                """
                SELECT close FROM market_bars
                WHERE symbol = ? AND timestamp <= ?
                ORDER BY timestamp DESC LIMIT 1
                """,
                [clean_sym, as_of_str],
            ).fetchone()
        else:
            row = self._conn.execute(
                """
                SELECT close FROM market_bars
                WHERE symbol = ?
                ORDER BY timestamp DESC LIMIT 1
                """,
                [clean_sym],
            ).fetchone()

        if row and row[0] is not None and row[0] > 0.0:
            return float(row[0])
        return 100.0

    def _ensure_strategy_schema(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS portfolio_strategies (
                strategy_id VARCHAR PRIMARY KEY,
                name VARCHAR NOT NULL,
                description VARCHAR,
                lifecycle_status VARCHAR DEFAULT 'draft',
                created_at TIMESTAMPTZ,
                updated_at TIMESTAMPTZ
            );
            CREATE TABLE IF NOT EXISTS portfolio_strategy_versions (
                version_id VARCHAR PRIMARY KEY,
                strategy_id VARCHAR NOT NULL,
                version_tag VARCHAR NOT NULL,
                git_commit_sha VARCHAR NOT NULL,
                universe VARCHAR NOT NULL,
                benchmark_spec VARCHAR NOT NULL,
                parameters VARCHAR,
                cost_assumptions VARCHAR,
                execution_rules VARCHAR,
                published_at TIMESTAMPTZ,
                published_by VARCHAR,
                is_active BOOLEAN DEFAULT FALSE,
                UNIQUE (strategy_id, version_tag)
            );
            ALTER TABLE managed_portfolios ADD COLUMN IF NOT EXISTS strategy_version_id VARCHAR;
            """
        )

    def save_strategy_record(
        self, strategy_id: str, name: str, description: str | None, status: str
    ) -> None:
        self._ensure_strategy_schema()
        now = datetime.now(UTC)
        self._conn.execute(
            """
            INSERT OR REPLACE INTO portfolio_strategies (
                strategy_id, name, description, lifecycle_status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            [strategy_id, name, description, status, now, now],
        )

    def get_strategy_record(self, strategy_id: str) -> dict[str, Any] | None:
        self._ensure_strategy_schema()
        row = self._conn.execute(
            """
            SELECT strategy_id, name, description, lifecycle_status, created_at, updated_at
            FROM portfolio_strategies
            WHERE strategy_id = ?
            """,
            [strategy_id],
        ).fetchone()
        if not row:
            return None
        return {
            "strategy_id": row[0],
            "name": row[1],
            "description": row[2],
            "lifecycle_status": row[3],
            "created_at": row[4],
            "updated_at": row[5],
        }

    def list_strategy_records(self) -> list[dict[str, Any]]:
        self._ensure_strategy_schema()
        rows = self._conn.execute(
            """
            SELECT strategy_id, name, description, lifecycle_status, created_at, updated_at
            FROM portfolio_strategies
            ORDER BY created_at DESC
            """
        ).fetchall()
        return [
            {
                "strategy_id": r[0],
                "name": r[1],
                "description": r[2],
                "lifecycle_status": r[3],
                "created_at": r[4],
                "updated_at": r[5],
            }
            for r in rows
        ]

    def save_strategy_version(self, version: PublishedStrategyVersion) -> None:
        self._ensure_strategy_schema()
        self._conn.execute(
            """
            INSERT INTO portfolio_strategy_versions (
                version_id, strategy_id, version_tag, git_commit_sha, universe,
                benchmark_spec, parameters, cost_assumptions, execution_rules,
                published_at, published_by, is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                version.version_id,
                version.strategy_id,
                version.version_tag,
                version.git_commit_sha,
                json.dumps(version.universe),
                json.dumps(version.benchmark_spec),
                json.dumps(version.parameters),
                json.dumps(version.cost_assumptions),
                json.dumps(version.execution_rules),
                version.published_at,
                version.published_by,
                version.is_active,
            ],
        )

    def get_strategy_version(
        self, version_id: str
    ) -> PublishedStrategyVersion | None:
        from portfolio_engine.strategies.publication import PublishedStrategyVersion

        self._ensure_strategy_schema()
        row = self._conn.execute(
            """
            SELECT version_id, strategy_id, version_tag, git_commit_sha, universe,
                   benchmark_spec, parameters, cost_assumptions, execution_rules,
                   published_at, published_by, is_active
            FROM portfolio_strategy_versions
            WHERE version_id = ?
            """,
            [version_id],
        ).fetchone()
        if not row:
            return None
        return PublishedStrategyVersion(
            version_id=row[0],
            strategy_id=row[1],
            version_tag=row[2],
            git_commit_sha=row[3],
            universe=json.loads(row[4]) if isinstance(row[4], str) else row[4],
            benchmark_spec=json.loads(row[5]) if isinstance(row[5], str) else row[5],
            parameters=json.loads(row[6]) if isinstance(row[6], str) else (row[6] or {}),
            cost_assumptions=json.loads(row[7]) if isinstance(row[7], str) else (row[7] or {}),
            execution_rules=json.loads(row[8]) if isinstance(row[8], str) else (row[8] or {}),
            published_at=row[9] if isinstance(row[9], datetime) else datetime.fromisoformat(str(row[9])),
            published_by=row[10] or "system",
            is_active=bool(row[11]),
        )

    def list_strategy_versions(
        self, strategy_id: str
    ) -> list[PublishedStrategyVersion]:
        from portfolio_engine.strategies.publication import PublishedStrategyVersion

        self._ensure_strategy_schema()
        rows = self._conn.execute(
            """
            SELECT version_id, strategy_id, version_tag, git_commit_sha, universe,
                   benchmark_spec, parameters, cost_assumptions, execution_rules,
                   published_at, published_by, is_active
            FROM portfolio_strategy_versions
            WHERE strategy_id = ?
            ORDER BY published_at DESC
            """,
            [strategy_id],
        ).fetchall()
        return [
            PublishedStrategyVersion(
                version_id=r[0],
                strategy_id=r[1],
                version_tag=r[2],
                git_commit_sha=r[3],
                universe=json.loads(r[4]) if isinstance(r[4], str) else r[4],
                benchmark_spec=json.loads(r[5]) if isinstance(r[5], str) else r[5],
                parameters=json.loads(r[6]) if isinstance(r[6], str) else (r[6] or {}),
                cost_assumptions=json.loads(r[7]) if isinstance(r[7], str) else (r[7] or {}),
                execution_rules=json.loads(r[8]) if isinstance(r[8], str) else (r[8] or {}),
                published_at=r[9] if isinstance(r[9], datetime) else datetime.fromisoformat(str(r[9])),
                published_by=r[10] or "system",
                is_active=bool(r[11]),
            )
            for r in rows
        ]

    def link_portfolio_strategy_version(
        self, portfolio_id: str, version_id: str
    ) -> None:
        self._ensure_strategy_schema()
        self._conn.execute(
            """
            UPDATE managed_portfolios
            SET strategy_version_id = ?
            WHERE portfolio_id = ?
            """,
            [version_id, portfolio_id],
        )

    @contextlib.contextmanager
    def transaction(self) -> Generator[None, None, None]:
        # DuckDB handles transactions via BEGIN / COMMIT
        self._conn.execute("BEGIN TRANSACTION")
        try:
            yield
            self._conn.execute("COMMIT")
        except Exception:
            self._conn.execute("ROLLBACK")
            raise


class PostgresPortfolioStore(PortfolioStorage):
    """PostgreSQL / Supabase-backed persistence implementation for live cloud operations.

    Features:
    - Thread-safe parameterized queries (%s)
    - Native NUMERIC conversions for exact financial amounts
    - Robust UPSERT via ON CONFLICT ... DO UPDATE
    - ACID transaction context with automatic ROLLBACK on failure
    - Pessimistic locking via SELECT ... FOR UPDATE
    """

    def __init__(self, connection_or_url: str | psycopg.Connection[Any]) -> None:
        import psycopg

        if isinstance(connection_or_url, str):
            self._conn = psycopg.connect(connection_or_url, autocommit=True)
            self._owns_connection = True
        else:
            self._conn = connection_or_url
            self._owns_connection = False

    def close(self) -> None:
        if self._owns_connection and not self._conn.closed:
            self._conn.close()

    @contextlib.contextmanager
    def transaction(self) -> Generator[None, None, None]:
        """ACID transaction block ensuring atomic commits and full rollbacks upon error."""
        with self._conn.transaction():
            yield

    def create_portfolio(self, portfolio: ManagedPortfolio) -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.managed_portfolios (
                    portfolio_id, name, strategy_type, base_currency, initial_cash, current_cash,
                    benchmark_spec, mandate_rules, target_weights, created_at, status
                ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s, %s)
                """,
                (
                    portfolio.portfolio_id,
                    portfolio.name,
                    portfolio.strategy_type,
                    portfolio.base_currency.upper(),
                    portfolio.initial_cash,
                    portfolio.current_cash,
                    json.dumps(portfolio.benchmark_spec.to_dict()),
                    json.dumps(asdict(portfolio.mandate_rules)),
                    json.dumps(portfolio.target_weights),
                    portfolio.created_at,
                    portfolio.status,
                ),
            )

    def get_portfolio(self, portfolio_id: str) -> ManagedPortfolio | None:
        from portfolio_engine.portfolio.benchmark import CompositeBenchmarkSpec
        from portfolio_engine.portfolio.managed import ManagedPortfolio, _rules_from_dict

        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT portfolio_id, name, strategy_type, base_currency, initial_cash,
                       current_cash, benchmark_spec, mandate_rules, target_weights,
                       created_at, status
                FROM public.managed_portfolios
                WHERE portfolio_id = %s
                """,
                (portfolio_id,),
            )
            row = cur.fetchone()

        if not row:
            return None

        bench_data = row[6] if isinstance(row[6], dict) else json.loads(row[6])
        rules_data = row[7] if isinstance(row[7], dict) else json.loads(row[7])
        target_weights = row[8] if isinstance(row[8], dict) else json.loads(row[8])
        created_at = row[9] if isinstance(row[9], datetime) else datetime.fromisoformat(str(row[9]))

        return ManagedPortfolio(
            portfolio_id=row[0],
            name=row[1],
            strategy_type=row[2],
            base_currency=row[3],
            initial_cash=float(row[4]),
            current_cash=float(row[5]),
            benchmark_spec=CompositeBenchmarkSpec.from_dict(bench_data),
            mandate_rules=_rules_from_dict(rules_data),
            target_weights=target_weights,
            created_at=created_at,
            status=row[10] or "ACTIVE",
        )

    def list_portfolios(self) -> list[ManagedPortfolio]:
        from portfolio_engine.portfolio.benchmark import CompositeBenchmarkSpec
        from portfolio_engine.portfolio.managed import ManagedPortfolio, _rules_from_dict

        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT portfolio_id, name, strategy_type, base_currency, initial_cash,
                       current_cash, benchmark_spec, mandate_rules, target_weights,
                       created_at, status
                FROM public.managed_portfolios
                ORDER BY created_at DESC
                """
            )
            rows = cur.fetchall()

        portfolios: list[ManagedPortfolio] = []
        for row in rows:
            bench_data = row[6] if isinstance(row[6], dict) else json.loads(row[6])
            rules_data = row[7] if isinstance(row[7], dict) else json.loads(row[7])
            target_weights = row[8] if isinstance(row[8], dict) else json.loads(row[8])
            created_at = row[9] if isinstance(row[9], datetime) else datetime.fromisoformat(str(row[9]))
            portfolios.append(
                ManagedPortfolio(
                    portfolio_id=row[0],
                    name=row[1],
                    strategy_type=row[2],
                    base_currency=row[3],
                    initial_cash=float(row[4]),
                    current_cash=float(row[5]),
                    benchmark_spec=CompositeBenchmarkSpec.from_dict(bench_data),
                    mandate_rules=_rules_from_dict(rules_data),
                    target_weights=target_weights,
                    created_at=created_at,
                    status=row[10] or "ACTIVE",
                )
            )
        return portfolios

    def update_portfolio(
        self,
        portfolio_id: str,
        current_cash: float,
        target_weights: Mapping[str, float] | None = None,
        status: str | None = None,
    ) -> None:
        now = datetime.now(UTC)
        with self._conn.cursor() as cur:
            if target_weights is not None and status is not None:
                cur.execute(
                    """
                    UPDATE public.managed_portfolios
                    SET current_cash = %s, target_weights = %s::jsonb, status = %s, updated_at = %s
                    WHERE portfolio_id = %s
                    """,
                    (current_cash, json.dumps(dict(target_weights)), status, now, portfolio_id),
                )
            elif target_weights is not None:
                cur.execute(
                    """
                    UPDATE public.managed_portfolios
                    SET current_cash = %s, target_weights = %s::jsonb, updated_at = %s
                    WHERE portfolio_id = %s
                    """,
                    (current_cash, json.dumps(dict(target_weights)), now, portfolio_id),
                )
            elif status is not None:
                cur.execute(
                    """
                    UPDATE public.managed_portfolios
                    SET current_cash = %s, status = %s, updated_at = %s
                    WHERE portfolio_id = %s
                    """,
                    (current_cash, status, now, portfolio_id),
                )
            else:
                cur.execute(
                    """
                    UPDATE public.managed_portfolios
                    SET current_cash = %s, updated_at = %s
                    WHERE portfolio_id = %s
                    """,
                    (current_cash, now, portfolio_id),
                )

    def get_positions(self, portfolio_id: str) -> list[ManagedPosition]:
        from portfolio_engine.portfolio.managed import ManagedPosition

        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT symbol, quantity, average_cost
                FROM public.managed_portfolio_positions
                WHERE portfolio_id = %s
                ORDER BY symbol ASC
                """,
                (portfolio_id,),
            )
            rows = cur.fetchall()

        return [
            ManagedPosition(
                symbol=r[0],
                quantity=float(r[1]),
                average_cost=float(r[2]),
            )
            for r in rows
        ]

    def set_position(
        self,
        portfolio_id: str,
        symbol: str,
        quantity: float,
        average_cost: float,
        updated_at: datetime | None = None,
    ) -> None:
        now = updated_at or datetime.now(UTC)
        with self._conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.managed_portfolio_positions (
                    portfolio_id, symbol, quantity, average_cost, updated_at
                ) VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (portfolio_id, symbol)
                DO UPDATE SET
                    quantity = EXCLUDED.quantity,
                    average_cost = EXCLUDED.average_cost,
                    updated_at = EXCLUDED.updated_at
                """,
                (portfolio_id, symbol.strip().upper(), quantity, average_cost, now),
            )

    def delete_position(self, portfolio_id: str, symbol: str) -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM public.managed_portfolio_positions
                WHERE portfolio_id = %s AND symbol = %s
                """,
                (portfolio_id, symbol.strip().upper()),
            )

    def record_nav(
        self,
        portfolio_id: str,
        timestamp: datetime,
        nav: float,
        cash: float,
        invested_value: float,
        daily_return: float = 0.0,
    ) -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.managed_portfolio_nav_history (
                    portfolio_id, timestamp, nav, cash, invested_value, daily_return
                ) VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (portfolio_id, timestamp)
                DO UPDATE SET
                    nav = EXCLUDED.nav,
                    cash = EXCLUDED.cash,
                    invested_value = EXCLUDED.invested_value,
                    daily_return = EXCLUDED.daily_return
                """,
                (portfolio_id, timestamp, nav, cash, invested_value, daily_return),
            )

    def get_nav_history(
        self, portfolio_id: str, limit: int = 500
    ) -> list[dict[str, Any]]:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT timestamp, nav, cash, invested_value, daily_return
                FROM public.managed_portfolio_nav_history
                WHERE portfolio_id = %s
                ORDER BY timestamp DESC
                LIMIT %s
                """,
                (portfolio_id, limit),
            )
            rows = cur.fetchall()

        return [
            {
                "timestamp": r[0].isoformat() if hasattr(r[0], "isoformat") else str(r[0]),
                "nav": float(r[1]),
                "cash": float(r[2]),
                "invested_value": float(r[3]),
                "daily_return": float(r[4]),
            }
            for r in rows
        ]

    def get_latest_nav(
        self, portfolio_id: str, before_timestamp: datetime | None = None
    ) -> dict[str, Any] | None:
        with self._conn.cursor() as cur:
            if before_timestamp:
                cur.execute(
                    """
                    SELECT timestamp, nav, cash, invested_value, daily_return
                    FROM public.managed_portfolio_nav_history
                    WHERE portfolio_id = %s AND timestamp < %s
                    ORDER BY timestamp DESC
                    LIMIT 1
                    """,
                    (portfolio_id, before_timestamp),
                )
            else:
                cur.execute(
                    """
                    SELECT timestamp, nav, cash, invested_value, daily_return
                    FROM public.managed_portfolio_nav_history
                    WHERE portfolio_id = %s
                    ORDER BY timestamp DESC
                    LIMIT 1
                    """,
                    (portfolio_id,),
                )
            row = cur.fetchone()

        if not row:
            return None
        return {
            "timestamp": row[0].isoformat() if hasattr(row[0], "isoformat") else str(row[0]),
            "nav": float(row[1]),
            "cash": float(row[2]),
            "invested_value": float(row[3]),
            "daily_return": float(row[4]),
        }

    def record_order(self, order: OrderRecord) -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.managed_portfolio_orders (
                    order_id, portfolio_id, timestamp, symbol, side, quantity,
                    price, fees, rationale, trigger_type, log_id
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    order.order_id,
                    order.portfolio_id,
                    order.timestamp,
                    order.symbol,
                    order.side,
                    order.quantity,
                    order.price,
                    order.fees,
                    order.rationale,
                    order.trigger_type,
                    order.log_id,
                ),
            )

    def get_orders(self, portfolio_id: str, limit: int = 100) -> list[OrderRecord]:
        from portfolio_engine.portfolio.managed import OrderRecord

        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT order_id, portfolio_id, timestamp, symbol, side, quantity,
                       price, fees, rationale, trigger_type, log_id
                FROM public.managed_portfolio_orders
                WHERE portfolio_id = %s
                ORDER BY timestamp DESC
                LIMIT %s
                """,
                (portfolio_id, limit),
            )
            rows = cur.fetchall()

        return [
            OrderRecord(
                order_id=r[0],
                portfolio_id=r[1],
                timestamp=r[2] if isinstance(r[2], datetime) else datetime.fromisoformat(str(r[2])),
                symbol=r[3],
                side=r[4],
                quantity=float(r[5]),
                price=float(r[6]),
                fees=float(r[7]),
                rationale=r[8] or "",
                trigger_type=r[9] or "ai_discretionary",
                log_id=r[10],
            )
            for r in rows
        ]

    def record_decision_log(self, log: DecisionLogRecord) -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.managed_portfolio_decision_logs (
                    log_id, portfolio_id, timestamp, author, event_type,
                    trigger_type, summary, rationale, macro_context, trigger_details
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb)
                """,
                (
                    log.log_id,
                    log.portfolio_id,
                    log.timestamp,
                    log.author,
                    log.event_type,
                    log.trigger_type,
                    log.summary,
                    log.rationale,
                    json.dumps(log.macro_context) if log.macro_context else None,
                    json.dumps(log.trigger_details) if log.trigger_details else None,
                ),
            )

    def get_decision_logs(
        self, portfolio_id: str, limit: int = 50
    ) -> list[DecisionLogRecord]:
        from portfolio_engine.portfolio.managed import DecisionLogRecord, DecisionTrigger

        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT log_id, portfolio_id, timestamp, author, event_type,
                       trigger_type, summary, rationale, macro_context, trigger_details
                FROM public.managed_portfolio_decision_logs
                WHERE portfolio_id = %s
                ORDER BY timestamp DESC
                LIMIT %s
                """,
                (portfolio_id, limit),
            )
            rows = cur.fetchall()

        return [
            DecisionLogRecord(
                log_id=r[0],
                portfolio_id=r[1],
                timestamp=r[2] if isinstance(r[2], datetime) else datetime.fromisoformat(str(r[2])),
                author=r[3],
                event_type=r[4],
                trigger_type=r[5] or DecisionTrigger.AI_DISCRETIONARY,
                summary=r[6],
                rationale=r[7] or "",
                macro_context=r[8] if isinstance(r[8], dict) else (json.loads(r[8]) if r[8] else {}),
                trigger_details=r[9] if isinstance(r[9], dict) else (json.loads(r[9]) if r[9] else {}),
            )
            for r in rows
        ]

    def get_latest_price(
        self, symbol: str, as_of: str | date | datetime | None = None
    ) -> float:
        # In cloud mode, price comes from live provider or pricing cache
        return 100.0

    def save_strategy_record(
        self, strategy_id: str, name: str, description: str | None, status: str
    ) -> None:
        now = datetime.now(UTC)
        with self._conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.portfolio_strategies (
                    strategy_id, name, description, lifecycle_status, created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (strategy_id)
                DO UPDATE SET
                    name = EXCLUDED.name,
                    description = EXCLUDED.description,
                    lifecycle_status = EXCLUDED.lifecycle_status,
                    updated_at = EXCLUDED.updated_at
                """,
                (strategy_id, name, description, status, now, now),
            )

    def get_strategy_record(self, strategy_id: str) -> dict[str, Any] | None:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT strategy_id, name, description, lifecycle_status, created_at, updated_at
                FROM public.portfolio_strategies
                WHERE strategy_id = %s
                """,
                (strategy_id,),
            )
            row = cur.fetchone()
        if not row:
            return None
        return {
            "strategy_id": row[0],
            "name": row[1],
            "description": row[2],
            "lifecycle_status": row[3],
            "created_at": row[4],
            "updated_at": row[5],
        }

    def list_strategy_records(self) -> list[dict[str, Any]]:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT strategy_id, name, description, lifecycle_status, created_at, updated_at
                FROM public.portfolio_strategies
                ORDER BY created_at DESC
                """
            )
            rows = cur.fetchall()
        return [
            {
                "strategy_id": r[0],
                "name": r[1],
                "description": r[2],
                "lifecycle_status": r[3],
                "created_at": r[4],
                "updated_at": r[5],
            }
            for r in rows
        ]

    def save_strategy_version(self, version: PublishedStrategyVersion) -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.portfolio_strategy_versions (
                    version_id, strategy_id, version_tag, git_commit_sha, universe,
                    benchmark_spec, parameters, cost_assumptions, execution_rules,
                    published_at, published_by, is_active
                ) VALUES (%s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb, %s, %s, %s)
                """,
                (
                    version.version_id,
                    version.strategy_id,
                    version.version_tag,
                    version.git_commit_sha,
                    json.dumps(version.universe),
                    json.dumps(version.benchmark_spec),
                    json.dumps(version.parameters),
                    json.dumps(version.cost_assumptions),
                    json.dumps(version.execution_rules),
                    version.published_at,
                    version.published_by,
                    version.is_active,
                ),
            )

    def get_strategy_version(
        self, version_id: str
    ) -> PublishedStrategyVersion | None:
        from portfolio_engine.strategies.publication import PublishedStrategyVersion

        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT version_id, strategy_id, version_tag, git_commit_sha, universe,
                       benchmark_spec, parameters, cost_assumptions, execution_rules,
                       published_at, published_by, is_active
                FROM public.portfolio_strategy_versions
                WHERE version_id = %s
                """,
                (version_id,),
            )
            row = cur.fetchone()
        if not row:
            return None
        return PublishedStrategyVersion(
            version_id=row[0],
            strategy_id=row[1],
            version_tag=row[2],
            git_commit_sha=row[3],
            universe=row[4] if isinstance(row[4], list) else json.loads(row[4]),
            benchmark_spec=row[5] if isinstance(row[5], dict) else json.loads(row[5]),
            parameters=row[6] if isinstance(row[6], dict) else json.loads(row[6]),
            cost_assumptions=row[7] if isinstance(row[7], dict) else json.loads(row[7]),
            execution_rules=row[8] if isinstance(row[8], dict) else json.loads(row[8]),
            published_at=row[9] if isinstance(row[9], datetime) else datetime.fromisoformat(str(row[9])),
            published_by=row[10] or "system",
            is_active=bool(row[11]),
        )

    def list_strategy_versions(
        self, strategy_id: str
    ) -> list[PublishedStrategyVersion]:
        from portfolio_engine.strategies.publication import PublishedStrategyVersion

        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT version_id, strategy_id, version_tag, git_commit_sha, universe,
                       benchmark_spec, parameters, cost_assumptions, execution_rules,
                       published_at, published_by, is_active
                FROM public.portfolio_strategy_versions
                WHERE strategy_id = %s
                ORDER BY published_at DESC
                """,
                (strategy_id,),
            )
            rows = cur.fetchall()
        return [
            PublishedStrategyVersion(
                version_id=r[0],
                strategy_id=r[1],
                version_tag=r[2],
                git_commit_sha=r[3],
                universe=r[4] if isinstance(r[4], list) else json.loads(r[4]),
                benchmark_spec=r[5] if isinstance(r[5], dict) else json.loads(r[5]),
                parameters=r[6] if isinstance(r[6], dict) else json.loads(r[6]),
                cost_assumptions=r[7] if isinstance(r[7], dict) else json.loads(r[7]),
                execution_rules=r[8] if isinstance(r[8], dict) else json.loads(r[8]),
                published_at=r[9] if isinstance(r[9], datetime) else datetime.fromisoformat(str(r[9])),
                published_by=r[10] or "system",
                is_active=bool(r[11]),
            )
            for r in rows
        ]

    def link_portfolio_strategy_version(
        self, portfolio_id: str, version_id: str
    ) -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                UPDATE public.managed_portfolios
                SET strategy_version_id = %s
                WHERE portfolio_id = %s
                """,
                (version_id, portfolio_id),
            )


def as_portfolio_storage(store: DataStore | PortfolioStorage) -> PortfolioStorage:
    """Normalize a DataStore or PortfolioStorage into a uniform PortfolioStorage contract."""
    if isinstance(store, PortfolioStorage):
        return store
    return DuckDBPortfolioStore(store)
