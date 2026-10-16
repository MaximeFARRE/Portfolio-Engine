"""Portfolio Data Export, Backup Archive and Disaster Recovery Services.

Enables reproducible JSON data bundles for managed portfolios, immutable strategy versions,
positions, daily NAV history, orders, decision audit trails, and live execution runs.
Supports full transactional restoration with rollback on integrity failure.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any

from portfolio_engine.portfolio.benchmark import CompositeBenchmarkSpec
from portfolio_engine.portfolio.mandate import MandateRules, UcitsMode
from portfolio_engine.portfolio.managed import (
    DecisionLogRecord,
    DecisionTrigger,
    ManagedPortfolio,
    OrderRecord,
)
from portfolio_engine.portfolio.storage import (
    LiveRunErrorRecord,
    LiveRunRecord,
    PortfolioStorage,
    as_portfolio_storage,
)
from portfolio_engine.strategies.publication import PublishedStrategyVersion

logger = logging.getLogger(__name__)

CURRENT_BACKUP_SCHEMA_VERSION = "1.0.0"


def compute_bundle_checksum(bundle: dict[str, Any]) -> str:
    """Compute deterministic SHA-256 checksum over the payload content."""
    payload_copy = {k: v for k, v in bundle.items() if k != "checksum"}
    serialized = json.dumps(payload_copy, sort_keys=True, default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def export_portfolio_bundle(
    store: PortfolioStorage,
    portfolio_id: str,
) -> dict[str, Any]:
    """Export a complete self-contained backup bundle for a model portfolio.

    Includes:
    - Portfolio metadata and mandate rules
    - Linked published strategy version
    - Current open positions
    - Historical daily NAV fixings
    - Complete order execution audit trail
    - Immutable decision audit logs
    - Cloud live run history and error diagnostics
    - Factsheet report records
    """
    storage = as_portfolio_storage(store)
    port = storage.get_portfolio(portfolio_id)
    if not port:
        raise ValueError(f"Managed portfolio '{portfolio_id}' not found.")

    # 1. Linked Strategy & Strategy Version
    strategy_record: dict[str, Any] | None = None
    strategy_version_record: dict[str, Any] | None = None
    strategy_version_id = getattr(port, "strategy_version_id", None)
    if strategy_version_id:
        strat_ver = storage.get_strategy_version(strategy_version_id)
        if strat_ver:
            strategy_version_record = strat_ver.to_dict()
            strat_rec = storage.get_strategy_record(strat_ver.strategy_id)
            if strat_rec:
                strategy_record = strat_rec

    # 2. Holdings & Positions
    positions = [
        {
            "symbol": p.symbol,
            "quantity": p.quantity,
            "average_cost": p.average_cost,
        }
        for p in storage.get_positions(portfolio_id)
    ]

    # 3. NAV History
    nav_history = storage.get_nav_history(portfolio_id, limit=5000)

    # 4. Orders
    orders = [
        {
            "order_id": o.order_id,
            "portfolio_id": o.portfolio_id,
            "timestamp": o.timestamp.isoformat(),
            "symbol": o.symbol,
            "side": o.side,
            "quantity": o.quantity,
            "price": o.price,
            "fees": o.fees,
            "rationale": o.rationale,
            "trigger_type": o.trigger_type,
            "log_id": o.log_id,
        }
        for o in storage.get_orders(portfolio_id, limit=5000)
    ]

    # 5. Decision Logs
    decision_logs = [
        {
            "log_id": d.log_id,
            "portfolio_id": d.portfolio_id,
            "timestamp": d.timestamp.isoformat(),
            "author": d.author,
            "event_type": d.event_type,
            "trigger_type": d.trigger_type,
            "summary": d.summary,
            "rationale": d.rationale,
            "macro_context": d.macro_context,
            "trigger_details": d.trigger_details,
        }
        for d in storage.get_decision_logs(portfolio_id, limit=5000)
    ]

    # 6. Live Runs & Errors
    live_runs = [r.to_dict() for r in storage.list_live_runs(portfolio_id, limit=1000)]
    live_errors = [e.to_dict() for e in storage.list_live_run_errors(portfolio_id, limit=1000)]

    # 7. Factsheets
    factsheets: list[dict[str, Any]] = []
    if hasattr(storage, "list_factsheet_reports"):
        factsheets = storage.list_factsheet_reports(portfolio_id, limit=1000)

    bundle: dict[str, Any] = {
        "schema_version": CURRENT_BACKUP_SCHEMA_VERSION,
        "exported_at": datetime.now(UTC).isoformat(),
        "portfolio_id": portfolio_id,
        "portfolio": port.to_dict(),
        "strategy": strategy_record,
        "strategy_version": strategy_version_record,
        "positions": positions,
        "nav_history": nav_history,
        "orders": orders,
        "decision_logs": decision_logs,
        "live_runs": live_runs,
        "live_run_errors": live_errors,
        "factsheet_reports": factsheets,
    }

    bundle["checksum"] = compute_bundle_checksum(bundle)
    return bundle


def restore_portfolio_bundle(
    store: PortfolioStorage,
    bundle: dict[str, Any],
    verify_checksum: bool = True,
) -> dict[str, int]:
    """Restore a portfolio backup bundle atomically into storage.

    Guarantees:
    - Integrity verification via SHA-256 checksum.
    - Transactional atomicity: rollback on any validation failure.
    - Idempotent upserts of positions, NAV, orders, and runs.
    """
    storage = as_portfolio_storage(store)

    # 1. Checksum validation
    if verify_checksum:
        expected_checksum = bundle.get("checksum")
        if not expected_checksum:
            raise ValueError("Invalid bundle: missing 'checksum' attribute.")
        actual_checksum = compute_bundle_checksum(bundle)
        if expected_checksum != actual_checksum:
            raise ValueError(
                f"Bundle checksum verification failed (expected {expected_checksum}, calculated {actual_checksum})."
            )

    portfolio_data = bundle.get("portfolio")
    if not portfolio_data or "portfolio_id" not in portfolio_data:
        raise ValueError("Invalid bundle: missing 'portfolio' definition.")

    counts = {
        "positions_restored": 0,
        "nav_records_restored": 0,
        "orders_restored": 0,
        "decisions_restored": 0,
        "live_runs_restored": 0,
    }

    with storage.transaction():
        # 2. Strategy & Strategy Version Restoration
        strat = bundle.get("strategy")
        if strat:
            storage.save_strategy_record(
                strategy_id=strat["strategy_id"],
                name=strat["name"],
                description=strat.get("description"),
                status=strat.get("lifecycle_status", "published"),
            )

        strat_ver = bundle.get("strategy_version")
        if strat_ver:
            published_at = datetime.fromisoformat(strat_ver["published_at"]) if isinstance(strat_ver["published_at"], str) else strat_ver["published_at"]
            storage.save_strategy_version(
                PublishedStrategyVersion(
                    version_id=strat_ver["version_id"],
                    strategy_id=strat_ver["strategy_id"],
                    version_tag=strat_ver["version_tag"],
                    git_commit_sha=strat_ver["git_commit_sha"],
                    universe=strat_ver["universe"],
                    benchmark_spec=strat_ver["benchmark_spec"],
                    parameters=strat_ver.get("parameters", {}),
                    cost_assumptions=strat_ver.get("cost_assumptions", {}),
                    execution_rules=strat_ver.get("execution_rules", {}),
                    published_at=published_at,
                    published_by=strat_ver.get("published_by", "backup_restore"),
                    is_active=bool(strat_ver.get("is_active", False)),
                )
            )

        # 3. Portfolio Restoration
        port_id = portfolio_data["portfolio_id"]
        existing_port = storage.get_portfolio(port_id)
        if not existing_port:
            mandate_dict = portfolio_data["mandate_rules"]
            rules = MandateRules(
                ucits_mode=UcitsMode(mandate_dict.get("ucits_mode", "etf_cis")),
                max_single_weight=float(mandate_dict.get("max_single_weight", 0.20)),
                min_cash_pct=float(mandate_dict.get("min_cash_pct", 0.02)),
                max_cash_pct=float(mandate_dict.get("max_cash_pct", 0.25)),
                drift_tolerance_pct=float(mandate_dict.get("drift_tolerance_pct", 0.03)),
            )
            created_at = datetime.fromisoformat(portfolio_data["created_at"]) if isinstance(portfolio_data["created_at"], str) else portfolio_data["created_at"]
            storage.create_portfolio(
                ManagedPortfolio(
                    portfolio_id=port_id,
                    name=portfolio_data["name"],
                    strategy_type=portfolio_data["strategy_type"],
                    base_currency=portfolio_data["base_currency"],
                    initial_cash=float(portfolio_data["initial_cash"]),
                    current_cash=float(portfolio_data["current_cash"]),
                    benchmark_spec=CompositeBenchmarkSpec.from_dict(portfolio_data["benchmark_spec"]),
                    mandate_rules=rules,
                    target_weights=portfolio_data["target_weights"],
                    created_at=created_at,
                    status=portfolio_data.get("status", "ACTIVE"),
                )
            )
        else:
            storage.update_portfolio(
                portfolio_id=port_id,
                current_cash=float(portfolio_data["current_cash"]),
                target_weights=portfolio_data["target_weights"],
                status=portfolio_data.get("status", "ACTIVE"),
            )

        if strat_ver:
            storage.link_portfolio_strategy_version(port_id, strat_ver["version_id"])

        # 4. Positions Restoration
        for pos in bundle.get("positions", []):
            storage.set_position(
                portfolio_id=port_id,
                symbol=pos["symbol"],
                quantity=float(pos["quantity"]),
                average_cost=float(pos["average_cost"]),
            )
            counts["positions_restored"] += 1

        # 5. NAV History Restoration
        for nav_item in bundle.get("nav_history", []):
            ts = datetime.fromisoformat(nav_item["timestamp"]) if isinstance(nav_item["timestamp"], str) else nav_item["timestamp"]
            storage.record_nav(
                portfolio_id=port_id,
                timestamp=ts,
                nav=float(nav_item["nav"]),
                cash=float(nav_item["cash"]),
                invested_value=float(nav_item["invested_value"]),
                daily_return=float(nav_item.get("daily_return", 0.0)),
            )
            counts["nav_records_restored"] += 1

        # 6. Orders Restoration
        for ord_item in bundle.get("orders", []):
            ts = datetime.fromisoformat(ord_item["timestamp"]) if isinstance(ord_item["timestamp"], str) else ord_item["timestamp"]
            storage.record_order(
                OrderRecord(
                    order_id=ord_item["order_id"],
                    portfolio_id=port_id,
                    timestamp=ts,
                    symbol=ord_item["symbol"],
                    side=ord_item["side"],
                    quantity=float(ord_item["quantity"]),
                    price=float(ord_item["price"]),
                    fees=float(ord_item.get("fees", 0.0)),
                    rationale=ord_item.get("rationale", ""),
                    trigger_type=ord_item.get("trigger_type", DecisionTrigger.AI_DISCRETIONARY),
                    log_id=ord_item.get("log_id"),
                )
            )
            counts["orders_restored"] += 1

        # 7. Decision Logs Restoration
        for dec_item in bundle.get("decision_logs", []):
            ts = datetime.fromisoformat(dec_item["timestamp"]) if isinstance(dec_item["timestamp"], str) else dec_item["timestamp"]
            storage.record_decision_log(
                DecisionLogRecord(
                    log_id=dec_item["log_id"],
                    portfolio_id=port_id,
                    timestamp=ts,
                    author=dec_item["author"],
                    event_type=dec_item["event_type"],
                    trigger_type=dec_item.get("trigger_type", DecisionTrigger.AI_DISCRETIONARY),
                    summary=dec_item["summary"],
                    rationale=dec_item.get("rationale", ""),
                    macro_context=dec_item.get("macro_context", {}),
                    trigger_details=dec_item.get("trigger_details", {}),
                )
            )
            counts["decisions_restored"] += 1

        # 8. Live Runs Restoration
        for run_item in bundle.get("live_runs", []):
            started_at = datetime.fromisoformat(run_item["started_at"]) if isinstance(run_item["started_at"], str) else run_item["started_at"]
            completed_at = datetime.fromisoformat(run_item["completed_at"]) if run_item.get("completed_at") and isinstance(run_item["completed_at"], str) else run_item.get("completed_at")
            storage.create_live_run(
                LiveRunRecord(
                    run_id=run_item["run_id"],
                    portfolio_id=port_id,
                    market_date=run_item["market_date"],
                    run_kind=run_item.get("run_kind", "daily_eod"),
                    status=run_item.get("status", "COMPLETED"),
                    strategy_version_id=run_item.get("strategy_version_id"),
                    started_at=started_at,
                    completed_at=completed_at,
                    metrics=run_item.get("metrics", {}),
                )
            )
            counts["live_runs_restored"] += 1

    logger.info("Portfolio backup bundle for %s restored successfully: %s", port_id, counts)
    return counts
