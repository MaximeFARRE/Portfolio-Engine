"""Persistent storage abstraction layer for managed portfolios, positions, and live operations.

Decouples the live operational domain from DuckDB to support both local research
(DuckDB-backed) and cloud production (PostgreSQL / Supabase-backed).
"""

from __future__ import annotations

import contextlib
import json
import logging
from collections.abc import Generator, Mapping
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

logger = logging.getLogger(__name__)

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


@dataclass(frozen=True, slots=True)
class LiveRunRecord:
    """Audit record for a simulated or production live execution run."""

    run_id: str
    portfolio_id: str
    market_date: str  # YYYY-MM-DD
    run_kind: str = "daily_eod"
    status: str = "PENDING"  # PENDING, RUNNING, COMPLETED, FAILED
    strategy_version_id: str | None = None
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    completed_at: datetime | None = None
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "portfolio_id": self.portfolio_id,
            "market_date": self.market_date,
            "run_kind": self.run_kind,
            "status": self.status,
            "strategy_version_id": self.strategy_version_id,
            "started_at": self.started_at.isoformat() if hasattr(self.started_at, "isoformat") else str(self.started_at),
            "completed_at": self.completed_at.isoformat() if self.completed_at and hasattr(self.completed_at, "isoformat") else (str(self.completed_at) if self.completed_at else None),
            "metrics": self.metrics,
        }


