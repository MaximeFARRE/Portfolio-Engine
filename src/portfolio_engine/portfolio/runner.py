"""Automated End-Of-Day (EOD) Paper Live Runner and Orchestration Pipeline.

Orchestrates daily closing market data ingestion, daily NAV fixing (mark-to-market),
mandate risk and allocation drift surveillance, systematic trigger evaluation,
automated rebalancing with audit logging, and monthly factsheet archiving.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from portfolio_engine.data.providers import BaseDataProvider, StooqProvider, YahooProvider
from portfolio_engine.data.store import DataStore
from portfolio_engine.portfolio.managed import (
    DailyNavFixingRecord,
    DecisionTrigger,
    evaluate_strategy_rebalance_trigger,
    execute_portfolio_rebalance,
    get_managed_portfolio,
    get_portfolio_live_status,
    list_managed_portfolios,
    record_daily_nav_fixing,
)
from portfolio_engine.reporting.factsheet import generate_fund_factsheet

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class EodPipelineReport:
    """Consolidated end-of-day execution summary across all active portfolios."""

    date: str
    timestamp: datetime
    portfolios_processed: int
    nav_fixings: list[dict[str, Any]] = field(default_factory=list)
    rebalances_executed: list[dict[str, Any]] = field(default_factory=list)
    alerts_detected: list[dict[str, Any]] = field(default_factory=list)
    market_bars_updated: int = 0
    factsheets_archived: list[str] = field(default_factory=list)
    status: str = "SUCCESS"

    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.date,
            "timestamp": self.timestamp.isoformat(),
            "portfolios_processed": self.portfolios_processed,
            "nav_fixings": self.nav_fixings,
            "rebalances_executed": self.rebalances_executed,
            "alerts_detected": self.alerts_detected,
            "market_bars_updated": self.market_bars_updated,
            "factsheets_archived": self.factsheets_archived,
            "status": self.status,
        }


def _is_month_end(target_date: date) -> bool:
    """Determine whether target_date is the last day of the calendar month."""
    next_day = target_date + timedelta(days=1)
    return next_day.month != target_date.month


def run_daily_eod_pipeline(
    store: DataStore,
    as_of_date: str | date | datetime | None = None,
    auto_rebalance: bool = False,
    update_market_data: bool = False,
    provider: BaseDataProvider | str = "stooq",
    archive_factsheets: bool = True,
    reports_dir: str = "reports/factsheets",
) -> EodPipelineReport:
    """Run the complete end-of-day paper live pipeline across all active funds.

    1. Gathers all universe symbols from active holdings, target allocations, and benchmarks.
    2. Optionally ingests today's closing market bars from external provider.
    3. Executes official daily NAV mark-to-market fixing and records daily return.
    4. Evaluates mandate compliance and allocation drift triggers.
    5. If auto_rebalance is True and a trigger is active, executes algorithmic rebalancing.
    6. If target date is month-end, generates and archives official institutional factsheets.
    """
    now = datetime.now(UTC)
    if as_of_date is None:
        target_d = now.date()
    elif isinstance(as_of_date, str):
        target_d = datetime.strptime(as_of_date[:10], "%Y-%m-%d").date()
    elif isinstance(as_of_date, datetime):
        target_d = as_of_date.date()
    elif isinstance(as_of_date, date):
        target_d = as_of_date
    else:
        raise ValueError(f"Invalid as_of_date: {as_of_date}")

    date_str = target_d.strftime("%Y-%m-%d")

    # 1. Discover all active portfolios
    active_ports = [p for p in list_managed_portfolios(store) if p.status == "ACTIVE"]

    # 2. Ingest market data if requested
    bars_updated = 0
    if update_market_data and active_ports:
        universe_symbols: set[str] = set()
        for p in active_ports:
            universe_symbols.update(p.target_weights.keys())
            universe_symbols.update(p.benchmark_spec.components.keys())
            status = get_portfolio_live_status(store, p.portfolio_id, as_of_date=date_str)
            universe_symbols.update(pos.symbol for pos in status.positions)

        universe_symbols.discard("CASH")
        universe_symbols.discard("USD")
        universe_symbols.discard("EUR")

        prov_inst: BaseDataProvider
        if isinstance(provider, str):
            prov_inst = StooqProvider() if provider.lower() == "stooq" else YahooProvider()
        else:
            prov_inst = provider

        start_date = target_d - timedelta(days=5)  # 5-day window to ensure closing bars
        end_date = target_d + timedelta(days=1)

        for sym in sorted(universe_symbols):
            try:
                bars = prov_inst.fetch_bars(sym, start=start_date, end=end_date)
                if bars:
                    store.insert_market_bars(bars)
                    bars_updated += len(bars)
            except Exception as err:
                logger.warning("Failed to update market data for %s: %s", sym, err)

    nav_fixings: list[dict[str, Any]] = []
    rebalances_executed: list[dict[str, Any]] = []
    alerts_detected: list[dict[str, Any]] = []
    factsheets_archived: list[str] = []

    # 3. For each active portfolio: NAV fixing & trigger evaluation
    for p in active_ports:
        # A. Daily NAV Fixing
        fixing_rec = record_daily_nav_fixing(store, p.portfolio_id, as_of_date=target_d)
        nav_fixings.append(fixing_rec.to_dict())

        # B. Trigger Evaluation
        diag = evaluate_strategy_rebalance_trigger(store, p.portfolio_id, as_of_date=date_str)
        if diag.should_rebalance:
            alert_entry = {
                "portfolio_id": p.portfolio_id,
                "fund_name": p.name,
                "trigger_type": diag.trigger_type.value if diag.trigger_type else None,
                "reasons": diag.reasons,
                "details": diag.trigger_details,
            }
            alerts_detected.append(alert_entry)

            # C. Auto-Rebalance if enabled
            if auto_rebalance and diag.trigger_type:
                try:
                    rationale_text = (
                        f"Rééquilibrage systématique EOD ({diag.trigger_type.value}) : "
                        f"{'; '.join(diag.reasons)}"
                    )
                    status_after, orders = execute_portfolio_rebalance(
                        store=store,
                        portfolio_id=p.portfolio_id,
                        new_target_weights=p.target_weights,
                        rationale=rationale_text,
                        author="system_eod_runner",
                        trigger_type=diag.trigger_type,
                        trigger_details=diag.trigger_details,
                        as_of_date=date_str,
                    )
                    rebalances_executed.append({
                        "portfolio_id": p.portfolio_id,
                        "orders_count": len(orders),
                        "nav_after": status_after.nav,
                        "trigger_type": diag.trigger_type.value,
                    })
                except Exception as reb_err:
                    logger.error("Auto-rebalance failed for %s: %s", p.portfolio_id, reb_err)

    # 4. Month-End Factsheet Archiving
    if archive_factsheets and _is_month_end(target_d) and active_ports:
        os.makedirs(reports_dir, exist_ok=True)
        for p in active_ports:
            try:
                fs = generate_fund_factsheet(store, p.portfolio_id, as_of_date=date_str)
                html_path = os.path.join(
                    reports_dir,
                    f"{target_d.strftime('%Y%m')}_{p.portfolio_id}_factsheet.html",
                )
                with open(html_path, "w", encoding="utf-8") as f:
                    f.write(fs.to_html())
                factsheets_archived.append(html_path)
            except Exception as fs_err:
                logger.error("Failed to archive factsheet for %s: %s", p.portfolio_id, fs_err)

    return EodPipelineReport(
        date=date_str,
        timestamp=now,
        portfolios_processed=len(active_ports),
        nav_fixings=nav_fixings,
        rebalances_executed=rebalances_executed,
        alerts_detected=alerts_detected,
        market_bars_updated=bars_updated,
        factsheets_archived=factsheets_archived,
        status="SUCCESS",
    )
