"""Performance, risk, benchmark and drift analytics for live strategy portfolios."""

from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd

from portfolio_engine.live.contracts import (
    CalendarReturnRow,
    LiveMetrics,
    PeriodReturns,
    PortfolioDetailResponse,
    PortfolioSummary,
    PositionSnapshot,
    RebalanceEventResponse,
    ValuationPoint,
    ValuationStatusBadge,
)
from portfolio_engine.live.store import LiveStore
from portfolio_engine.live.valuation import PriceLoader, fde_price_loader


def _finite(val: float | None) -> float | None:
    if val is None or not np.isfinite(val):
        return None
    return float(val)


def _trailing_return(series: pd.Series, target_date: date) -> float | None:
    """Compute return from the latest observation <= target_date to the last observation."""
    if len(series) < 2:
        return None
    idx = series.index
    pos = int(idx.searchsorted(target_date, side="right")) - 1
    if pos < 0:
        return None
    base = float(series.iloc[pos])
    last = float(series.iloc[-1])
    if base <= 0:
        return None
    return _finite(last / base - 1.0)


def _period_returns(nav_net: pd.Series) -> PeriodReturns:
    if len(nav_net) < 2:
        return PeriodReturns()
    last_dt: date = nav_net.index[-1]
    d1 = _finite(float(nav_net.iloc[-1]) / float(nav_net.iloc[-2]) - 1.0)
    w1 = _trailing_return(nav_net, last_dt - timedelta(days=7))
    # MTD: from last observation strictly before first day of current month
    prev_month_end = date(last_dt.year, last_dt.month, 1) - timedelta(days=1)
    mtd = _trailing_return(nav_net, prev_month_end)
    # YTD: from last observation strictly before Jan 1 of current year
    prev_year_end = date(last_dt.year, 1, 1) - timedelta(days=1)
    ytd = _trailing_return(nav_net, prev_year_end)
    y1 = _trailing_return(nav_net, last_dt - timedelta(days=365))
    y3 = _trailing_return(nav_net, last_dt - timedelta(days=365 * 3))
    inception = _finite(float(nav_net.iloc[-1]) / float(nav_net.iloc[0]) - 1.0)
    return PeriodReturns(
        d1=d1, w1=w1, mtd=mtd, ytd=ytd, y1=y1, y3=y3, inception=inception
    )


