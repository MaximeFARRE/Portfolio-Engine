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
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from portfolio_engine.data.store import DataStore
else:
    DataStore = Any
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


class DecisionTrigger(StrEnum):
    """Taxonomy of operational and algorithmic triggers for portfolio trades."""

    AI_DISCRETIONARY = "ai_discretionary"
    STRATEGY_SCHEDULED = "strategy_scheduled"
    STRATEGY_DRIFT_BREACH = "strategy_drift_breach"
    STRATEGY_RISK_BREACH = "strategy_risk_breach"
    STRATEGY_REGIME_CHANGE = "strategy_regime_change"
    STRATEGY_SIGNAL = "strategy_signal"
    CASH_INFLOW_OUTFLOW = "cash_inflow_outflow"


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
    trigger_type: str = DecisionTrigger.AI_DISCRETIONARY
    log_id: str | None = None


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
    trigger_type: str = DecisionTrigger.AI_DISCRETIONARY
    trigger_details: dict[str, Any] = field(default_factory=dict)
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
    elif isinstance(benchmark, CompositeBenchmarkSpec):
        bench_spec = benchmark
    else:
        bench_spec = CompositeBenchmarkSpec(
            name="Cash Benchmark",
            components={"CASH": 1.0},
            rebalance_frequency="none",
        )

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
    rationale: str,
    author: str = "ai_agent",
    trigger_type: str | DecisionTrigger = DecisionTrigger.AI_DISCRETIONARY,
    trigger_details: dict[str, Any] | None = None,
    macro_context: dict[str, Any] | None = None,
    log_id: str | None = None,
) -> DecisionLogRecord:
    """Record an immutable investment thesis or operational decision log."""
    clean_rationale = (rationale or "").strip()
    if len(clean_rationale) < 10:
        raise ValueError(
            "Un motif d'opération (rationale) d'au moins 10 caractères est obligatoire pour l'audit réglementaire et la traçabilité des décisions."
        )

    lid = log_id or f"log_{uuid.uuid4().hex[:12]}"
    now = datetime.now(UTC)
    ctx_json = json.dumps(macro_context or {})
    trig_str = str(trigger_type)
    trig_details_json = json.dumps(trigger_details or {})

    store._conn.execute(
        """
        INSERT INTO managed_portfolio_decision_logs (
            log_id, portfolio_id, timestamp, author, event_type, trigger_type, summary, rationale, macro_context, trigger_details
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [lid, portfolio_id, now, author, event_type, trig_str, summary, clean_rationale, ctx_json, trig_details_json],
    )

    return DecisionLogRecord(
        log_id=lid,
        portfolio_id=portfolio_id,
        timestamp=now,
        author=author,
        event_type=event_type,
        summary=summary,
        rationale=clean_rationale,
        trigger_type=trig_str,
        trigger_details=trigger_details or {},
        macro_context=macro_context or {},
    )


def get_decision_logs(store: DataStore, portfolio_id: str) -> list[DecisionLogRecord]:
    """Retrieve chronological decision log history for a portfolio."""
    rows = store._conn.execute(
        """
        SELECT log_id, portfolio_id, timestamp, author, event_type, trigger_type, summary, rationale, macro_context, trigger_details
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
            trigger_type=r[5] or DecisionTrigger.AI_DISCRETIONARY,
            summary=r[6],
            rationale=r[7] or "",
            macro_context=json.loads(r[8]) if r[8] else {},
            trigger_details=json.loads(r[9]) if r[9] else {},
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
    trigger_type: str | DecisionTrigger = DecisionTrigger.AI_DISCRETIONARY,
    trigger_details: dict[str, Any] | None = None,
    macro_context: dict[str, Any] | None = None,
    fee_bps: float = 5.0,  # 5 bps transaction friction
    as_of_date: str | None = None,
) -> tuple[PortfolioStatus, list[OrderRecord]]:
    """Execute allocation rebalancing: creates orders, updates positions, and logs rationale.

    Parameters:
        store: Target DataStore instance.
        portfolio_id: Portfolio identifier.
        new_target_weights: Desired target weight distribution.
        rationale: Mandatory managerial or macro reasoning for the trade (min 10 characters).
        author: Who initiated the rebalance ('ai_agent', 'user', 'rebalance_engine').
        trigger_type: Trigger type classification (DecisionTrigger).
        trigger_details: Optional details about what triggered the rebalance.
        macro_context: Optional macro state dictionary to attach to audit record.
        fee_bps: Execution fee in basis points.
        as_of_date: Execution date string.

    Returns:
        Tuple of (updated PortfolioStatus, list of executed OrderRecords).
    """
    clean_rationale = (rationale or "").strip()
    if len(clean_rationale) < 10:
        raise ValueError(
            "Un motif d'opération (rationale) d'au moins 10 caractères est obligatoire pour l'audit réglementaire et la traçabilité des décisions."
        )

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
    rebal_log_id = f"log_{uuid.uuid4().hex[:12]}"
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
                rationale=clean_rationale,
                trigger_type=str(trigger_type),
                log_id=rebal_log_id,
            )
            executed_orders.append(order)

            # Record order in store
            store._conn.execute(
                """
                INSERT INTO managed_portfolio_orders (
                    order_id, portfolio_id, timestamp, symbol, side, quantity, price, fees, rationale, trigger_type, log_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [order_id, portfolio_id, now, sym, "SELL", sell_qty, px, fee, clean_rationale, str(trigger_type), rebal_log_id],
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
                    rationale=clean_rationale,
                    trigger_type=str(trigger_type),
                    log_id=rebal_log_id,
                )
                executed_orders.append(order)

                store._conn.execute(
                    """
                    INSERT INTO managed_portfolio_orders (
                        order_id, portfolio_id, timestamp, symbol, side, quantity, price, fees, rationale, trigger_type, log_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [order_id, portfolio_id, now, sym, "BUY", buy_qty, px, fee, clean_rationale, str(trigger_type), rebal_log_id],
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
        rationale=clean_rationale,
        author=author,
        trigger_type=trigger_type,
        trigger_details=trigger_details or {},
        macro_context=macro_context,
        log_id=rebal_log_id,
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


def execute_fund_trade(
    store: DataStore,
    portfolio_id: str,
    symbol: str,
    side: Literal["BUY", "SELL"],
    amount: float | None = None,
    quantity: float | None = None,
    rationale: str = "",
    trigger_type: str | DecisionTrigger = DecisionTrigger.AI_DISCRETIONARY,
    trigger_details: dict[str, Any] | None = None,
    author: str = "ai_agent",
    fee_bps: float = 5.0,
    as_of_date: str | None = None,
) -> tuple[PortfolioStatus, OrderRecord, DecisionLogRecord]:
    """Execute a single BUY or SELL order with pre-trade UCITS mandate check and decision logging.

    Parameters:
        store: Target DataStore instance.
        portfolio_id: Portfolio identifier.
        symbol: Ticker symbol to trade.
        side: "BUY" or "SELL".
        amount: Notional amount in base currency (optional if quantity provided).
        quantity: Share / unit quantity (optional if amount provided).
        rationale: Mandatory managerial or macro justification (min 10 characters).
        trigger_type: Operational or strategy trigger.
        trigger_details: Context dictionary describing the trigger.
        author: Who initiated the trade ('ai_agent', 'manager', 'strategy').
        fee_bps: Execution fee in bps.
        as_of_date: Date string.

    Returns:
        Tuple of (updated PortfolioStatus, executed OrderRecord, recorded DecisionLogRecord).
    """
    clean_rationale = (rationale or "").strip()
    if len(clean_rationale) < 10:
        raise ValueError(
            "Un motif d'opération (rationale) d'au moins 10 caractères est obligatoire pour l'audit réglementaire et la traçabilité des décisions."
        )

    port = get_managed_portfolio(store, portfolio_id)
    if not port:
        raise ValueError(f"Managed portfolio '{portfolio_id}' not found.")

    clean_sym = symbol.strip().upper()
    if clean_sym in {"CASH", "USD", "EUR"}:
        raise ValueError("Cannot trade cash via market order. Use adjust_fund_cash for cash flows.")

    status_before = get_portfolio_live_status(store, portfolio_id, as_of_date=as_of_date)
    px = _get_latest_price(store, clean_sym, as_of=as_of_date)
    if px <= 0:
        raise ValueError(f"Invalid price {px} for symbol {clean_sym}")

    if quantity is not None and quantity > 0:
        trade_qty = float(quantity)
        trade_amt = trade_qty * px
    elif amount is not None and amount > 0:
        trade_amt = float(amount)
        trade_qty = trade_amt / px
    else:
        raise ValueError("Either amount or quantity must be strictly positive.")

    fees = trade_amt * (fee_bps / 10_000.0)
    current_cash = status_before.cash
    current_positions = {p.symbol: p for p in status_before.positions}
    cur_pos = current_positions.get(clean_sym)
    cur_qty = cur_pos.quantity if cur_pos else 0.0

    now = datetime.now(UTC)
    log_id = f"log_{uuid.uuid4().hex[:12]}"
    order_id = f"ord_{uuid.uuid4().hex[:10]}"

    if side.upper() == "BUY":
        total_required = trade_amt + fees
        if total_required > current_cash:
            raise ValueError(
                f"Fonds insuffisants en trésorerie : besoin de {total_required:,.2f} {port.base_currency} "
                f"mais trésorerie disponible = {current_cash:,.2f} {port.base_currency}."
            )
        new_qty = cur_qty + trade_qty
        new_cash = current_cash - total_required

        # Pre-trade simulated mandate compliance
        sim_pos_val = {p.symbol: p.quantity * _get_latest_price(store, p.symbol, as_of=as_of_date) for p in status_before.positions}
        sim_pos_val[clean_sym] = new_qty * px
        sim_nav = sum(sim_pos_val.values()) + new_cash
        sim_weights = {s: v / sim_nav for s, v in sim_pos_val.items()}
        sim_weights["CASH"] = new_cash / sim_nav

        compliance = check_mandate_compliance(sim_weights, port.mandate_rules)
        if not compliance.is_compliant:
            breach_msgs = "; ".join(b.message for b in compliance.breaches)
            raise ValueError(f"Ordre d'achat rejeté : violation des règles de mandat : {breach_msgs}")

        # Execute BUY
        old_cost = cur_pos.average_cost if cur_pos else px
        new_avg_cost = ((cur_qty * old_cost) + (trade_qty * px)) / new_qty

        store._conn.execute(
            """
            INSERT OR REPLACE INTO managed_portfolio_positions (
                portfolio_id, symbol, quantity, average_cost, updated_at
            ) VALUES (?, ?, ?, ?, ?)
            """,
            [portfolio_id, clean_sym, new_qty, new_avg_cost, now],
        )

    elif side.upper() == "SELL":
        if trade_qty > cur_qty + 1e-6:
            raise ValueError(
                f"Quantité insuffisante en portefeuille pour vendre {trade_qty:.4f} {clean_sym} "
                f"(position actuelle = {cur_qty:.4f})."
            )
        trade_qty = min(trade_qty, cur_qty)
        trade_amt = trade_qty * px
        fees = trade_amt * (fee_bps / 10_000.0)
        net_proceeds = trade_amt - fees
        new_qty = cur_qty - trade_qty
        new_cash = current_cash + net_proceeds

        # Pre-trade simulated compliance check
        sim_pos_val = {p.symbol: p.quantity * _get_latest_price(store, p.symbol, as_of=as_of_date) for p in status_before.positions}
        if new_qty > 1e-6:
            sim_pos_val[clean_sym] = new_qty * px
        else:
            sim_pos_val.pop(clean_sym, None)
        sim_nav = sum(sim_pos_val.values()) + new_cash
        sim_weights = {s: v / sim_nav for s, v in sim_pos_val.items()}
        sim_weights["CASH"] = new_cash / sim_nav

        compliance = check_mandate_compliance(sim_weights, port.mandate_rules)
        if not compliance.is_compliant:
            breach_msgs = "; ".join(b.message for b in compliance.breaches)
            raise ValueError(f"Ordre de vente rejeté : violation des règles de mandat : {breach_msgs}")

        # Execute SELL
        if new_qty > 1e-6:
            store._conn.execute(
                """
                INSERT OR REPLACE INTO managed_portfolio_positions (
                    portfolio_id, symbol, quantity, average_cost, updated_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                [portfolio_id, clean_sym, new_qty, cur_pos.average_cost if cur_pos else px, now],
            )
        else:
            store._conn.execute(
                """
                DELETE FROM managed_portfolio_positions
                WHERE portfolio_id = ? AND symbol = ?
                """,
                [portfolio_id, clean_sym],
            )
    else:
        raise ValueError(f"Invalid side: {side}. Must be 'BUY' or 'SELL'.")

    # Update cash
    store._conn.execute(
        """
        UPDATE managed_portfolios
        SET current_cash = ?
        WHERE portfolio_id = ?
        """,
        [float(new_cash), portfolio_id],
    )

    # Insert order
    order = OrderRecord(
        order_id=order_id,
        portfolio_id=portfolio_id,
        timestamp=now,
        symbol=clean_sym,
        side=side.upper(),
        quantity=trade_qty,
        price=px,
        fees=fees,
        rationale=clean_rationale,
        trigger_type=str(trigger_type),
        log_id=log_id,
    )
    store._conn.execute(
        """
        INSERT INTO managed_portfolio_orders (
            order_id, portfolio_id, timestamp, symbol, side, quantity, price, fees, rationale, trigger_type, log_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [order_id, portfolio_id, now, clean_sym, side.upper(), trade_qty, px, fees, clean_rationale, str(trigger_type), log_id],
    )

    # Insert decision log
    summary_text = f"Ordre {side.upper()} de {trade_qty:.2f} {clean_sym} à {px:.2f} {port.base_currency} ({trade_amt:,.2f} {port.base_currency})."
    dec_log = record_decision_log(
        store=store,
        portfolio_id=portfolio_id,
        event_type="trade",
        summary=summary_text,
        rationale=clean_rationale,
        author=author,
        trigger_type=trigger_type,
        trigger_details=trigger_details or {"symbol": clean_sym, "side": side.upper(), "quantity": trade_qty, "price": px},
        log_id=log_id,
    )

    # Refresh live status and NAV
    status_after = get_portfolio_live_status(store, portfolio_id, as_of_date=as_of_date)
    store._conn.execute(
        """
        INSERT OR REPLACE INTO managed_portfolio_nav_history (
            portfolio_id, timestamp, nav, cash, invested_value, daily_return
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        [portfolio_id, now, status_after.nav, status_after.cash, status_after.invested_value, 0.0],
    )

    return status_after, order, dec_log


def adjust_fund_cash(
    store: DataStore,
    portfolio_id: str,
    amount: float,
    rationale: str,
    author: str = "user",
    as_of_date: str | None = None,
) -> tuple[PortfolioStatus, DecisionLogRecord]:
    """Execute capital deposit (>0) or withdrawal (<0) with mandatory decision audit log."""
    clean_rationale = (rationale or "").strip()
    if len(clean_rationale) < 10:
        raise ValueError(
            "Un motif d'opération (rationale) d'au moins 10 caractères est obligatoire pour l'audit réglementaire et la traçabilité des décisions."
        )

    port = get_managed_portfolio(store, portfolio_id)
    if not port:
        raise ValueError(f"Managed portfolio '{portfolio_id}' not found.")

    if abs(amount) < 1e-4:
        raise ValueError("Cash adjustment amount must be non-zero.")

    status_before = get_portfolio_live_status(store, portfolio_id, as_of_date=as_of_date)
    new_cash = status_before.cash + amount
    if new_cash < 0:
        raise ValueError(
            f"Trésorerie insuffisante pour ce retrait : solde actuel = {status_before.cash:,.2f} {port.base_currency}, "
            f"retrait demandé = {abs(amount):,.2f} {port.base_currency}."
        )

    now = datetime.now(UTC)
    store._conn.execute(
        """
        UPDATE managed_portfolios
        SET current_cash = ?
        WHERE portfolio_id = ?
        """,
        [float(new_cash), portfolio_id],
    )

    action_type = "Apport de liquidités" if amount > 0 else "Retrait de liquidités"
    summary_text = f"{action_type} de {abs(amount):,.2f} {port.base_currency} (Trésorerie résultante : {new_cash:,.2f} {port.base_currency})."

    dec_log = record_decision_log(
        store=store,
        portfolio_id=portfolio_id,
        event_type="cash_adjustment",
        summary=summary_text,
        rationale=clean_rationale,
        author=author,
        trigger_type=DecisionTrigger.CASH_INFLOW_OUTFLOW,
        trigger_details={"cash_delta": amount, "previous_cash": status_before.cash, "new_cash": new_cash},
    )

    status_after = get_portfolio_live_status(store, portfolio_id, as_of_date=as_of_date)
    store._conn.execute(
        """
        INSERT OR REPLACE INTO managed_portfolio_nav_history (
            portfolio_id, timestamp, nav, cash, invested_value, daily_return
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        [portfolio_id, now, status_after.nav, status_after.cash, status_after.invested_value, 0.0],
    )

    return status_after, dec_log


@dataclass(frozen=True, slots=True)
class TriggerEvaluation:
    """Diagnostic of potential strategy rebalancing triggers."""

    should_rebalance: bool
    trigger_type: DecisionTrigger | None
    reasons: list[str]
    trigger_details: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "should_rebalance": self.should_rebalance,
            "trigger_type": self.trigger_type.value if self.trigger_type else None,
            "reasons": self.reasons,
            "trigger_details": self.trigger_details,
        }


def evaluate_strategy_rebalance_trigger(
    store: DataStore,
    portfolio_id: str,
    as_of_date: str | None = None,
) -> TriggerEvaluation:
    """Analyze portfolio status to identify any active rebalancing trigger (drift, mandate, risk)."""
    status = get_portfolio_live_status(store, portfolio_id, as_of_date=as_of_date)

    # 1. Check mandate / risk breaches
    if not status.compliance.is_compliant:
        reasons = [b.message for b in status.compliance.breaches]
        return TriggerEvaluation(
            should_rebalance=True,
            trigger_type=DecisionTrigger.STRATEGY_RISK_BREACH,
            reasons=reasons,
            trigger_details={
                "breaches": reasons,
                "warnings": [w.message for w in status.compliance.warnings],
            },
        )

    # 2. Check allocation drift
    exceeded_drifts = [d for d in status.drifts if d.is_exceeded]
    if exceeded_drifts:
        reasons = [
            f"Dérive sur {d.symbol} : {d.current_weight:.1%} vs cible {d.target_weight:.1%} (écart {d.drift_pct:+.1%})"
            for d in exceeded_drifts
        ]
        return TriggerEvaluation(
            should_rebalance=True,
            trigger_type=DecisionTrigger.STRATEGY_DRIFT_BREACH,
            reasons=reasons,
            trigger_details={
                "exceeded_symbols": [d.symbol for d in exceeded_drifts],
                "drifts": {
                    d.symbol: {
                        "current_weight": d.current_weight,
                        "target_weight": d.target_weight,
                        "drift_pct": d.drift_pct,
                    }
                    for d in exceeded_drifts
                },
            },
        )

    return TriggerEvaluation(
        should_rebalance=False,
        trigger_type=None,
        reasons=["Allocation alignée dans les bandes de tolérance. Aucune violation de mandat."],
        trigger_details={},
    )


@dataclass(frozen=True, slots=True)
class DailyNavFixingRecord:
    """End-of-day official valuation record for live portfolio accounting."""

    portfolio_id: str
    date: str
    timestamp: datetime
    nav: float
    cash: float
    invested_value: float
    daily_return: float
    positions_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "portfolio_id": self.portfolio_id,
            "date": self.date,
            "timestamp": self.timestamp.isoformat(),
            "nav": self.nav,
            "cash": self.cash,
            "invested_value": self.invested_value,
            "daily_return": self.daily_return,
            "positions_count": self.positions_count,
        }


def record_daily_nav_fixing(
    store: DataStore,
    portfolio_id: str,
    as_of_date: str | date | datetime | None = None,
) -> DailyNavFixingRecord:
    """Compute and record official end-of-day mark-to-market NAV fixing.

    Calculates current market value of all held positions using latest available prices
    up to as_of_date, adds cash, computes daily percentage change vs previous NAV entry,
    and idempotently records the fixing in managed_portfolio_nav_history.
    """
    port = get_managed_portfolio(store, portfolio_id)
    if not port:
        raise ValueError(f"Managed portfolio '{portfolio_id}' not found.")

    if as_of_date is None:
        target_dt = datetime.now(UTC)
        date_str = target_dt.strftime("%Y-%m-%d")
        fixing_ts = target_dt
    elif isinstance(as_of_date, str):
        date_str = as_of_date[:10]
        parsed = datetime.strptime(date_str, "%Y-%m-%d")
        fixing_ts = datetime(parsed.year, parsed.month, parsed.day, 21, 0, 0, tzinfo=UTC)
    elif isinstance(as_of_date, datetime):
        fixing_ts = as_of_date if as_of_date.tzinfo else as_of_date.replace(tzinfo=UTC)
        date_str = fixing_ts.strftime("%Y-%m-%d")
    elif isinstance(as_of_date, date):
        date_str = as_of_date.strftime("%Y-%m-%d")
        fixing_ts = datetime(as_of_date.year, as_of_date.month, as_of_date.day, 21, 0, 0, tzinfo=UTC)
    else:
        raise ValueError(f"Invalid as_of_date type: {type(as_of_date)}")

    # Compute status and market value of positions at this date
    status = get_portfolio_live_status(store, portfolio_id, as_of_date=date_str)
    nav = float(status.nav)
    cash = float(status.cash)
    invested_val = float(status.invested_value)

    # Find previous NAV entry strictly before this fixing timestamp
    prev_row = store._conn.execute(
        """
        SELECT nav FROM managed_portfolio_nav_history
        WHERE portfolio_id = ? AND timestamp < ?
        ORDER BY timestamp DESC LIMIT 1
        """,
        [portfolio_id, fixing_ts],
    ).fetchone()

    if prev_row and prev_row[0] is not None and float(prev_row[0]) > 0.0:
        prev_nav = float(prev_row[0])
        daily_ret = (nav / prev_nav) - 1.0
    else:
        daily_ret = 0.0

    # Idempotent write to DuckDB
    store._conn.execute(
        """
        INSERT OR REPLACE INTO managed_portfolio_nav_history (
            portfolio_id, timestamp, nav, cash, invested_value, daily_return
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        [portfolio_id, fixing_ts, nav, cash, invested_val, daily_ret],
    )

    return DailyNavFixingRecord(
        portfolio_id=portfolio_id,
        date=date_str,
        timestamp=fixing_ts,
        nav=nav,
        cash=cash,
        invested_value=invested_val,
        daily_return=daily_ret,
        positions_count=len(status.positions),
    )


def record_all_funds_daily_nav_fixing(
    store: DataStore,
    as_of_date: str | date | datetime | None = None,
) -> list[DailyNavFixingRecord]:
    """Execute end-of-day NAV mark-to-market fixing for all active managed funds."""
    ports = list_managed_portfolios(store)
    active_ports = [p for p in ports if p.status == "ACTIVE"]
    records: list[DailyNavFixingRecord] = []
    for p in active_ports:
        rec = record_daily_nav_fixing(store, p.portfolio_id, as_of_date=as_of_date)
        records.append(rec)
    return records