@dataclass(frozen=True, slots=True)
class LiveRunErrorRecord:
    """Detailed error audit log for a failed or degraded live run."""

    error_id: int | None
    run_id: str
    portfolio_id: str
    error_type: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def to_dict(self) -> dict[str, Any]:
        return {
            "error_id": self.error_id,
            "run_id": self.run_id,
            "portfolio_id": self.portfolio_id,
            "error_type": self.error_type,
            "message": self.message,
            "details": self.details,
            "occurred_at": self.occurred_at.isoformat() if hasattr(self.occurred_at, "isoformat") else str(self.occurred_at),
        }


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
        self, symbol: str, as_of: str | date | datetime | None = None, allow_live_fetch: bool = True
    ) -> float:
        """Query latest market close price for an asset."""
        ...

    def save_market_bar(
        self,
        symbol: str,
        market_date: str | date,
        close: float,
        open_: float | None = None,
        high: float | None = None,
        low: float | None = None,
        volume: float | None = None,
        provider: str = "finnhub",
    ) -> None:
        """Persist an observed market price bar."""
        ...

    def get_latest_market_bar_date(
        self, symbol: str, as_of: str | date | datetime | None = None
    ) -> date | None:
        """Query the observation date of the latest market bar prior to or on as_of."""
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

    def create_live_run(self, run: LiveRunRecord) -> None:
        """Create or initialize a live execution run record."""
        ...

    def get_live_run(
        self, portfolio_id: str, market_date: str, run_kind: str = "daily_eod"
    ) -> LiveRunRecord | None:
        """Fetch a live run record by portfolio, market date, and run kind."""
        ...

    def update_live_run_status(
        self,
        run_id: str,
        status: str,
        completed_at: datetime | None = None,
        metrics: dict[str, Any] | None = None,
    ) -> None:
        """Update status, completion timestamp, and metrics for a live run."""
        ...

    def record_live_run_error(self, error: LiveRunErrorRecord) -> None:
        """Persist an error audit log entry for a live run."""
        ...

    def list_live_runs(
        self, portfolio_id: str, limit: int = 50
    ) -> list[LiveRunRecord]:
        """List live run history for a portfolio."""
        ...

    def list_live_run_errors(
        self, portfolio_id: str, run_id: str | None = None, limit: int = 50
    ) -> list[LiveRunErrorRecord]:
        """List live run errors for a portfolio or specific run."""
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

    def save_market_bar(
        self,
        symbol: str,
        market_date: str | date,
        close: float,
        open_: float | None = None,
        high: float | None = None,
        low: float | None = None,
        volume: float | None = None,
        provider: str = "finnhub",
    ) -> None:
        clean_sym = symbol.strip().upper()
        d_str = market_date.strftime("%Y-%m-%d") if isinstance(market_date, date) else str(market_date)[:10]
        ts_str = f"{d_str}T21:00:00+00:00"
        self._conn.execute(
            """
            INSERT OR REPLACE INTO market_bars (
                symbol, timestamp, open, high, low, close, volume, provider
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                clean_sym,
                ts_str,
                open_ if open_ is not None else close,
                high if high is not None else close,
                low if low is not None else close,
                float(close),
                volume if volume is not None else 0.0,
                provider,
            ],
        )

    def get_latest_price(
        self, symbol: str, as_of: str | date | datetime | None = None, allow_live_fetch: bool = True
    ) -> float:
        clean_sym = symbol.strip().upper()
        if clean_sym in ("CASH", "EUR", "CURR:EUR"):
            return 1.0

        if as_of:
            if isinstance(as_of, datetime):
                as_of_str = as_of.isoformat()
            elif isinstance(as_of, date):
                as_of_str = f"{as_of.strftime('%Y-%m-%d')} 23:59:59"
            else:
                s = str(as_of).strip()
                as_of_str = f"{s} 23:59:59" if len(s) == 10 else s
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

        is_historical = False
        if as_of is not None:
            try:
                as_of_date_obj = as_of.date() if isinstance(as_of, datetime) else (as_of if isinstance(as_of, date) else datetime.strptime(str(as_of)[:10], "%Y-%m-%d").date())
                if as_of_date_obj < date.today():
                    is_historical = True
            except Exception:
                pass

        if allow_live_fetch and not is_historical:
            try:
                from portfolio_engine.data.live_market import fetch_live_quote
                quote = fetch_live_quote(clean_sym, market_date=as_of)
                if quote and quote.price > 0.0:
                    self.save_market_bar(
                        symbol=clean_sym,
                        market_date=as_of or quote.market_date,
                        close=quote.price,
                        open_=quote.open,
                        high=quote.high,
                        low=quote.low,
                        volume=quote.volume,
                        provider=quote.provider,
                    )
                    return quote.price
            except Exception as exc:
                logger.warning("Local live quote fetch failed for '%s': %s", clean_sym, exc)

        return 0.0

    def get_latest_market_bar_date(
        self, symbol: str, as_of: str | date | datetime | None = None
    ) -> date | None:
        clean_sym = symbol.strip().upper()
        if clean_sym in ("CASH", "EUR", "CURR:EUR"):
            if as_of:
                return as_of.date() if isinstance(as_of, datetime) else (as_of if isinstance(as_of, date) else datetime.strptime(str(as_of)[:10], "%Y-%m-%d").date())
            return date.today()

        if as_of:
            if isinstance(as_of, datetime):
                as_of_str = as_of.isoformat()
            elif isinstance(as_of, date):
                as_of_str = f"{as_of.strftime('%Y-%m-%d')} 23:59:59"
            else:
                s = str(as_of).strip()
                as_of_str = f"{s} 23:59:59" if len(s) == 10 else s
        else:
            as_of_str = None
        try:
            if as_of_str:
                row = self._conn.execute(
                    "SELECT max(timestamp) FROM market_bars WHERE symbol = ? AND timestamp <= ?",
                    [clean_sym, as_of_str],
                ).fetchone()
            else:
                row = self._conn.execute(
                    "SELECT max(timestamp) FROM market_bars WHERE symbol = ?",
                    [clean_sym],
                ).fetchone()
            if row and row[0]:
                val = row[0]
                return val.date() if hasattr(val, "date") else datetime.strptime(str(val)[:10], "%Y-%m-%d").date()
        except Exception as exc:
            logger.debug("Failed querying latest bar date for '%s': %s", clean_sym, exc)
        return None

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
            CREATE TABLE IF NOT EXISTS live_runs (
                run_id VARCHAR PRIMARY KEY,
                strategy_version_id VARCHAR,
                portfolio_id VARCHAR NOT NULL,
                market_date DATE NOT NULL,
                run_kind VARCHAR NOT NULL DEFAULT 'daily_eod',
                status VARCHAR NOT NULL DEFAULT 'PENDING',
                started_at TIMESTAMPTZ NOT NULL,
                completed_at TIMESTAMPTZ,
                metrics VARCHAR,
                UNIQUE (portfolio_id, market_date, run_kind)
            );
            CREATE TABLE IF NOT EXISTS live_run_errors (
                error_id BIGINT PRIMARY KEY,
                run_id VARCHAR NOT NULL,
                portfolio_id VARCHAR NOT NULL,
                error_type VARCHAR NOT NULL,
                message VARCHAR NOT NULL,
                details VARCHAR,
                occurred_at TIMESTAMPTZ NOT NULL
            );
            CREATE SEQUENCE IF NOT EXISTS seq_live_run_errors START 1;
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

    def create_live_run(self, run: LiveRunRecord) -> None:
        self._ensure_strategy_schema()
        if isinstance(run.market_date, str):
            mdate = datetime.strptime(run.market_date[:10], "%Y-%m-%d").date()
        else:
            mdate = run.market_date
        metrics_json = json.dumps(run.metrics) if run.metrics else "{}"
        self._conn.execute(
            """
            INSERT INTO live_runs (
                run_id, strategy_version_id, portfolio_id, market_date,
                run_kind, status, started_at, completed_at, metrics
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                run.run_id,
                run.strategy_version_id,
                run.portfolio_id,
                mdate,
                run.run_kind,
                run.status,
                run.started_at,
                run.completed_at,
                metrics_json,
            ],
        )

    def get_live_run(
        self, portfolio_id: str, market_date: str, run_kind: str = "daily_eod"
    ) -> LiveRunRecord | None:
        self._ensure_strategy_schema()
        mdate = datetime.strptime(market_date[:10], "%Y-%m-%d").date() if isinstance(market_date, str) else market_date
        row = self._conn.execute(
            """
            SELECT run_id, strategy_version_id, portfolio_id, market_date,
                   run_kind, status, started_at, completed_at, metrics
            FROM live_runs
            WHERE portfolio_id = ? AND market_date = ? AND run_kind = ?
            """,
            [portfolio_id, mdate, run_kind],
        ).fetchone()
        if not row:
            return None
        metrics = json.loads(row[8]) if row[8] else {}
        started_at = row[6] if isinstance(row[6], datetime) else datetime.fromisoformat(str(row[6]))
        completed_at = row[7] if isinstance(row[7], datetime) or row[7] is None else datetime.fromisoformat(str(row[7]))
        mdate_str = row[3].strftime("%Y-%m-%d") if hasattr(row[3], "strftime") else str(row[3])[:10]
        return LiveRunRecord(
            run_id=row[0],
            strategy_version_id=row[1],
            portfolio_id=row[2],
            market_date=mdate_str,
            run_kind=row[4],
            status=row[5],
            started_at=started_at,
            completed_at=completed_at,
            metrics=metrics,
        )

    def update_live_run_status(
        self,
        run_id: str,
        status: str,
        completed_at: datetime | None = None,
        metrics: dict[str, Any] | None = None,
    ) -> None:
        self._ensure_strategy_schema()
        if metrics is not None:
            metrics_json = json.dumps(metrics)
            self._conn.execute(
                """
                UPDATE live_runs
                SET status = ?, completed_at = ?, metrics = ?
                WHERE run_id = ?
                """,
                [status, completed_at, metrics_json, run_id],
            )
        else:
            self._conn.execute(
                """
                UPDATE live_runs
                SET status = ?, completed_at = ?
                WHERE run_id = ?
                """,
                [status, completed_at, run_id],
            )

    def record_live_run_error(self, error: LiveRunErrorRecord) -> None:
        self._ensure_strategy_schema()
        details_json = json.dumps(error.details) if error.details else "{}"
        self._conn.execute(
            """
            INSERT INTO live_run_errors (
                error_id, run_id, portfolio_id, error_type, message, details, occurred_at
            ) VALUES (nextval('seq_live_run_errors'), ?, ?, ?, ?, ?, ?)
            """,
            [
                error.run_id,
                error.portfolio_id,
                error.error_type,
                error.message,
                details_json,
                error.occurred_at,
            ],
        )

    def list_live_runs(
        self, portfolio_id: str, limit: int = 50
    ) -> list[LiveRunRecord]:
        self._ensure_strategy_schema()
        rows = self._conn.execute(
            """
            SELECT run_id, strategy_version_id, portfolio_id, market_date,
                   run_kind, status, started_at, completed_at, metrics
            FROM live_runs
            WHERE portfolio_id = ?
            ORDER BY started_at DESC
            LIMIT ?
            """,
            [portfolio_id, limit],
        ).fetchall()
        runs: list[LiveRunRecord] = []
        for row in rows:
            metrics = json.loads(row[8]) if row[8] else {}
            started_at = row[6] if isinstance(row[6], datetime) else datetime.fromisoformat(str(row[6]))
            completed_at = row[7] if isinstance(row[7], datetime) or row[7] is None else datetime.fromisoformat(str(row[7]))
            mdate_str = row[3].strftime("%Y-%m-%d") if hasattr(row[3], "strftime") else str(row[3])[:10]
            runs.append(
                LiveRunRecord(
                    run_id=row[0],
                    strategy_version_id=row[1],
                    portfolio_id=row[2],
                    market_date=mdate_str,
                    run_kind=row[4],
                    status=row[5],
                    started_at=started_at,
                    completed_at=completed_at,
                    metrics=metrics,
                )
            )
        return runs

    def list_live_run_errors(
        self, portfolio_id: str, run_id: str | None = None, limit: int = 50
    ) -> list[LiveRunErrorRecord]:
        self._ensure_strategy_schema()
        if run_id:
            rows = self._conn.execute(
                """
                SELECT error_id, run_id, portfolio_id, error_type, message, details, occurred_at
                FROM live_run_errors
                WHERE portfolio_id = ? AND run_id = ?
                ORDER BY occurred_at DESC
                LIMIT ?
                """,
                [portfolio_id, run_id, limit],
            ).fetchall()
        else:
            rows = self._conn.execute(
                """
                SELECT error_id, run_id, portfolio_id, error_type, message, details, occurred_at
                FROM live_run_errors
                WHERE portfolio_id = ?
                ORDER BY occurred_at DESC
                LIMIT ?
                """,
                [portfolio_id, limit],
            ).fetchall()
        errs: list[LiveRunErrorRecord] = []
        for row in rows:
            details = json.loads(row[5]) if row[5] else {}
            occurred_at = row[6] if isinstance(row[6], datetime) else datetime.fromisoformat(str(row[6]))
            errs.append(
                LiveRunErrorRecord(
                    error_id=row[0],
                    run_id=row[1],
                    portfolio_id=row[2],
                    error_type=row[3],
                    message=row[4],
                    details=details,
                    occurred_at=occurred_at,
                )
            )
        return errs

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

        self._price_cache: dict[str, float] = {}
        if isinstance(connection_or_url, str):
            self._conn = psycopg.connect(connection_or_url, autocommit=True)
            self._owns_connection = True
        else:
            self._conn = connection_or_url
            self._owns_connection = False

    def set_price(self, symbol: str, price: float) -> None:
        """Register or update an in-memory market price for cloud evaluation."""
        self._price_cache[symbol.strip().upper()] = float(price)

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

    def save_market_bar(
        self,
        symbol: str,
        market_date: str | date,
        close: float,
        open_: float | None = None,
        high: float | None = None,
        low: float | None = None,
        volume: float | None = None,
        provider: str = "finnhub",
    ) -> None:
        clean_sym = symbol.strip().upper()
        d_str = market_date.strftime("%Y-%m-%d") if isinstance(market_date, date) else str(market_date)[:10]
        now = datetime.now(UTC)
        with self._conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.live_market_bars (
                    symbol, market_date, close, open, high, low, volume, provider, captured_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (symbol, market_date)
                DO UPDATE SET
                    close = EXCLUDED.close,
                    open = COALESCE(EXCLUDED.open, public.live_market_bars.open),
                    high = COALESCE(EXCLUDED.high, public.live_market_bars.high),
                    low = COALESCE(EXCLUDED.low, public.live_market_bars.low),
                    volume = COALESCE(EXCLUDED.volume, public.live_market_bars.volume),
                    provider = EXCLUDED.provider,
                    captured_at = EXCLUDED.captured_at
                """,
                (clean_sym, d_str, close, open_, high, low, volume, provider, now),
            )
        self._price_cache[clean_sym] = float(close)

    def get_latest_price(
        self, symbol: str, as_of: str | date | datetime | None = None, allow_live_fetch: bool = True
    ) -> float:
        clean_sym = symbol.strip().upper()
        if clean_sym in ("CASH", "EUR", "CURR:EUR"):
            return 1.0

        target_date: str | None = None
        if as_of:
            target_date = as_of.strftime("%Y-%m-%d") if isinstance(as_of, (date, datetime)) else str(as_of)[:10]

        # 1. Query public.live_market_bars in PostgreSQL
        try:
            with self._conn.cursor() as cur:
                if target_date:
                    cur.execute(
                        """
                        SELECT close FROM public.live_market_bars
                        WHERE symbol = %s AND market_date <= %s
                        ORDER BY market_date DESC LIMIT 1
                        """,
                        (clean_sym, target_date),
                    )
                else:
                    cur.execute(
                        """
                        SELECT close FROM public.live_market_bars
                        WHERE symbol = %s
                        ORDER BY market_date DESC LIMIT 1
                        """,
                        (clean_sym,),
                    )
                row = cur.fetchone()

            if row and isinstance(row, (tuple, list)) and row[0] is not None:
                try:
                    px = float(row[0])
                    if px > 0.0:
                        self._price_cache[clean_sym] = px
                        return px
                except (ValueError, TypeError):
                    pass
        except Exception as exc:
            logger.warning("Failed querying live_market_bars for '%s': %s", clean_sym, exc)

        # 2. Check memory cache fallback
        if clean_sym in self._price_cache and self._price_cache[clean_sym] > 0.0:
            return self._price_cache[clean_sym]

        # 3. Live quote fetch via Finnhub / Yahoo (with anti-lookahead guard)
        is_historical = False
        if as_of is not None:
            try:
                as_of_date_obj = as_of.date() if isinstance(as_of, datetime) else (as_of if isinstance(as_of, date) else datetime.strptime(str(as_of)[:10], "%Y-%m-%d").date())
                if as_of_date_obj < date.today():
                    is_historical = True
            except Exception:
                pass

        if allow_live_fetch and not is_historical:
            try:
                from portfolio_engine.data.live_market import fetch_live_quote

                quote = fetch_live_quote(clean_sym, market_date=target_date)
                if quote and quote.price > 0.0:
                    try:
                        self.save_market_bar(
                            symbol=clean_sym,
                            market_date=target_date or quote.market_date,
                            close=quote.price,
                            open_=quote.open,
                            high=quote.high,
                            low=quote.low,
                            volume=quote.volume,
                            provider=quote.provider,
                        )
                    except Exception as save_exc:
                        logger.warning("Could not persist market bar for '%s': %s", clean_sym, save_exc)
                        self._price_cache[clean_sym] = quote.price
                    return quote.price
            except Exception as exc:
                logger.warning("Failed to fetch live quote for '%s': %s", clean_sym, exc)

        # 4. Fallback to any latest known price in DB
        try:
            with self._conn.cursor() as cur:
                cur.execute(
                    "SELECT close FROM public.live_market_bars WHERE symbol = %s ORDER BY market_date DESC LIMIT 1",
                    (clean_sym,),
                )
                fallback_row = cur.fetchone()
                if fallback_row and isinstance(fallback_row, (tuple, list)) and fallback_row[0] is not None:
                    px = float(fallback_row[0])
                    if px > 0.0:
                        return px
        except Exception:
            pass

        return 0.0

    def get_latest_market_bar_date(
        self, symbol: str, as_of: str | date | datetime | None = None
    ) -> date | None:
        clean_sym = symbol.strip().upper()
        if clean_sym in ("CASH", "EUR", "CURR:EUR"):
            if as_of:
                return as_of.date() if isinstance(as_of, datetime) else (as_of if isinstance(as_of, date) else datetime.strptime(str(as_of)[:10], "%Y-%m-%d").date())
            return date.today()

        target_date: str | None = None
        if as_of:
            target_date = as_of.strftime("%Y-%m-%d") if isinstance(as_of, (date, datetime)) else str(as_of)[:10]

        try:
            with self._conn.cursor() as cur:
                if target_date:
                    cur.execute(
                        "SELECT max(market_date) FROM public.live_market_bars WHERE symbol = %s AND market_date <= %s",
                        (clean_sym, target_date),
                    )
                else:
                    cur.execute(
                        "SELECT max(market_date) FROM public.live_market_bars WHERE symbol = %s",
                        (clean_sym,),
                    )
                row = cur.fetchone()
            if row and isinstance(row, (tuple, list)) and row[0]:
                val = row[0]
                return val if isinstance(val, date) else datetime.strptime(str(val)[:10], "%Y-%m-%d").date()
        except Exception as exc:
            logger.debug("Failed querying latest market bar date in PostgreSQL for '%s': %s", clean_sym, exc)
        return None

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

    def create_live_run(self, run: LiveRunRecord) -> None:
        if isinstance(run.market_date, str):
            mdate = datetime.strptime(run.market_date[:10], "%Y-%m-%d").date()
        else:
            mdate = run.market_date
        with self._conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.live_runs (
                    run_id, strategy_version_id, portfolio_id, market_date,
                    run_kind, status, started_at, completed_at, metrics
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                """,
                (
                    run.run_id,
                    run.strategy_version_id,
                    run.portfolio_id,
                    mdate,
                    run.run_kind,
                    run.status,
                    run.started_at,
                    run.completed_at,
                    json.dumps(run.metrics) if run.metrics else "{}",
                ),
            )

    def get_live_run(
        self, portfolio_id: str, market_date: str, run_kind: str = "daily_eod"
    ) -> LiveRunRecord | None:
        mdate = datetime.strptime(market_date[:10], "%Y-%m-%d").date() if isinstance(market_date, str) else market_date
        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT run_id, strategy_version_id, portfolio_id, market_date,
                       run_kind, status, started_at, completed_at, metrics
                FROM public.live_runs
                WHERE portfolio_id = %s AND market_date = %s AND run_kind = %s
                """,
                (portfolio_id, mdate, run_kind),
            )
            row = cur.fetchone()
        if not row:
            return None
        metrics = row[8] if isinstance(row[8], dict) else (json.loads(row[8]) if row[8] else {})
        started_at = row[6] if isinstance(row[6], datetime) else datetime.fromisoformat(str(row[6]))
        completed_at = row[7] if isinstance(row[7], datetime) or row[7] is None else datetime.fromisoformat(str(row[7]))
        mdate_str = row[3].strftime("%Y-%m-%d") if hasattr(row[3], "strftime") else str(row[3])[:10]
        return LiveRunRecord(
            run_id=row[0],
            strategy_version_id=row[1],
            portfolio_id=row[2],
            market_date=mdate_str,
            run_kind=row[4],
            status=row[5],
            started_at=started_at,
            completed_at=completed_at,
            metrics=metrics,
        )

    def update_live_run_status(
        self,
        run_id: str,
        status: str,
        completed_at: datetime | None = None,
        metrics: dict[str, Any] | None = None,
    ) -> None:
        with self._conn.cursor() as cur:
            if metrics is not None:
                cur.execute(
                    """
                    UPDATE public.live_runs
                    SET status = %s, completed_at = %s, metrics = %s::jsonb
                    WHERE run_id = %s
                    """,
                    (status, completed_at, json.dumps(metrics), run_id),
                )
            else:
                cur.execute(
                    """
                    UPDATE public.live_runs
                    SET status = %s, completed_at = %s
                    WHERE run_id = %s
                    """,
                    (status, completed_at, run_id),
                )

    def record_live_run_error(self, error: LiveRunErrorRecord) -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.live_run_errors (
                    run_id, portfolio_id, error_type, message, details, occurred_at
                ) VALUES (%s, %s, %s, %s, %s::jsonb, %s)
                """,
                (
                    error.run_id,
                    error.portfolio_id,
                    error.error_type,
                    error.message,
                    json.dumps(error.details) if error.details else "{}",
                    error.occurred_at,
                ),
            )

    def list_live_runs(
        self, portfolio_id: str, limit: int = 50
    ) -> list[LiveRunRecord]:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT run_id, strategy_version_id, portfolio_id, market_date,
                       run_kind, status, started_at, completed_at, metrics
                FROM public.live_runs
                WHERE portfolio_id = %s
                ORDER BY started_at DESC
                LIMIT %s
                """,
                (portfolio_id, limit),
            )
            rows = cur.fetchall()
        runs: list[LiveRunRecord] = []
        for row in rows:
            metrics = row[8] if isinstance(row[8], dict) else (json.loads(row[8]) if row[8] else {})
            started_at = row[6] if isinstance(row[6], datetime) else datetime.fromisoformat(str(row[6]))
            completed_at = row[7] if isinstance(row[7], datetime) or row[7] is None else datetime.fromisoformat(str(row[7]))
            mdate_str = row[3].strftime("%Y-%m-%d") if hasattr(row[3], "strftime") else str(row[3])[:10]
            runs.append(
                LiveRunRecord(
                    run_id=row[0],
                    strategy_version_id=row[1],
                    portfolio_id=row[2],
                    market_date=mdate_str,
                    run_kind=row[4],
                    status=row[5],
                    started_at=started_at,
                    completed_at=completed_at,
                    metrics=metrics,
                )
            )
        return runs

    def list_live_run_errors(
        self, portfolio_id: str, run_id: str | None = None, limit: int = 50
    ) -> list[LiveRunErrorRecord]:
        with self._conn.cursor() as cur:
            if run_id:
                cur.execute(
                    """
                    SELECT error_id, run_id, portfolio_id, error_type, message, details, occurred_at
                    FROM public.live_run_errors
                    WHERE portfolio_id = %s AND run_id = %s
                    ORDER BY occurred_at DESC
                    LIMIT %s
                    """,
                    (portfolio_id, run_id, limit),
                )
            else:
                cur.execute(
                    """
                    SELECT error_id, run_id, portfolio_id, error_type, message, details, occurred_at
                    FROM public.live_run_errors
                    WHERE portfolio_id = %s
                    ORDER BY occurred_at DESC
                    LIMIT %s
                    """,
                    (portfolio_id, limit),
                )
            rows = cur.fetchall()
        errs: list[LiveRunErrorRecord] = []
        for row in rows:
            details = row[5] if isinstance(row[5], dict) else (json.loads(row[5]) if row[5] else {})
            occurred_at = row[6] if isinstance(row[6], datetime) else datetime.fromisoformat(str(row[6]))
            errs.append(
                LiveRunErrorRecord(
                    error_id=row[0],
                    run_id=row[1],
                    portfolio_id=row[2],
                    error_type=row[3],
                    message=row[4],
                    details=details,
                    occurred_at=occurred_at,
                )
            )
        return errs


def as_portfolio_storage(store: DataStore | PortfolioStorage) -> PortfolioStorage:
    """Normalize a DataStore or PortfolioStorage into a uniform PortfolioStorage contract."""
    if isinstance(store, PortfolioStorage) or (hasattr(store, "get_portfolio") and hasattr(store, "list_portfolios")):
        return store
    return DuckDBPortfolioStore(store)

