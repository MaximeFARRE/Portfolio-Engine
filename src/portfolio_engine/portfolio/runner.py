"""Automated End-Of-Day (EOD) Paper Live Runner and Orchestration Pipeline.

Orchestrates daily closing market data ingestion, daily NAV fixing (mark-to-market),
mandate risk and allocation drift surveillance, systematic trigger evaluation,
transactional simulated execution with realistic costs, idempotent run locking,
and monthly factsheet archiving.
"""

from __future__ import annotations

import logging
import os
import time
import traceback
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from portfolio_engine.data.providers import BaseDataProvider

try:
    from portfolio_engine.data.store import DataStore
except (ImportError, ModuleNotFoundError):
    class DataStore:  # type: ignore[no-redef]
        pass
from portfolio_engine.data.fx import (
    MissingFxRateError,
    get_fx_rate,
    get_instrument_currency,
)
from portfolio_engine.portfolio.mandate import check_mandate_compliance
from portfolio_engine.portfolio.managed import (
    DailyNavFixingRecord,
    DecisionLogRecord,
    DecisionTrigger,
    ManagedPosition,
    OrderRecord,
    evaluate_strategy_rebalance_trigger,
    execute_portfolio_rebalance,
    get_managed_portfolio,
    get_portfolio_live_status,
    list_managed_portfolios,
    record_daily_nav_fixing,
)
from portfolio_engine.portfolio.storage import (
    LiveRunErrorRecord,
    LiveRunRecord,
    PortfolioStorage,
    as_portfolio_storage,
)
try:
    from portfolio_engine.reporting.factsheet import generate_fund_factsheet
except (ImportError, ModuleNotFoundError):
    generate_fund_factsheet = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)


class LiveRunnerError(Exception):
    """Base exception for live runner operations."""


class ConcurrentLiveRunError(LiveRunnerError):
    """Raised when an active run is already in progress for the portfolio and market date."""


class MissingPriceError(LiveRunnerError):
    """Raised when closing price is absent or zero for an active holding or target asset."""


class DataStalenessError(LiveRunnerError):
    """Raised when latest market bar exceeds maximum permitted staleness limit."""


class MandateBreachError(LiveRunnerError):
    """Raised or logged when proposed rebalance breaches portfolio mandate rules."""


class InsufficientCashError(LiveRunnerError):
    """Raised when required order execution exceeds available cash balance."""


@dataclass(frozen=True, slots=True)
class LiveRunnerConfig:
    """Operational settings for simulated live EOD execution."""

    max_staleness_days: int = 4
    allow_weekend_run: bool = False
    transaction_cost_bps: float = 10.0  # 10 bps slippage/spread (0.0010)
    fixed_fee_per_order: float = 1.0  # 1.00 EUR fixed broker fee per order
    timeout_minutes: float = 10.0
    raise_on_error: bool = False


@dataclass(frozen=True, slots=True)
class LiveRunResult:
    """Audit summary of an individual simulated live execution run."""

    run_id: str
    portfolio_id: str
    market_date: str
    status: str  # COMPLETED, FAILED, SKIPPED_MARKET_CLOSED, ALREADY_COMPLETED
    nav: float
    cash: float
    invested_value: float
    daily_return: float
    orders_count: int = 0
    orders: list[dict[str, Any]] = field(default_factory=list)
    alerts: list[dict[str, Any]] = field(default_factory=list)
    duration_seconds: float = 0.0
    metrics: dict[str, Any] = field(default_factory=dict)
    error_message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "portfolio_id": self.portfolio_id,
            "market_date": self.market_date,
            "status": self.status,
            "nav": self.nav,
            "cash": self.cash,
            "invested_value": self.invested_value,
            "daily_return": self.daily_return,
            "orders_count": self.orders_count,
            "orders": self.orders,
            "alerts": self.alerts,
            "duration_seconds": self.duration_seconds,
            "metrics": self.metrics,
            "error_message": self.error_message,
        }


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


def count_business_days(start_date: date, end_date: date) -> int:
    """Count business days strictly between (start_date, end_date]."""
    cur = start_date + timedelta(days=1)
    b_days = 0
    while cur <= end_date:
        if cur.weekday() < 5:
            b_days += 1
        cur += timedelta(days=1)
    return b_days


