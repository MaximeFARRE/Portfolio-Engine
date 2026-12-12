"""SQLite persistence for live portfolios, rebalance ledgers, daily NAVs and fund metadata."""

from contextlib import closing
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
from typing import Any
from uuid import uuid4

from portfolio_engine.live.contracts import (
    CreatePortfolioRequest,
    FundMetadataRequest,
    HoldingTarget,
    RebalanceRequest,
    UpdatePortfolioRequest,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class LiveStore:
    """Local SQLite registry for live strategy portfolios and their valuation ledger."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(
            path or os.environ.get("PORTFOLIO_ENGINE_LIVE_DB") or "~/.portfolio_engine/live.db"
        ).expanduser()
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        return conn

    def _ensure_schema(self) -> None:
        with closing(self._connect()) as conn, conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS portfolios (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    management_type TEXT NOT NULL,
                    lineup TEXT,
                    profile_label TEXT,
                    currency TEXT NOT NULL,
                    inception_date TEXT NOT NULL,
                    initial_nav REAL NOT NULL DEFAULT 100.0,
                    management_fee_bps REAL NOT NULL DEFAULT 0.0,
                    transaction_fee_bps REAL NOT NULL DEFAULT 0.0,
                    benchmark_id TEXT,
                    signal_rule_id TEXT,
                    indicator_ids_json TEXT NOT NULL DEFAULT '[]',
                    drift_threshold_bps REAL,
                    source_experiment_id TEXT,
                    status TEXT NOT NULL DEFAULT 'active',
                    notes TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS rebalance_events (
                    id TEXT PRIMARY KEY,
                    portfolio_id TEXT NOT NULL REFERENCES portfolios(id) ON DELETE CASCADE,
                    trade_date TEXT NOT NULL,
                    source TEXT NOT NULL,
                    status TEXT NOT NULL,
                    target_weights_json TEXT NOT NULL,
                    rationale TEXT,
                    source_experiment_id TEXT,
                    created_at TEXT NOT NULL,
                    executed_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_rebalance_portfolio_date
                    ON rebalance_events(portfolio_id, trade_date);

                CREATE TABLE IF NOT EXISTS daily_valuations (
                    portfolio_id TEXT NOT NULL REFERENCES portfolios(id) ON DELETE CASCADE,
                    val_date TEXT NOT NULL,
                    nav_gross REAL NOT NULL,
                    nav_net REAL NOT NULL,
                    cash_weight REAL NOT NULL,
                    is_provisional INTEGER NOT NULL DEFAULT 0,
                    max_staleness_days INTEGER NOT NULL DEFAULT 0,
                    positions_json TEXT NOT NULL,
                    computed_at TEXT NOT NULL,
                    PRIMARY KEY (portfolio_id, val_date)
                );

                CREATE TABLE IF NOT EXISTS fund_metadata (
                    series_id TEXT PRIMARY KEY,
                    isin TEXT,
                    asset_class TEXT,
                    region TEXT,
                    category TEXT,
                    ter_bps REAL,
                    srri INTEGER,
                    manager TEXT,
                    notes TEXT,
                    updated_at TEXT NOT NULL
                );
                """
            )
            for table in ("portfolios", "rebalance_events"):
                cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
                if "source_experiment_id" not in cols:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN source_experiment_id TEXT")

    def create_portfolio(self, req: CreatePortfolioRequest) -> dict[str, Any]:
        """Create a portfolio and record its initial allocation event at inception_date."""
        portfolio_id = uuid4().hex[:12]
        now = _utc_now()
        self._validate_sleeves_exist_and_acyclic(portfolio_id, req.initial_holdings)
        holdings_payload = [h.model_dump() for h in req.initial_holdings]

        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO portfolios (
                    id, name, management_type, lineup, profile_label, currency,
                    inception_date, initial_nav, management_fee_bps, transaction_fee_bps,
                    benchmark_id, signal_rule_id, indicator_ids_json, drift_threshold_bps,
                    source_experiment_id, status, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)
                """,
                (
                    portfolio_id,
                    req.name.strip(),
                    req.management_type,
                    req.lineup.strip() if req.lineup else None,
                    req.profile_label.strip() if req.profile_label else None,
                    req.currency.upper(),
                    req.inception_date,
                    req.initial_nav,
                    req.management_fee_bps,
                    req.transaction_fee_bps,
                    req.benchmark_id.strip() if req.benchmark_id else None,
                    req.signal_rule_id.strip() if req.signal_rule_id else None,
                    json.dumps(req.indicator_ids),
                    req.drift_threshold_bps,
                    req.source_experiment_id.strip() if req.source_experiment_id else None,
                    req.notes,
                    now,
                ),
            )
            conn.execute(
                """
                INSERT INTO rebalance_events (
                    id, portfolio_id, trade_date, source, status,
                    target_weights_json, rationale, source_experiment_id, created_at, executed_at
                ) VALUES (?, ?, ?, 'inception', 'executed', ?, 'Allocation initiale', ?, ?, ?)
                """,
                (
                    uuid4().hex[:12],
                    portfolio_id,
                    req.inception_date,
                    json.dumps(holdings_payload),
                    req.source_experiment_id.strip() if req.source_experiment_id else None,
                    now,
                    now,
                ),
            )
        return self.get_portfolio(portfolio_id)

    def update_portfolio(self, portfolio_id: str, req: UpdatePortfolioRequest) -> dict[str, Any]:
        """Update mutable portfolio metadata; recomputes net NAVs if management_fee_bps changes."""
        existing = self.get_portfolio(portfolio_id)
        updates: dict[str, Any] = {}
        data = req.model_dump(exclude_unset=True)
        for field in (
            "name",
            "lineup",
            "profile_label",
            "management_fee_bps",
            "transaction_fee_bps",
            "benchmark_id",
            "signal_rule_id",
            "drift_threshold_bps",
            "status",
            "notes",
        ):
            if field in data:
                val = data[field]
                updates[field] = val.strip() if isinstance(val, str) and field != "notes" else val
        if "indicator_ids" in data and data["indicator_ids"] is not None:
            updates["indicator_ids_json"] = json.dumps(data["indicator_ids"])

        if existing["management_type"] == "benchmarked":
            effective_bench = updates.get("benchmark_id", existing["benchmark_id"])
            if not effective_bench:
                raise ValueError("benchmark_id is required for benchmarked portfolios")

        if updates:
            cols = ", ".join(f"{k} = ?" for k in updates)
            with closing(self._connect()) as conn, conn:
                conn.execute(
                    f"UPDATE portfolios SET {cols} WHERE id = ?",  # noqa: S608
                    [*updates.values(), portfolio_id],
                )
                if (
                    "management_fee_bps" in updates
                    or "transaction_fee_bps" in updates
                ):
                    # Invalidate cached valuations so the next refresh recalculates fees cleanly.
                    conn.execute(
                        "DELETE FROM daily_valuations WHERE portfolio_id = ?",
                        (portfolio_id,),
                    )
        return self.get_portfolio(portfolio_id)

    def delete_portfolio(self, portfolio_id: str) -> None:
        """Delete a portfolio if no other active portfolio holds it as a sleeve."""
        self.get_portfolio(portfolio_id)
        dependents = self._find_sleeve_parents(portfolio_id)
        if dependents:
            raise ValueError(
                f"Cannot delete portfolio {portfolio_id}: referenced as sleeve by {', '.join(dependents)}"
            )
        with closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM portfolios WHERE id = ?", (portfolio_id,))

    def get_portfolio(self, portfolio_id: str) -> dict[str, Any]:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM portfolios WHERE id = ?", (portfolio_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"Unknown live portfolio {portfolio_id!r}")
        return self._row_to_portfolio(row)

    def list_portfolios(
        self,
        *,
        management_type: str | None = None,
        lineup: str | None = None,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if management_type:
            clauses.append("management_type = ?")
            params.append(management_type)
        if lineup:
            clauses.append("lineup = ?")
            params.append(lineup)
        if status:
            clauses.append("status = ?")
            params.append(status)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with closing(self._connect()) as conn:
            rows = conn.execute(
                f"SELECT * FROM portfolios {where} ORDER BY created_at DESC",  # noqa: S608
                params,
            ).fetchall()
        return [self._row_to_portfolio(r) for r in rows]

    def record_rebalance(
        self,
        portfolio_id: str,
        req: RebalanceRequest,
        *,
        today: date | None = None,
    ) -> dict[str, Any]:
        """Record an executed live manual rebalance, strictly rejecting retroactive dates."""
        portfolio = self.get_portfolio(portfolio_id)
        if portfolio["status"] != "active":
            raise ValueError("Cannot rebalance an archived portfolio")
        self._validate_sleeves_exist_and_acyclic(portfolio_id, req.holdings)

        trade_day = date.fromisoformat(req.trade_date)
        current_day = today or date.today()
        if trade_day < current_day:
            raise ValueError(
                f"Retroactive rebalance forbidden: trade_date {req.trade_date} is before today ({current_day.isoformat()})"
            )

        events = self.list_rebalances(portfolio_id, executed_only=True)
        if events:
            last_trade = date.fromisoformat(events[-1]["trade_date"])
            if trade_day < last_trade:
                raise ValueError(
                    f"Rebalance trade_date {req.trade_date} precedes last executed rebalance ({last_trade.isoformat()})"
                )

        event_id = uuid4().hex[:12]
        now = _utc_now()
        holdings_payload = [h.model_dump() for h in req.holdings]
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO rebalance_events (
                    id, portfolio_id, trade_date, source, status,
                    target_weights_json, rationale, created_at, executed_at
                ) VALUES (?, ?, ?, 'manual', 'executed', ?, ?, ?, ?)
                """,
                (
                    event_id,
                    portfolio_id,
                    req.trade_date,
                    json.dumps(holdings_payload),
                    req.rationale,
                    now,
                    now,
                ),
            )
            # Invalidate any valuations on or after trade_date (and downstream parents).
            self._invalidate_from(conn, portfolio_id, req.trade_date)
        return self._get_rebalance(event_id)

    def create_proposal(
        self,
        portfolio_id: str,
        *,
        trade_date: str,
        holdings: list[HoldingTarget],
        rationale: str | None = None,
        source: str = "rule_proposal",
        source_experiment_id: str | None = None,
    ) -> dict[str, Any]:
        """Record a pending rebalance proposal awaiting human approval (never alters NAV)."""
        portfolio = self.get_portfolio(portfolio_id)
        if portfolio["status"] != "active":
            raise ValueError("Cannot propose a rebalance on an archived portfolio")
        self._validate_sleeves_exist_and_acyclic(portfolio_id, holdings)
        event_id = uuid4().hex[:12]
        now = _utc_now()
        payload = [h.model_dump() for h in holdings]
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO rebalance_events (
                    id, portfolio_id, trade_date, source, status,
                    target_weights_json, rationale, source_experiment_id, created_at, executed_at
                ) VALUES (?, ?, ?, ?, 'proposed', ?, ?, ?, ?, NULL)
                """,
                (
                    event_id,
                    portfolio_id,
                    trade_date,
                    source,
                    json.dumps(payload),
                    rationale,
                    source_experiment_id.strip() if source_experiment_id else None,
                    now,
                ),
            )
        return self._get_rebalance(event_id)

    def decide_proposal(
        self,
        portfolio_id: str,
        event_id: str,
        *,
        action: str,
        trade_date: str | None = None,
        holdings: list[HoldingTarget] | None = None,
        rationale: str | None = None,
        today: date | None = None,
    ) -> dict[str, Any]:
        """Approve (with optional weight/date adjustments) or reject a pending proposal."""
        self.get_portfolio(portfolio_id)
        event = self._get_rebalance(event_id)
        if event["portfolio_id"] != portfolio_id:
            raise KeyError(f"Proposal {event_id!r} does not belong to portfolio {portfolio_id!r}")
        if event["status"] != "proposed":
            raise ValueError(f"Rebalance event {event_id!r} is already {event['status']!r}")

        if action == "reject":
            with closing(self._connect()) as conn, conn:
                conn.execute(
                    "UPDATE rebalance_events SET status = 'rejected', rationale = COALESCE(?, rationale) WHERE id = ?",
                    (rationale, event_id),
                )
            return self._get_rebalance(event_id)

        if action != "approve":
            raise ValueError(f"Unsupported proposal action {action!r}")

        effective_date_str = trade_date or event["trade_date"]
        trade_day = date.fromisoformat(effective_date_str)
        current_day = today or date.today()
        if trade_day < current_day:
            raise ValueError(
                f"Retroactive approval forbidden: trade_date {effective_date_str} is before today ({current_day.isoformat()})"
            )

        executed = self.list_rebalances(portfolio_id, executed_only=True)
        if executed:
            last_trade = date.fromisoformat(executed[-1]["trade_date"])
            if trade_day < last_trade:
                raise ValueError(
                    f"Approval trade_date {effective_date_str} precedes last executed rebalance ({last_trade.isoformat()})"
                )

        effective_holdings = (
            holdings
            if holdings is not None
            else [HoldingTarget(**h) for h in event["holdings"]]
        )
        self._validate_sleeves_exist_and_acyclic(portfolio_id, effective_holdings)
        now = _utc_now()
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                UPDATE rebalance_events
                SET status = 'executed',
                    trade_date = ?,
                    target_weights_json = ?,
                    rationale = COALESCE(?, rationale),
                    executed_at = ?
                WHERE id = ?
                """,
                (
                    effective_date_str,
                    json.dumps([h.model_dump() for h in effective_holdings]),
                    rationale,
                    now,
                    event_id,
                ),
            )
            self._invalidate_from(conn, portfolio_id, effective_date_str)
        return self._get_rebalance(event_id)

    def _invalidate_from(self, conn: sqlite3.Connection, portfolio_id: str, from_date: str) -> None:
        graph = self.dependency_graph()
        # Reverse edges: child -> parents
        parents: dict[str, set[str]] = {}
        for parent_id, children in graph.items():
            for child_id in children:
                parents.setdefault(child_id, set()).add(parent_id)
        to_invalidate: set[str] = set()
        stack = [portfolio_id]
        while stack:
            node = stack.pop()
            if node in to_invalidate:
                continue
            to_invalidate.add(node)
            stack.extend(parents.get(node, ()))
        for pid in to_invalidate:
            conn.execute(
                "DELETE FROM daily_valuations WHERE portfolio_id = ? AND val_date >= ?",
                (pid, from_date),
            )

    def list_rebalances(
        self, portfolio_id: str, *, executed_only: bool = False
    ) -> list[dict[str, Any]]:
        clause = "AND status = 'executed'" if executed_only else ""
        with closing(self._connect()) as conn:
            rows = conn.execute(
                f"""
                SELECT * FROM rebalance_events
                WHERE portfolio_id = ? {clause}
                ORDER BY trade_date ASC, created_at ASC
                """,  # noqa: S608
                (portfolio_id,),
            ).fetchall()
        return [self._row_to_rebalance(r) for r in rows]

    def _get_rebalance(self, event_id: str) -> dict[str, Any]:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM rebalance_events WHERE id = ?", (event_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"Unknown rebalance event {event_id!r}")
        return self._row_to_rebalance(row)

    def get_valuations(self, portfolio_id: str) -> list[dict[str, Any]]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT * FROM daily_valuations
                WHERE portfolio_id = ?
                ORDER BY val_date ASC
                """,
                (portfolio_id,),
            ).fetchall()
        return [self._row_to_valuation(r) for r in rows]

    def save_valuations(
        self, portfolio_id: str, rows: list[dict[str, Any]], *, replace_from: str | None = None
    ) -> None:
        now = _utc_now()
        with closing(self._connect()) as conn, conn:
            if replace_from is not None:
                conn.execute(
                    "DELETE FROM daily_valuations WHERE portfolio_id = ? AND val_date >= ?",
                    (portfolio_id, replace_from),
                )
            conn.executemany(
                """
                INSERT OR REPLACE INTO daily_valuations (
                    portfolio_id, val_date, nav_gross, nav_net, cash_weight,
                    is_provisional, max_staleness_days, positions_json, computed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        portfolio_id,
                        r["val_date"],
                        float(r["nav_gross"]),
                        float(r["nav_net"]),
                        float(r["cash_weight"]),
                        1 if r["is_provisional"] else 0,
                        int(r["max_staleness_days"]),
                        json.dumps(r["positions"]),
                        now,
                    )
                    for r in rows
                ],
            )

    def get_fund_metadata(self, series_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM fund_metadata WHERE series_id = ?", (series_id,)
            ).fetchone()
        return dict(row) if row is not None else None

    def upsert_fund_metadata(self, series_id: str, req: FundMetadataRequest) -> dict[str, Any]:
        now = _utc_now()
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO fund_metadata (
                    series_id, isin, asset_class, region, category,
                    ter_bps, srri, manager, notes, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(series_id) DO UPDATE SET
                    isin = excluded.isin,
                    asset_class = excluded.asset_class,
                    region = excluded.region,
                    category = excluded.category,
                    ter_bps = excluded.ter_bps,
                    srri = excluded.srri,
                    manager = excluded.manager,
                    notes = excluded.notes,
                    updated_at = excluded.updated_at
                """,
                (
                    series_id,
                    req.isin,
                    req.asset_class,
                    req.region,
                    req.category,
                    req.ter_bps,
                    req.srri,
                    req.manager,
                    req.notes,
                    now,
                ),
            )
        return self.get_fund_metadata(series_id) or {"series_id": series_id}

    def dependency_graph(self) -> dict[str, set[str]]:
        """Map each portfolio_id to the set of child sleeve portfolio_ids it references."""
        graph: dict[str, set[str]] = {}
        with closing(self._connect()) as conn:
            portfolios = [r["id"] for r in conn.execute("SELECT id FROM portfolios").fetchall()]
            for pid in portfolios:
                graph[pid] = set()
            events = conn.execute(
                "SELECT portfolio_id, target_weights_json FROM rebalance_events WHERE status = 'executed'"
            ).fetchall()
            for ev in events:
                holdings = json.loads(ev["target_weights_json"])
                for h in holdings:
                    if h.get("kind") == "sleeve":
                        graph.setdefault(ev["portfolio_id"], set()).add(h["id"])
        return graph

    def _find_sleeve_parents(self, target_sleeve_id: str) -> list[str]:
        graph = self.dependency_graph()
        return [pid for pid, children in graph.items() if target_sleeve_id in children]

    def _validate_sleeves_exist_and_acyclic(
        self, portfolio_id: str, holdings: list[HoldingTarget]
    ) -> None:
        sleeve_ids = [h.id for h in holdings if h.kind == "sleeve"]
        if not sleeve_ids:
            return
        graph = self.dependency_graph()
        known = set(graph.keys()) | {portfolio_id}
        for sid in sleeve_ids:
            if sid == portfolio_id:
                raise ValueError(f"Portfolio {portfolio_id} cannot reference itself as a sleeve")
            if sid not in known:
                raise ValueError(f"Unknown sleeve portfolio {sid!r}")

        graph.setdefault(portfolio_id, set()).update(sleeve_ids)
        # DFS cycle check starting from portfolio_id
        visited: set[str] = set()
        stack = list(graph[portfolio_id])
        while stack:
            node = stack.pop()
            if node == portfolio_id:
                raise ValueError("Cyclic sleeve dependency detected")
            if node in visited:
                continue
            visited.add(node)
            stack.extend(graph.get(node, ()))

    @staticmethod
    def _row_to_portfolio(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "name": row["name"],
            "management_type": row["management_type"],
            "lineup": row["lineup"],
            "profile_label": row["profile_label"],
            "currency": row["currency"],
            "inception_date": row["inception_date"],
            "initial_nav": float(row["initial_nav"]),
            "management_fee_bps": float(row["management_fee_bps"]),
            "transaction_fee_bps": float(row["transaction_fee_bps"]),
            "benchmark_id": row["benchmark_id"],
            "signal_rule_id": row["signal_rule_id"],
            "indicator_ids": json.loads(row["indicator_ids_json"] or "[]"),
            "drift_threshold_bps": (
                float(row["drift_threshold_bps"]) if row["drift_threshold_bps"] is not None else None
            ),
            "source_experiment_id": row["source_experiment_id"],
            "status": row["status"],
            "notes": row["notes"],
            "created_at": row["created_at"],
        }

    @staticmethod
    def _row_to_rebalance(row: sqlite3.Row) -> dict[str, Any]:
        holdings = json.loads(row["target_weights_json"])
        total_weight = sum(float(h["weight"]) for h in holdings)
        return {
            "id": row["id"],
            "portfolio_id": row["portfolio_id"],
            "trade_date": row["trade_date"],
            "source": row["source"],
            "status": row["status"],
            "holdings": holdings,
            "cash_weight": max(0.0, round(1.0 - total_weight, 10)),
            "rationale": row["rationale"],
            "source_experiment_id": row["source_experiment_id"],
            "created_at": row["created_at"],
            "executed_at": row["executed_at"],
        }

    @staticmethod
    def _row_to_valuation(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "val_date": row["val_date"],
            "nav_gross": float(row["nav_gross"]),
            "nav_net": float(row["nav_net"]),
            "cash_weight": float(row["cash_weight"]),
            "is_provisional": bool(row["is_provisional"]),
            "max_staleness_days": int(row["max_staleness_days"]),
            "positions": json.loads(row["positions_json"]),
            "computed_at": row["computed_at"],
        }