def _compute_metrics(
    nav_net: pd.Series,
    nav_gross: pd.Series,
    benchmark: pd.Series | None = None,
) -> tuple[LiveMetrics, pd.Series]:
    if nav_net.empty:
        return LiveMetrics(), pd.Series(dtype=float)

    running_max = nav_net.cummax()
    drawdown = nav_net / running_max - 1.0
    if len(nav_net) < 2:
        return LiveMetrics(observations=len(nav_net)), drawdown

    returns = nav_net.pct_change().dropna()
    years = max(0.0, (nav_net.index[-1] - nav_net.index[0]).days / 365.25)
    total_net = float(nav_net.iloc[-1]) / float(nav_net.iloc[0]) - 1.0
    total_gross = float(nav_gross.iloc[-1]) / float(nav_gross.iloc[0]) - 1.0
    cagr = _finite((1.0 + total_net) ** (1.0 / years) - 1.0) if years >= 7 / 365.25 else None

    vol = _finite(float(returns.std(ddof=1)) * np.sqrt(252.0)) if len(returns) >= 2 else None
    mean_ann = float(returns.mean()) * 252.0 if len(returns) >= 2 else None
    sharpe = _finite(mean_ann / vol) if (mean_ann is not None and vol and vol > 0) else None

    downside = returns[returns < 0.0]
    down_std = (
        float(np.sqrt(np.mean(np.square(downside.to_numpy(dtype=float))))) * np.sqrt(252.0)
        if len(downside) >= 1
        else None
    )
    sortino = _finite(mean_ann / down_std) if (mean_ann is not None and down_std and down_std > 0) else None

    max_dd = _finite(float(drawdown.min()))
    curr_dd = _finite(float(drawdown.iloc[-1]))
    calmar = _finite(cagr / abs(max_dd)) if (cagr is not None and max_dd is not None and max_dd < 0) else None

    bench_ret = None
    excess_ret = None
    te = None
    ir = None
    beta = None
    alpha = None

    if benchmark is not None and len(benchmark) >= 2:
        aligned = pd.DataFrame({"p": nav_net, "b": benchmark}).dropna()
        if len(aligned) >= 2:
            bench_ret = _finite(float(aligned["b"].iloc[-1]) / float(aligned["b"].iloc[0]) - 1.0)
            p_ret_aligned = float(aligned["p"].iloc[-1]) / float(aligned["p"].iloc[0]) - 1.0
            excess_ret = _finite(p_ret_aligned - bench_ret) if bench_ret is not None else None
            r = aligned.pct_change().dropna()
            if len(r) >= 2:
                diff = r["p"] - r["b"]
                te_val = float(diff.std(ddof=1)) * np.sqrt(252.0)
                te = _finite(te_val)
                if te_val > 0 and np.isfinite(te_val):
                    ir = _finite((float(diff.mean()) * 252.0) / te_val)
                b_var = float(r["b"].var(ddof=1))
                if b_var > 0 and np.isfinite(b_var):
                    cov = float(r["p"].cov(r["b"]))
                    beta = _finite(cov / b_var)
                    if beta is not None:
                        alpha = _finite((float(r["p"].mean()) - beta * float(r["b"].mean())) * 252.0)

    metrics = LiveMetrics(
        returns=_period_returns(nav_net),
        gross_inception_return=_finite(total_gross),
        cagr=cagr,
        volatility=vol,
        sharpe=sharpe,
        sortino=sortino,
        max_drawdown=max_dd,
        current_drawdown=curr_dd,
        calmar=calmar,
        observations=len(nav_net),
        benchmark_return=bench_ret,
        excess_return=excess_ret,
        tracking_error=te,
        information_ratio=ir,
        beta=beta,
        alpha=alpha,
    )
    return metrics, drawdown


def _load_benchmark_aligned(
    benchmark_id: str | None,
    currency: str,
    nav_dates: list[date],
    initial_nav: float,
    price_loader: PriceLoader,
) -> pd.Series | None:
    if not benchmark_id or not nav_dates:
        return None
    try:
        raw, _ = price_loader(benchmark_id, currency)
    except Exception:
        return None
    if raw.empty:
        return None
    all_dates = sorted(set(raw.index) | set(nav_dates))
    aligned = raw.reindex(all_dates).ffill().reindex(nav_dates).dropna()
    if aligned.empty:
        return None
    base = float(aligned.iloc[0])
    if base <= 0:
        return None
    return aligned / base * initial_nav


def _calendar_returns(
    nav_net: pd.Series,
    nav_gross: pd.Series,
    benchmark: pd.Series | None,
) -> list[CalendarReturnRow]:
    if len(nav_net) < 2:
        return []
    years = sorted({d.year for d in nav_net.index})
    rows: list[CalendarReturnRow] = []
    for yr in years:
        yr_dates = [d for d in nav_net.index if d.year == yr]
        if not yr_dates:
            continue
        first_d = yr_dates[0]
        last_d = yr_dates[-1]
        # Anchor to last observation of prior year if available, else first observation of year.
        prior_dates = [d for d in nav_net.index if d.year < yr]
        anchor = prior_dates[-1] if prior_dates else first_d
        if anchor == last_d:
            continue
        net_r = float(nav_net.loc[last_d]) / float(nav_net.loc[anchor]) - 1.0
        gross_r = float(nav_gross.loc[last_d]) / float(nav_gross.loc[anchor]) - 1.0
        bench_r = None
        if benchmark is not None and anchor in benchmark.index and last_d in benchmark.index:
            b0 = float(benchmark.loc[anchor])
            if b0 > 0:
                bench_r = _finite(float(benchmark.loc[last_d]) / b0 - 1.0)
        rows.append(
            CalendarReturnRow(
                year=yr,
                net_return=float(net_r),
                gross_return=float(gross_r),
                benchmark_return=bench_r,
            )
        )
    return rows