def execute_live_eod_run(
    store: PortfolioStorage | DataStore,
    portfolio_id: str,
    market_date: str | date | datetime | None = None,
    auto_rebalance: bool = True,
    config: LiveRunnerConfig | None = None,
) -> LiveRunResult:
    """Execute a single-portfolio robust simulated live EOD run.

    Guarantees:
    1. Idempotency: Duplicate runs on the same date return cached completed state without duplicating trades or NAV entries.
    2. Atomic transaction: All position changes, cash updates, order logging, and NAV mark-to-market are committed together.
    3. Failure resumption: Previously failed runs can be retried safely.
    4. Anti-lookahead & Point-in-time pricing: Evaluates closing bars available up to market_date fixing window (21:00 UTC).
    5. Mandate & Drift surveillance: Rebalances strictly when drift triggers occur and allocations adhere to mandate rules.
    6. Realistic costs: Deducts fixed broker fees and slippage from cash on every executed virtual order.
    """
    start_time = time.monotonic()
    now_utc = datetime.now(UTC)
    storage = as_portfolio_storage(store)
    cfg = config or LiveRunnerConfig()

    # 1. Date resolution
    if market_date is None:
        target_d = now_utc.date()
    elif isinstance(market_date, str):
        target_d = datetime.strptime(market_date[:10], "%Y-%m-%d").date()
    elif isinstance(market_date, datetime):
        target_d = market_date.date()
    elif isinstance(market_date, date):
        target_d = market_date
    else:
        raise ValueError(f"Invalid market_date: {market_date}")

    date_str = target_d.strftime("%Y-%m-%d")
    fixing_ts = datetime(target_d.year, target_d.month, target_d.day, 21, 0, 0, tzinfo=UTC)

    # 2. Weekend / Non-trading day check
    if target_d.weekday() in (5, 6) and not cfg.allow_weekend_run:
        logger.info("Market date %s falls on a weekend; skipping EOD execution.", date_str)
        latest_nav = storage.get_latest_nav(portfolio_id, before_timestamp=fixing_ts)
        nav_val = latest_nav["nav"] if latest_nav else 100_000.0
        cash_val = latest_nav["cash"] if latest_nav else 100_000.0
        inv_val = latest_nav["invested_value"] if latest_nav else 0.0
        return LiveRunResult(
            run_id=f"skip_weekend_{portfolio_id}_{date_str}",
            portfolio_id=portfolio_id,
            market_date=date_str,
            status="SKIPPED_MARKET_CLOSED",
            nav=nav_val,
            cash=cash_val,
            invested_value=inv_val,
            daily_return=0.0,
            duration_seconds=round(time.monotonic() - start_time, 4),
        )

    # 3. Retrieve portfolio metadata
    port = storage.get_portfolio(portfolio_id)
    if not port:
        raise ValueError(f"Managed portfolio '{portfolio_id}' not found.")

    # 4. Check idempotency & run lock
    existing_run = storage.get_live_run(portfolio_id, date_str, run_kind="daily_eod")
    if existing_run:
        if existing_run.status == "COMPLETED":
            logger.info("Live run for %s on %s already completed (idempotent no-op).", portfolio_id, date_str)
            latest_nav = storage.get_latest_nav(portfolio_id, before_timestamp=fixing_ts + timedelta(days=1))
            nav_val = latest_nav["nav"] if latest_nav else port.current_cash
            cash_val = latest_nav["cash"] if latest_nav else port.current_cash
            inv_val = latest_nav["invested_value"] if latest_nav else 0.0
            ret_val = latest_nav["daily_return"] if latest_nav else 0.0
            return LiveRunResult(
                run_id=existing_run.run_id,
                portfolio_id=portfolio_id,
                market_date=date_str,
                status="ALREADY_COMPLETED",
                nav=nav_val,
                cash=cash_val,
                invested_value=inv_val,
                daily_return=ret_val,
                orders_count=0,
                duration_seconds=round(time.monotonic() - start_time, 4),
                metrics=existing_run.metrics,
            )
        elif existing_run.status == "RUNNING":
            elapsed = (now_utc - existing_run.started_at).total_seconds()
            if elapsed < (cfg.timeout_minutes * 60):
                raise ConcurrentLiveRunError(
                    f"Live run {existing_run.run_id} for portfolio {portfolio_id} on {date_str} is already running ({elapsed:.1f}s ago)."
                )
            logger.warning("Resuming timed out live run %s for %s on %s", existing_run.run_id, portfolio_id, date_str)
            run_id = existing_run.run_id
            storage.update_live_run_status(run_id, status="RUNNING")
        else:  # FAILED
            logger.info("Retrying previously failed live run %s for %s on %s", existing_run.run_id, portfolio_id, date_str)
            run_id = existing_run.run_id
            storage.update_live_run_status(run_id, status="RUNNING")
    else:
        run_id = f"run_{portfolio_id}_{date_str}_{uuid.uuid4().hex[:8]}"
        storage.create_live_run(
            LiveRunRecord(
                run_id=run_id,
                portfolio_id=portfolio_id,
                market_date=date_str,
                run_kind="daily_eod",
                status="RUNNING",
                strategy_version_id=getattr(port, "strategy_version_id", None),
                started_at=now_utc,
            )
        )

    # Wrap execution in transaction & error recovery boundary
    try:
        # 5. Price freshness & completeness validation
        holdings = storage.get_positions(portfolio_id)
        universe_symbols = set(port.target_weights.keys())
        universe_symbols.update(pos.symbol for pos in holdings)
        universe_symbols.discard("CASH")
        universe_symbols.discard("EUR")
        universe_symbols.discard("USD")

        base_currency = getattr(port, "base_currency", "EUR") or "EUR"
        prices: dict[str, float] = {}
        fx_rates: dict[str, float] = {}
        for sym in universe_symbols:
            px = storage.get_latest_price(sym, as_of=fixing_ts)
            if px is None or px <= 0.0:
                raise MissingPriceError(f"Missing or invalid closing price for instrument '{sym}' on {date_str}")
            prices[sym] = float(px)

            inst_curr = get_instrument_currency(sym, store=storage)
            fx_rates[sym] = get_fx_rate(from_currency=inst_curr, to_currency=base_currency, as_of=fixing_ts, store=storage)

            # Unified market business day staleness check (DuckDB & PostgreSQL / Supabase)
            bar_d = storage.get_latest_market_bar_date(sym, as_of=fixing_ts)
            if bar_d is not None:
                b_days = count_business_days(bar_d, target_d)
                if b_days > cfg.max_staleness_days:
                    raise DataStalenessError(
                        f"Market bar for '{sym}' on {date_str} is stale: {b_days} business days old (max allowed {cfg.max_staleness_days})"
                    )

        # 6. Current portfolio valuation before trade simulation
        current_holdings = {pos.symbol: pos for pos in holdings}
        invested_val = sum(pos.quantity * prices[pos.symbol] * fx_rates.get(pos.symbol, 1.0) for pos in holdings if pos.symbol in prices)
        nav_pre = port.current_cash + invested_val
        if nav_pre <= 0.0:
            nav_pre = port.initial_cash

        # Compute current asset weights
        current_weights: dict[str, float] = {}
        for sym in universe_symbols:
            pos = current_holdings.get(sym)
            if pos and sym in prices:
                current_weights[sym] = (pos.quantity * prices[sym] * fx_rates.get(sym, 1.0)) / nav_pre
            else:
                current_weights[sym] = 0.0
        current_weights["CASH"] = max(0.0, port.current_cash / nav_pre)

        # 7. Surveillance: drift & mandate compliance
        rebalance_needed = False
        reasons: list[str] = []
        alerts: list[dict[str, Any]] = []

        max_drift_detected = 0.0
        drift_threshold = getattr(port.mandate_rules, "drift_tolerance_pct", 0.03)
        for sym, tgt_w in port.target_weights.items():
            cur_w = current_weights.get(sym, 0.0)
            drift = abs(cur_w - tgt_w)
            if drift > max_drift_detected:
                max_drift_detected = drift
            if drift > drift_threshold:
                rebalance_needed = True
                reasons.append(f"Drift breach on {sym}: {cur_w:.1%} vs target {tgt_w:.1%}")

        # Mandate compliance verification on target weights
        comp_report = check_mandate_compliance(port.target_weights, port.mandate_rules)
        if not comp_report.is_compliant:
            violation_msgs = [b.message for b in comp_report.breaches]
            storage.record_live_run_error(
                LiveRunErrorRecord(
                    error_id=None,
                    run_id=run_id,
                    portfolio_id=portfolio_id,
                    error_type="MANDATE_BREACH",
                    message=f"Mandate rules violated by target weights: {'; '.join(violation_msgs)}",
                    details={"violations": violation_msgs, "target_weights": port.target_weights},
                    occurred_at=datetime.now(UTC),
                )
            )
            alerts.append({
                "type": "MANDATE_BREACH",
                "violations": violation_msgs,
            })
            # Forbid illegal orders from executing; keep existing holdings and continue with mark-to-market
            rebalance_needed = False

        orders_recorded: list[dict[str, Any]] = []
        executed_orders: list[OrderRecord] = []
        new_cash = port.current_cash
        new_positions = dict(current_holdings)

        # 8. Transactional order execution and state updates
        with storage.transaction():
            if auto_rebalance and rebalance_needed:
                log_id = f"log_{portfolio_id}_{date_str}_{uuid.uuid4().hex[:6]}"
                storage.record_decision_log(
                    DecisionLogRecord(
                        log_id=log_id,
                        portfolio_id=portfolio_id,
                        timestamp=fixing_ts,
                        author="system_eod_runner",
                        event_type="STRATEGY_REBALANCE",
                        trigger_type=DecisionTrigger.STRATEGY_DRIFT_BREACH,
                        summary=f"Automated EOD rebalance triggered on {date_str}",
                        rationale="; ".join(reasons),
                        macro_context={},
                        trigger_details={"max_drift": max_drift_detected, "nav_pre": nav_pre},
                    )
                )

                # Order candidates
                order_candidates: list[tuple[str, str, float, float, float]] = []  # (symbol, side, shares, price, fx_rate)
                for sym, tgt_w in port.target_weights.items():
                    if sym in ("CASH", "EUR", "USD"):
                        continue
                    px = prices[sym]
                    fx = fx_rates.get(sym, 1.0)
                    target_notional = tgt_w * nav_pre
                    curr_pos = new_positions.get(sym)
                    curr_qty = curr_pos.quantity if curr_pos else 0.0
                    curr_notional = curr_qty * px * fx
                    delta_notional = target_notional - curr_notional

                    if abs(delta_notional) > 10.0:  # Ignore trivial roundings
                        if delta_notional > 0:
                            shares_to_buy = delta_notional / (px * fx)
                            order_candidates.append((sym, "BUY", shares_to_buy, px, fx))
                        else:
                            shares_to_sell = abs(delta_notional) / (px * fx)
                            order_candidates.append((sym, "SELL", min(curr_qty, shares_to_sell), px, fx))

                # Handle liquidation for holdings no longer in target weights
                for sym, pos in list(new_positions.items()):
                    if sym not in port.target_weights and sym not in ("CASH", "EUR", "USD") and pos.quantity > 0:
                        order_candidates.append((sym, "SELL", pos.quantity, prices[sym], fx_rates.get(sym, 1.0)))

                # Sort: SELLS first to release cash, BUYS second
                sells = [o for o in order_candidates if o[1] == "SELL"]
                buys = [o for o in order_candidates if o[1] == "BUY"]
                sorted_orders = sells + buys

                slippage_factor = cfg.transaction_cost_bps / 10000.0

                for sym, side, qty, px, fx in sorted_orders:
                    notional = qty * px * fx
                    fee = cfg.fixed_fee_per_order
                    slippage = notional * slippage_factor
                    total_cost = fee + slippage

                    if side == "SELL":
                        proceeds = notional - total_cost
                        new_cash += proceeds
                        curr_qty = new_positions[sym].quantity
                        rem_qty = max(0.0, curr_qty - qty)
                        if rem_qty <= 0.0001:
                            storage.delete_position(portfolio_id, sym)
                            new_positions.pop(sym, None)
                        else:
                            storage.set_position(
                                portfolio_id=portfolio_id,
                                symbol=sym,
                                quantity=rem_qty,
                                average_cost=new_positions[sym].average_cost,
                                updated_at=fixing_ts,
                            )
                            new_positions[sym] = ManagedPosition(
                                symbol=sym,
                                quantity=rem_qty,
                                average_cost=new_positions[sym].average_cost,
                            )
                    else:  # BUY
                        cost_required = notional + total_cost
                        if new_cash < cost_required:
                            if new_cash < fee:
                                raise InsufficientCashError(
                                    f"Insufficient cash for buy order on {sym}: have {new_cash:.2f}, need {cost_required:.2f}"
                                )
                            avail_for_trade = max(0.0, new_cash - fee)
                            qty = avail_for_trade / (px * fx * (1.0 + slippage_factor))
                            notional = qty * px * fx
                            total_cost = fee + (notional * slippage_factor)
                            cost_required = notional + total_cost

                        new_cash -= cost_required
                        curr_pos = new_positions.get(sym)
                        if curr_pos:
                            new_qty = curr_pos.quantity + qty
                            new_avg_cost = ((curr_pos.quantity * curr_pos.average_cost) + notional) / new_qty
                        else:
                            new_qty = qty
                            new_avg_cost = notional / new_qty if new_qty > 0 else (px * fx)

                        storage.set_position(
                            portfolio_id=portfolio_id,
                            symbol=sym,
                            quantity=new_qty,
                            average_cost=new_avg_cost,
                            updated_at=fixing_ts,
                        )
                        new_positions[sym] = ManagedPosition(
                            symbol=sym,
                            quantity=new_qty,
                            average_cost=new_avg_cost,
                        )

                    order_rec = OrderRecord(
                        order_id=f"ord_{portfolio_id}_{date_str}_{uuid.uuid4().hex[:6]}",
                        portfolio_id=portfolio_id,
                        timestamp=fixing_ts,
                        symbol=sym,
                        side=side,
                        quantity=round(qty, 4),
                        price=round(px, 4),
                        fees=round(total_cost, 4),
                        rationale=f"Systematic EOD drift rebalance ({side})",
                        trigger_type=DecisionTrigger.STRATEGY_DRIFT_BREACH,
                        log_id=log_id,
                    )
                    storage.record_order(order_rec)
                    executed_orders.append(order_rec)
                    orders_recorded.append({
                        "order_id": order_rec.order_id,
                        "symbol": sym,
                        "side": side,
                        "quantity": order_rec.quantity,
                        "price": order_rec.price,
                        "fees": order_rec.fees,
                    })

                storage.update_portfolio(portfolio_id, current_cash=new_cash)

            # 9. Official daily Mark-to-Market NAV fixing
            final_invested = sum(pos.quantity * prices[pos.symbol] * fx_rates.get(pos.symbol, 1.0) for pos in new_positions.values() if pos.symbol in prices)
            final_nav = new_cash + final_invested

            prev_nav_rec = storage.get_latest_nav(portfolio_id, before_timestamp=fixing_ts)
            if prev_nav_rec and prev_nav_rec["nav"] > 0:
                daily_ret = (final_nav / prev_nav_rec["nav"]) - 1.0
            else:
                daily_ret = 0.0

            storage.record_nav(
                portfolio_id=portfolio_id,
                timestamp=fixing_ts,
                nav=round(final_nav, 4),
                cash=round(new_cash, 4),
                invested_value=round(final_invested, 4),
                daily_return=round(daily_ret, 6),
            )

            # 10. Update live run audit to COMPLETED
            duration = time.monotonic() - start_time
            metrics = {
                "orders_count": len(executed_orders),
                "rebalanced": bool(executed_orders),
                "duration_seconds": round(duration, 4),
                "nav": round(final_nav, 4),
                "cash": round(new_cash, 4),
                "invested_value": round(final_invested, 4),
                "daily_return": round(daily_ret, 6),
                "max_drift": round(max_drift_detected, 4),
                "prices": {k: round(v, 4) for k, v in prices.items()},
            }
            storage.update_live_run_status(
                run_id=run_id,
                status="COMPLETED",
                completed_at=datetime.now(UTC),
                metrics=metrics,
            )

        return LiveRunResult(
            run_id=run_id,
            portfolio_id=portfolio_id,
            market_date=date_str,
            status="COMPLETED",
            nav=round(final_nav, 4),
            cash=round(new_cash, 4),
            invested_value=round(final_invested, 4),
            daily_return=round(daily_ret, 6),
            orders_count=len(executed_orders),
            orders=orders_recorded,
            alerts=alerts,
            duration_seconds=round(duration, 4),
            metrics=metrics,
        )

    except Exception as exc:
        duration = time.monotonic() - start_time
        err_type = type(exc).__name__
        err_msg = str(exc)
        logger.error("Live EOD execution failed for %s on %s: %s", portfolio_id, date_str, exc, exc_info=True)

        try:
            storage.record_live_run_error(
                LiveRunErrorRecord(
                    error_id=None,
                    run_id=run_id,
                    portfolio_id=portfolio_id,
                    error_type=err_type,
                    message=err_msg,
                    details={"traceback": traceback.format_exc()},
                    occurred_at=datetime.now(UTC),
                )
            )
            storage.update_live_run_status(
                run_id=run_id,
                status="FAILED",
                completed_at=datetime.now(UTC),
                metrics={"error": err_msg, "duration_seconds": round(duration, 4)},
            )
        except Exception as log_err:
            logger.error("Failed to record live run failure state: %s", log_err)

        if cfg.raise_on_error:
            raise

        latest_nav = storage.get_latest_nav(portfolio_id, before_timestamp=fixing_ts)
        nav_val = latest_nav["nav"] if latest_nav else port.current_cash
        cash_val = latest_nav["cash"] if latest_nav else port.current_cash
        inv_val = latest_nav["invested_value"] if latest_nav else 0.0

        return LiveRunResult(
            run_id=run_id,
            portfolio_id=portfolio_id,
            market_date=date_str,
            status="FAILED",
            nav=nav_val,
            cash=cash_val,
            invested_value=inv_val,
            daily_return=0.0,
            duration_seconds=round(duration, 4),
            error_message=err_msg,
        )


