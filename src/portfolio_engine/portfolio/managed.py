"""Persistent Managed Portfolios, Live Shadow Accounting and Rebalancing Engine.

Provides DuckDB-backed storage, position tracking, daily NAV bookkeeping,
compliance validation, order execution with realistic costs, and an immutable
decision audit log.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

import pandas as pd

from portfolio_engine.data.store import DataStore
from portfolio_engine.portfolio.benchmark import CompositeBenchmarkSpec
from portfolio_engine.portfolio.mandate import (
    ComplianceReport,
    MandateDrift,
    MandateRules,
    UcitsMode,
    check_mandate_compliance,
    compute_portfolio_drift,
)


@dataclass(frozen=True, slots=True)
class ManagedPosition:
    """Live holding in an individual instrument."""

    symbol: str
    quantity: float
    average_cost: float
    current_price: float = 0.0
    market_value: float = 0.0
    current_weight: float = 0.0


@dataclass(frozen=True, slots=True)
class ManagedPortfolio:
    """Metadata and mandate configuration for an active or profile fund."""

    portfolio_id: str
    name: str
    strategy_type: str  # 'passive', 'semi_active', 'active'
    base_currency: str
    initial_cash: float
    current_cash: float
    benchmark_spec: CompositeBenchmarkSpec
    mandate_rules: MandateRules
    target_weights: dict[str, float]
    created_at: datetime
    status: str = "ACTIVE"

    def to_dict(self) -> dict[str, Any]:
        return {
            "portfolio_id": self.portfolio_id,
            "name": self.name,
            "strategy_type": self.strategy_type,
            "base_currency": self.base_currency,
            "initial_cash": self.initial_cash,
            "current_cash": self.current_cash,
            "benchmark_spec": self.benchmark_spec.to_dict(),
            "mandate_rules": asdict(self.mandate_rules),
            "target_weights": self.target_weights,
            "created_at": self.created_at.isoformat(),
            "status": self.status,
        }


@dataclass(frozen=True, slots=True)
class PortfolioStatus:
    """Point-in-time portfolio valuation, risk exposures, and compliance report."""

    portfolio_id: str
    name: str
    as_of_date: str
    nav: float
    cash: float
    invested_value: float
    positions: list[ManagedPosition]
    target_weights: dict[str, float]
    current_weights: dict[str, float]
    drifts: list[MandateDrift]
    compliance: ComplianceReport
    alerts: list[str]


@dataclass(frozen=True, slots=True)
class OrderRecord:
    """Historical executed order transaction."""

    order_id: str
    portfolio_id: str
    timestamp: datetime
    symbol: str
    side: Literal["BUY", "SELL"]
    quantity: float
    price: float
    fees: float
    rationale: str


@dataclass(frozen=True, slots=True)
class DecisionLogRecord:
    """Immutable management rationale logged for portfolio oversight."""

    log_id: str
    portfolio_id: str
    timestamp: datetime
    author: str
    event_type: str
    summary: str
    rationale: str
    macro_context: dict[str, Any] = field(default_factory=dict)


def _rules_from_dict(d: dict[str, Any]) -> MandateRules:
    ucits_val = d.get("ucits_mode", "etf_cis")
    ucits_mode = UcitsMode(ucits_val) if isinstance(ucits_val, str) else UcitsMode.ETF_CIS
    return MandateRules(
        ucits_mode=ucits_mode,
        max_single_weight=float(d.get("max_single_weight", 0.20)),
        min_cash_pct=float(d.get("min_cash_pct", 0.02)),
        max_cash_pct=float(d.get("max_cash_pct", 0.25)),
        max_equity_pct=d.get("max_equity_pct"),
        min_equity_pct=d.get("min_equity_pct"),
        max_fixed_income_pct=d.get("max_fixed_income_pct"),
        min_fixed_income_pct=d.get("min_fixed_income_pct"),
        target_volatility=d.get("target_volatility"),
        max_volatility=d.get("max_volatility"),
        max_drawdown_limit=d.get("max_drawdown_limit"),
        drift_tolerance_pct=float(d.get("drift_tolerance_pct", 0.03)),
    )


def create_managed_portfolio(
    store: DataStore,
    name: str,
    strategy_type: str,
    initial_cash: float,
    target_weights: Mapping[str, float],
    benchmark: str | CompositeBenchmarkSpec | dict[str, Any],
    mandate_rules: MandateRules | None = None,
    base_currency: str = "EUR",
    portfolio_id: str | None = None,
    execute_initial_allocation: bool = True,
    as_of_date: str | None = None,
) -> ManagedPortfolio:
    """Create and persist a new fund or profile portfolio in DuckDB.

    Parameters:
        store: Target DataStore instance.
        name: Fund or mandate name (e.g. 'Fonds Actions US' or 'Profil Équilibré 60/40').
        strategy_type: 'passive', 'semi_active', or 'active'.
        initial_cash: Initial funding capital (e.g. 100_000.0).
        target_weights: Target allocation dictionary (symbols -> weights summing to 1.0).
        benchmark: Benchmark symbol (e.g. 'SPY') or CompositeBenchmarkSpec.
        mandate_rules: Mandate and UCITS rules (defaults to standard ETF CIS 20% cap).
        base_currency: Portfolio currency (default: 'EUR').
        portfolio_id: Optional deterministic ID (generates UUID if None).
        execute_initial_allocation: Whether to immediately purchase target positions at current prices.
    """
    pid = portfolio_id or f"port_{uuid.uuid4().hex[:10]}"
    rules = mandate_rules or MandateRules()

    # Benchmark spec
    if isinstance(benchmark, str):
        bench_spec = CompositeBenchmarkSpec(
            name=benchmark,
            components={benchmark: 1.0},
            rebalance_frequency="none",
        )
    elif isinstance(benchmark, dict):
        bench_spec = CompositeBenchmarkSpec.from_dict(benchmark)
    else:
        bench_spec = benchmark

    clean_targets = {s.strip().upper(): float(w) for s, w in target_weights.items()}

    # Compliance check on initial target weights
    compliance = check_mandate_compliance(clean_targets, rules)
    if not compliance.is_compliant:
        breach_msgs = "; ".join(b.message for b in compliance.breaches)
        raise ValueError(f"Allocation cible non conforme au mandat : {breach_msgs}")

    now = datetime.now(UTC)

    store._conn.execute(
        """
        INSERT INTO managed_portfolios (
            portfolio_id, name, strategy_type, base_currency, initial_cash, current_cash,
            benchmark_spec, mandate_rules, target_weights, created_at, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            pid,
            name,
            strategy_type,
            base_currency.upper(),
            float(initial_cash),
            float(initial_cash),
            json.dumps(bench_spec.to_dict()),
            json.dumps(asdict(rules)),
            json.dumps(clean_targets),
            now,
            "ACTIVE",
        ],
    )

    port = ManagedPortfolio(
        portfolio_id=pid,
        name=name,
        strategy_type=strategy_type,
        base_currency=base_currency.upper(),
        initial_cash=float(initial_cash),
        current_cash=float(initial_cash),
        benchmark_spec=bench_spec,
        mandate_rules=rules,
        target_weights=clean_targets,
        created_at=now,
        status="ACTIVE",
    )

    # Initial decision log
    record_decision_log(
        store=store,
        portfolio_id=pid,
        event_type="creation",
        summary=f"Création du portefeuille {name} avec un capital initial de {initial_cash:,.2f} {base_currency}.",
        rationale=f"Lancement de la stratégie {strategy_type}. Benchmark : {bench_spec.name}.",
        author="system",
    )

    # Initial NAV entry
    store._conn.execute(
        """
        INSERT INTO managed_portfolio_nav_history (
            portfolio_id, timestamp, nav, cash, invested_value, daily_return
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        [pid, now, float(initial_cash), float(initial_cash), 0.0, 0.0],
    )

    if execute_initial_allocation:
        execute_portfolio_rebalance(
            store=store,
            portfolio_id=pid,
            new_target_weights=clean_targets,
            rationale="Mise en place de l'allocation stratégique initiale.",
            author="system",
            as_of_date=as_of_date,
        )

    return port


def get_managed_portfolio(store: DataStore, portfolio_id: str) -> ManagedPortfolio | None:
    """Retrieve managed portfolio record from store."""
    row = store._conn.execute(
        """
        SELECT portfolio_id, name, strategy_type, base_currency, initial_cash, current_cash,
               benchmark_spec, mandate_rules, target_weights, created_at, status
        FROM managed_portfolios
        WHERE portfolio_id = ?
        """,
        [portfolio_id],
    ).fetchone()

    if not row:
        return None

    bench_dict = json.loads(row[6])
    rules_dict = json.loads(row[7])
    target_weights = json.loads(row[8])

    return ManagedPortfolio(
        portfolio_id=row[0],
        name=row[1],
        strategy_type=row[2],
        base_currency=row[3],
        initial_cash=float(row[4]),
        current_cash=float(row[5]),
        benchmark_spec=CompositeBenchmarkSpec.from_dict(bench_dict),
        mandate_rules=_rules_from_dict(rules_dict),
        target_weights=target_weights,
        created_at=row[9],
        status=row[10],
    )


def list_managed_portfolios(store: DataStore) -> list[ManagedPortfolio]:
    """List all registered managed portfolios."""
    rows = store._conn.execute(
        """
        SELECT portfolio_id, name, strategy_type, base_currency, initial_cash, current_cash,
               benchmark_spec, mandate_rules, target_weights, created_at, status
        FROM managed_portfolios
        ORDER BY created_at DESC
        """
    ).fetchall()

    ports: list[ManagedPortfolio] = []
    for r in rows:
        bench_dict = json.loads(r[6])
        rules_dict = json.loads(r[7])
        target_weights = json.loads(r[8])
        ports.append(
            ManagedPortfolio(
                portfolio_id=r[0],
                name=r[1],
                strategy_type=r[2],
                base_currency=r[3],
                initial_cash=float(r[4]),
                current_cash=float(r[5]),
                benchmark_spec=CompositeBenchmarkSpec.from_dict(bench_dict),
                mandate_rules=_rules_from_dict(rules_dict),
                target_weights=target_weights,
                created_at=r[9],
                status=r[10],
            )
        )
    return ports


def record_decision_log(
    store: DataStore,
    portfolio_id: str,
    event_type: str,
    summary: str,
    rationale: str = "",
    author: str = "ai_agent",
    macro_context: dict[str, Any] | None = None,
) -> DecisionLogRecord:
    """Record an immutable investment thesis or operational decision log."""
    log_id = f"log_{uuid.uuid4().hex[:12]}"
    now = datetime.now(UTC)
    ctx_json = json.dumps(macro_context or {})

    store._conn.execute(
        """
        INSERT INTO managed_portfolio_decision_logs (
            log_id, portfolio_id, timestamp, author, event_type, summary, rationale, macro_context
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [log_id, portfolio_id, now, author, event_type, summary, rationale, ctx_json],
    )

    return DecisionLogRecord(
        log_id=log_id,
        portfolio_id=portfolio_id,
        timestamp=now,
        author=author,
        event_type=event_type,
        summary=summary,
        rationale=rationale,
        macro_context=macro_context or {},
    )


def get_decision_logs(store: DataStore, portfolio_id: str) -> list[DecisionLogRecord]:
    """Retrieve chronological decision log history for a portfolio."""
    rows = store._conn.execute(
        """
        SELECT log_id, portfolio_id, timestamp, author, event_type, summary, rationale, macro_context
        FROM managed_portfolio_decision_logs
        WHERE portfolio_id = ?
        ORDER BY timestamp DESC
        """,
        [portfolio_id],
    ).fetchall()

    return [
        DecisionLogRecord(
            log_id=r[0],
            portfolio_id=r[1],
            timestamp=r[2],
            author=r[3],
            event_type=r[4],
            summary=r[5],
            rationale=r[6] or "",
            macro_context=json.loads(r[7]) if r[7] else {},
        )
        for r in rows
    ]


def _get_latest_price(store: DataStore, symbol: str, as_of: str | None = None) -> float:
    """Helper to query latest available price from market_bars in store."""
    clean_sym = symbol.strip().upper()
    if as_of:
        row = store._conn.execute(
            """
            SELECT close FROM market_bars
            WHERE symbol = ? AND timestamp <= ?
            ORDER BY timestamp DESC LIMIT 1
            """,
            [clean_sym, as_of],
        ).fetchone()
    else:
        row = store._conn.execute(
            """
            SELECT close FROM market_bars
            WHERE symbol = ?
            ORDER BY timestamp DESC LIMIT 1
            """,
            [clean_sym],
        ).fetchone()

    if row and row[0] is not None and row[0] > 0.0:
        return float(row[0])
    return 100.0  # fallback unit price if offline mock


def get_portfolio_live_status(
    store: DataStore,
    portfolio_id: str,
    as_of_date: str | None = None,
) -> PortfolioStatus:
    """Compute live point-in-time valuation, holdings, drift, and mandate compliance."""
    port = get_managed_portfolio(store, portfolio_id)
    if not port:
        raise ValueError(f"Managed portfolio '{portfolio_id}' not found.")

    # 1. Fetch raw positions
    rows = store._conn.execute(
        """
        SELECT symbol, quantity, average_cost FROM managed_portfolio_positions
        WHERE portfolio_id = ? AND quantity > 0
        """,
        [portfolio_id],
    ).fetchall()

    holdings: list[ManagedPosition] = []
    invested_value = 0.0

    for r in rows:
        sym = r[0]
        qty = float(r[1])
        avg_cost = float(r[2])
        px = _get_latest_price(store, sym, as_of=as_of_date)
        mkt_val = qty * px
        invested_value += mkt_val
        holdings.append(
            ManagedPosition(
                symbol=sym,
                quantity=qty,
                average_cost=avg_cost,
                current_price=px,
                market_value=mkt_val,
            )
        )

    nav = invested_value + port.current_cash
    current_weights: dict[str, float] = {}

    if nav > 0.0:
        for i, pos in enumerate(holdings):
            w = pos.market_value / nav
            holdings[i] = ManagedPosition(
                symbol=pos.symbol,
                quantity=pos.quantity,
                average_cost=pos.average_cost,
                current_price=pos.current_price,
                market_value=pos.market_value,
                current_weight=w,
            )
            current_weights[pos.symbol] = w
        current_weights["CASH"] = port.current_cash / nav
    else:
        current_weights["CASH"] = 1.0

    # 2. Compute drift vs target weights
    drifts = compute_portfolio_drift(
        current_weights=current_weights,
        target_weights=port.target_weights,
        tolerance_pct=port.mandate_rules.drift_tolerance_pct,
    )

    # 3. Compliance check
    compliance = check_mandate_compliance(current_weights, port.mandate_rules)

    # 4. Generate alerts
    alerts: list[str] = []
    for d in drifts:
        if d.is_exceeded:
            alerts.append(
                f"Dérive sur {d.symbol} : {d.current_weight:.1%} vs cible {d.target_weight:.1%} "
                f"(écart {d.drift_pct:+.1%}). Action suggérée : {d.rebalance_direction}."
            )
    for b in compliance.breaches:
        alerts.append(f"VIOLATION MANDAT : {b.message}")
    for w in compliance.warnings:
        alerts.append(f"AVERTISSEMENT : {w.message}")

    today_str = as_of_date or datetime.now(UTC).strftime("%Y-%m-%d")

    return PortfolioStatus(
        portfolio_id=port.portfolio_id,
        name=port.name,
        as_of_date=today_str,
        nav=nav,
        cash=port.current_cash,
        invested_value=invested_value,
        positions=holdings,
        target_weights=port.target_weights,
        current_weights=current_weights,
        drifts=drifts,
        compliance=compliance,
        alerts=alerts,
    )


def execute_portfolio_rebalance(
    store: DataStore,
    portfolio_id: str,
    new_target_weights: Mapping[str, float],
    rationale: str,
    author: str = "ai_agent",
    macro_context: dict[str, Any] | None = None,
    fee_bps: float = 5.0,  # 5 bps transaction friction
    as_of_date: str | None = None,
) -> tuple[PortfolioStatus, list[OrderRecord]]:
    """Execute allocation rebalancing: creates orders, updates positions, and logs rationale.

    Parameters:
        store: Target DataStore instance.
        portfolio_id: Portfolio identifier.
        new_target_weights: Desired target weight distribution.
        rationale: Mandatory managerial or macro reasoning for the trade.
        author: Who initiated the rebalance ('ai_agent', 'user', 'rebalance_engine').
        macro_context: Optional macro state dictionary to attach to audit record.
        fee_bps: Execution fee in basis points.
        as_of_date: Execution date string.

    Returns:
        Tuple of (updated PortfolioStatus, list of executed OrderRecords).
    """
    port = get_managed_portfolio(store, portfolio_id)
    if not port:
        raise ValueError(f"Managed portfolio '{portfolio_id}' not found.")

    clean_targets = {s.strip().upper(): float(w) for s, w in new_target_weights.items()}

    # Compliance pre-trade check
    compliance = check_mandate_compliance(clean_targets, port.mandate_rules)
    if not compliance.is_compliant:
        breach_msgs = "; ".join(b.message for b in compliance.breaches)
        raise ValueError(f"Ordre rejeté : nouvelle allocation non conforme aux règles de mandat : {breach_msgs}")

    # Current status & NAV
    status_before = get_portfolio_live_status(store, portfolio_id, as_of_date=as_of_date)
    current_nav = status_before.nav
    if current_nav <= 0.0:
        raise ValueError("Cannot rebalance a portfolio with zero or negative NAV.")

    now = datetime.now(UTC)
    current_positions = {p.symbol: p for p in status_before.positions}
    current_cash = status_before.cash

    all_symbols = set(clean_targets.keys()).union(current_positions.keys())
    risky_symbols = [s for s in all_symbols if s.upper() not in {"CASH", "USD", "EUR"}]

    executed_orders: list[OrderRecord] = []

    # First pass: Execute SELLS to liberate cash
    for sym in risky_symbols:
        tgt_w = clean_targets.get(sym, 0.0)
        tgt_val = current_nav * tgt_w
        px = _get_latest_price(store, sym, as_of=as_of_date)
        cur_pos = current_positions.get(sym)
        cur_qty = cur_pos.quantity if cur_pos else 0.0
        cur_val = cur_qty * px

        diff_val = tgt_val - cur_val

        if diff_val < -1.0:  # Sell needed
            sell_qty = abs(diff_val) / px
            sell_qty = min(sell_qty, cur_qty)
            gross_proceeds = sell_qty * px
            fee = gross_proceeds * (fee_bps / 10_000.0)
            net_proceeds = gross_proceeds - fee

            current_cash += net_proceeds
            new_qty = cur_qty - sell_qty

            order_id = f"ord_{uuid.uuid4().hex[:10]}"
            order = OrderRecord(
                order_id=order_id,
                portfolio_id=portfolio_id,
                timestamp=now,
                symbol=sym,
                side="SELL",
                quantity=sell_qty,
                price=px,
                fees=fee,
                rationale=rationale,
            )
            executed_orders.append(order)

            # Record order in store
            store._conn.execute(
                """
                INSERT INTO managed_portfolio_orders (
                    order_id, portfolio_id, timestamp, symbol, side, quantity, price, fees, rationale
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [order_id, portfolio_id, now, sym, "SELL", sell_qty, px, fee, rationale],
            )

            # Update position
            if new_qty > 1e-6:
                store._conn.execute(
                    """
                    INSERT OR REPLACE INTO managed_portfolio_positions (
                        portfolio_id, symbol, quantity, average_cost, updated_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    [portfolio_id, sym, new_qty, cur_pos.average_cost if cur_pos else px, now],
                )
            else:
                store._conn.execute(
                    """
                    DELETE FROM managed_portfolio_positions
                    WHERE portfolio_id = ? AND symbol = ?
                    """,
                    [portfolio_id, sym],
                )

    # Second pass: Execute BUYS with available cash
    for sym in risky_symbols:
        tgt_w = clean_targets.get(sym, 0.0)
        tgt_val = current_nav * tgt_w
        px = _get_latest_price(store, sym, as_of=as_of_date)
        cur_pos = current_positions.get(sym)
        cur_qty = cur_pos.quantity if cur_pos else 0.0
        cur_val = cur_qty * px

        diff_val = tgt_val - cur_val

        if diff_val > 1.0:  # Buy needed
            gross_buy = diff_val
            fee = gross_buy * (fee_bps / 10_000.0)
            total_required = gross_buy + fee

            if total_required > current_cash:
                gross_buy = max(0.0, current_cash - fee)
                fee = gross_buy * (fee_bps / 10_000.0)

            if gross_buy > 1.0:
                buy_qty = gross_buy / px
                current_cash -= (gross_buy + fee)

                order_id = f"ord_{uuid.uuid4().hex[:10]}"
                order = OrderRecord(
                    order_id=order_id,
                    portfolio_id=portfolio_id,
                    timestamp=now,
                    symbol=sym,
                    side="BUY",
                    quantity=buy_qty,
                    price=px,
                    fees=fee,
                    rationale=rationale,
                )
                executed_orders.append(order)

                store._conn.execute(
                    """
                    INSERT INTO managed_portfolio_orders (
                        order_id, portfolio_id, timestamp, symbol, side, quantity, price, fees, rationale
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [order_id, portfolio_id, now, sym, "BUY", buy_qty, px, fee, rationale],
                )

                old_qty = cur_pos.quantity if cur_pos else 0.0
                old_cost = cur_pos.average_cost if cur_pos else px
                new_qty = old_qty + buy_qty
                new_avg_cost = ((old_qty * old_cost) + (buy_qty * px)) / new_qty if new_qty > 0 else px

                store._conn.execute(
                    """
                    INSERT OR REPLACE INTO managed_portfolio_positions (
                        portfolio_id, symbol, quantity, average_cost, updated_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    [portfolio_id, sym, new_qty, new_avg_cost, now],
                )

    # Update portfolio target weights & cash in DuckDB
    store._conn.execute(
        """
        UPDATE managed_portfolios
        SET current_cash = ?, target_weights = ?
        WHERE portfolio_id = ?
        """,
        [float(current_cash), json.dumps(clean_targets), portfolio_id],
    )

    # Log the decision
    symbols_affected = ", ".join(f"{o.side} {o.quantity:.2f} {o.symbol}" for o in executed_orders)
    summary_text = (
        f"Rééquilibrage exécuté : {len(executed_orders)} ordre(s) ({symbols_affected})."
        if executed_orders
        else "Rééquilibrage validé sans ordre requis."
    )

    record_decision_log(
        store=store,
        portfolio_id=portfolio_id,
        event_type="rebalance",
        summary=summary_text,
        rationale=rationale,
        author=author,
        macro_context=macro_context,
    )

    # New status after rebalance
    status_after = get_portfolio_live_status(store, portfolio_id, as_of_date=as_of_date)

    # Append NAV entry
    store._conn.execute(
        """
        INSERT OR REPLACE INTO managed_portfolio_nav_history (
            portfolio_id, timestamp, nav, cash, invested_value, daily_return
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        [
            portfolio_id,
            now,
            status_after.nav,
            status_after.cash,
            status_after.invested_value,
            0.0,
        ],
    )

    return status_after, executed_orders