def _drift_and_positions(
    last_val: dict[str, Any] | None,
    latest_rebalance: dict[str, Any] | None,
) -> tuple[list[PositionSnapshot], float | None]:
    if last_val is None:
        return [], None
    targets: dict[tuple[str, str], float] = {}
    if latest_rebalance is not None:
        for h in latest_rebalance["holdings"]:
            targets[(h["kind"], h["id"])] = float(h["weight"])

    snapshots: list[PositionSnapshot] = []
    max_abs_drift: float | None = None
    for pos in last_val["positions"]:
        key = (pos["kind"], pos["id"])
        target_w = targets.get(key)
        drift = (float(pos["weight"]) - target_w) if target_w is not None else None
        if drift is not None:
            abs_d = abs(drift)
            max_abs_drift = abs_d if max_abs_drift is None else max(max_abs_drift, abs_d)
        snapshots.append(
            PositionSnapshot(
                id=pos["id"],
                kind=pos["kind"],
                label=pos.get("label") or pos["id"],
                shares=float(pos["shares"]),
                price=float(pos["price"]),
                price_date=pos["price_date"],
                staleness_days=int(pos["staleness_days"]),
                fx_rate=float(pos.get("fx_rate", 1.0)),
                value=float(pos["value"]),
                weight=float(pos["weight"]),
                target_weight=target_w,
                drift=drift,
            )
        )
    snapshots.sort(key=lambda p: p.weight, reverse=True)
    return snapshots, max_abs_drift


def _status_badge(
    last_val: dict[str, Any] | None,
    max_abs_drift: float | None,
    drift_threshold_bps: float | None,
) -> ValuationStatusBadge:
    if last_val is None:
        return "unvalued"
    if (
        drift_threshold_bps is not None
        and max_abs_drift is not None
        and max_abs_drift * 10_000.0 >= drift_threshold_bps
    ):
        return "drift"
    if last_val["is_provisional"]:
        return "provisional"
    return "ok"


def build_portfolio_summary(
    store: LiveStore,
    portfolio: dict[str, Any],
    *,
    price_loader: PriceLoader = fde_price_loader,
) -> PortfolioSummary:
    """Build one catalog summary row for a live portfolio."""
    pid = portfolio["id"]
    vals = store.get_valuations(pid)
    rebalances = store.list_rebalances(pid, executed_only=True)
    latest_reb = rebalances[-1] if rebalances else None
    last_val = vals[-1] if vals else None

    holdings_def = latest_reb["holdings"] if latest_reb else []
    sleeve_count = sum(1 for h in holdings_def if h["kind"] == "sleeve")
    holding_count = len(holdings_def)

    if not vals:
        return PortfolioSummary(
            id=pid,
            name=portfolio["name"],
            management_type=portfolio["management_type"],
            lineup=portfolio["lineup"],
            profile_label=portfolio["profile_label"],
            currency=portfolio["currency"],
            inception_date=portfolio["inception_date"],
            management_fee_bps=portfolio["management_fee_bps"],
            transaction_fee_bps=portfolio["transaction_fee_bps"],
            benchmark_id=portfolio["benchmark_id"],
            status=portfolio["status"],
            status_badge="unvalued",
            sleeve_count=sleeve_count,
            holding_count=holding_count,
        )

    dates = [date.fromisoformat(v["val_date"]) for v in vals]
    nav_net = pd.Series([v["nav_net"] for v in vals], index=dates)
    nav_gross = pd.Series([v["nav_gross"] for v in vals], index=dates)
    bench = _load_benchmark_aligned(
        portfolio["benchmark_id"],
        portfolio["currency"],
        dates,
        float(portfolio["initial_nav"]),
        price_loader,
    )
    metrics, _ = _compute_metrics(nav_net, nav_gross, bench)
    _, max_abs_drift = _drift_and_positions(last_val, latest_reb)

    return PortfolioSummary(
        id=pid,
        name=portfolio["name"],
        management_type=portfolio["management_type"],
        lineup=portfolio["lineup"],
        profile_label=portfolio["profile_label"],
        currency=portfolio["currency"],
        inception_date=portfolio["inception_date"],
        management_fee_bps=portfolio["management_fee_bps"],
        transaction_fee_bps=portfolio["transaction_fee_bps"],
        benchmark_id=portfolio["benchmark_id"],
        status=portfolio["status"],
        last_val_date=last_val["val_date"] if last_val else None,
        nav_net=last_val["nav_net"] if last_val else None,
        nav_gross=last_val["nav_gross"] if last_val else None,
        is_provisional=bool(last_val["is_provisional"]) if last_val else False,
        max_staleness_days=int(last_val["max_staleness_days"]) if last_val else 0,
        max_abs_drift=max_abs_drift,
        status_badge=_status_badge(last_val, max_abs_drift, portfolio["drift_threshold_bps"]),
        returns=metrics.returns,
        volatility=metrics.volatility,
        max_drawdown=metrics.max_drawdown,
        excess_return=metrics.excess_return,
        sleeve_count=sleeve_count,
        holding_count=holding_count,
    )