def run_daily_eod_pipeline(
    store: DataStore | PortfolioStorage,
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
    3. Executes official daily NAV mark-to-market fixing and records daily return via execute_live_eod_run.
    4. Evaluates mandate compliance and allocation drift triggers.
    5. If auto_rebalance is True and a trigger is active, executes algorithmic rebalancing with full audit.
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
    storage = as_portfolio_storage(store)

    # 1. Discover all active portfolios
    active_ports = [p for p in storage.list_portfolios() if p.status == "ACTIVE"]

    # 2. Ingest market data if requested (only when store is DataStore with DuckDB)
    bars_updated = 0
    if update_market_data and active_ports and isinstance(store, DataStore):
        universe_symbols: set[str] = set()
        for p in active_ports:
            universe_symbols.update(p.target_weights.keys())
            universe_symbols.update(p.benchmark_spec.components.keys())
            holdings = storage.get_positions(p.portfolio_id)
            universe_symbols.update(pos.symbol for pos in holdings)

        universe_symbols.discard("CASH")
        universe_symbols.discard("USD")
        universe_symbols.discard("EUR")

        prov_inst: BaseDataProvider
        if isinstance(provider, str):
            from portfolio_engine.data.providers import StooqProvider, YahooProvider

            prov_inst = StooqProvider() if provider.lower() == "stooq" else YahooProvider()
        else:
            prov_inst = provider

        start_date = target_d - timedelta(days=5)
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

    # 3. For each active portfolio: execute live EOD run
    live_cfg = LiveRunnerConfig(allow_weekend_run=True)  # allow test/historical dates
    for p in active_ports:
        run_res = execute_live_eod_run(
            store=storage,
            portfolio_id=p.portfolio_id,
            market_date=target_d,
            auto_rebalance=auto_rebalance,
            config=live_cfg,
        )
        nav_fixings.append({
            "portfolio_id": p.portfolio_id,
            "date": run_res.market_date,
            "nav": run_res.nav,
            "cash": run_res.cash,
            "invested_value": run_res.invested_value,
            "daily_return": run_res.daily_return,
            "status": run_res.status,
        })
        if run_res.orders_count > 0:
            rebalances_executed.append({
                "portfolio_id": p.portfolio_id,
                "orders_count": run_res.orders_count,
                "nav_after": run_res.nav,
            })
        alerts_detected.extend(run_res.alerts)

    # 4. Month-End Factsheet Archiving (if store is DataStore)
    if archive_factsheets and _is_month_end(target_d) and active_ports and isinstance(store, DataStore):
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