def build_portfolio_detail(
    store: LiveStore,
    portfolio_id: str,
    *,
    price_loader: PriceLoader = fde_price_loader,
) -> PortfolioDetailResponse:
    """Build the full factsheet payload for one live portfolio."""
    portfolio = store.get_portfolio(portfolio_id)
    vals = store.get_valuations(portfolio_id)
    rebalances = store.list_rebalances(portfolio_id)
    executed = [r for r in rebalances if r["status"] == "executed"]
    latest_reb = executed[-1] if executed else None
    last_val = vals[-1] if vals else None

    dates = [date.fromisoformat(v["val_date"]) for v in vals]
    nav_net = pd.Series([v["nav_net"] for v in vals], index=dates) if vals else pd.Series(dtype=float)
    nav_gross = pd.Series([v["nav_gross"] for v in vals], index=dates) if vals else pd.Series(dtype=float)
    bench = _load_benchmark_aligned(
        portfolio["benchmark_id"],
        portfolio["currency"],
        dates,
        float(portfolio["initial_nav"]),
        price_loader,
    )
    metrics, drawdown = _compute_metrics(nav_net, nav_gross, bench)
    positions, max_abs_drift = _drift_and_positions(last_val, latest_reb)
    summary = build_portfolio_summary(store, portfolio, price_loader=price_loader)
    summary.max_abs_drift = max_abs_drift

    val_points = [
        ValuationPoint(
            date=v["val_date"],
            nav_gross=v["nav_gross"],
            nav_net=v["nav_net"],
            cash_weight=v["cash_weight"],
            is_provisional=v["is_provisional"],
            max_staleness_days=v["max_staleness_days"],
        )
        for v in vals
    ]
    bench_points = (
        [(d.isoformat(), float(val)) for d, val in bench.items()]
        if bench is not None
        else []
    )
    dd_points = [(d.isoformat(), float(val)) for d, val in drawdown.items()] if not drawdown.empty else []

    return PortfolioDetailResponse(
        portfolio=summary,
        notes=portfolio["notes"],
        signal_rule_id=portfolio["signal_rule_id"],
        indicator_ids=portfolio["indicator_ids"],
        drift_threshold_bps=portfolio["drift_threshold_bps"],
        metrics=metrics,
        valuations=val_points,
        benchmark_series=bench_points,
        drawdown_series=dd_points,
        calendar_returns=_calendar_returns(nav_net, nav_gross, bench),
        current_positions=positions,
        cash_weight=float(last_val["cash_weight"]) if last_val else 0.0,
        rebalances=[RebalanceEventResponse(**r) for r in rebalances],
    )
