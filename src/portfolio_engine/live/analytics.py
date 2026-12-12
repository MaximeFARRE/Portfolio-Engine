"""Performance, risk, benchmark and drift analytics for live strategy portfolios."""

from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd

from portfolio_engine import data
from portfolio_engine.live.contracts import (
    BreakdownSlice,
    CalendarReturnRow,
    ComparePortfolioEntry,
    ComparePortfoliosResponse,
    CompositionResponse,
    ContributionRow,
    LiveMetrics,
    LookThroughHolding,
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
    up_capture = None
    down_capture = None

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
                up_mask = r["b"] > 0.0
                if up_mask.any():
                    b_up = float(r.loc[up_mask, "b"].mean())
                    if b_up > 0:
                        up_capture = _finite(float(r.loc[up_mask, "p"].mean()) / b_up)
                down_mask = r["b"] < 0.0
                if down_mask.any():
                    b_down = float(r.loc[down_mask, "b"].mean())
                    if b_down < 0:
                        down_capture = _finite(float(r.loc[down_mask, "p"].mean()) / b_down)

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
        up_capture=up_capture,
        down_capture=down_capture,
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
            source_experiment_id=portfolio.get("source_experiment_id"),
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
        source_experiment_id=portfolio.get("source_experiment_id"),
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


def _fde_meta_safe(series_id: str) -> dict[str, Any]:
    try:
        meta = data.metadata(series_id)
        return meta if isinstance(meta, dict) else {}
    except Exception:
        return {}


def _compute_lookthrough_raw(
    store: LiveStore,
    portfolio_id: str,
    scale: float = 1.0,
    source_label: str = "Direct",
    visited: set[str] | None = None,
) -> tuple[dict[str, dict[str, Any]], float]:
    """Recursively expand sleeves into underlying FDE funds + aggregated cash."""
    seen = set() if visited is None else set(visited)
    if portfolio_id in seen:
        return {}, 0.0
    seen.add(portfolio_id)

    vals = store.get_valuations(portfolio_id)
    if vals:
        last = vals[-1]
        positions = last["positions"]
        cash_w = float(last["cash_weight"])
    else:
        rebs = store.list_rebalances(portfolio_id, executed_only=True)
        if not rebs:
            return {}, scale
        positions = [
            {
                "id": h["id"],
                "kind": h["kind"],
                "label": h["id"],
                "weight": float(h["weight"]),
                "price_date": None,
                "staleness_days": 0,
            }
            for h in rebs[-1]["holdings"]
        ]
        cash_w = float(rebs[-1]["cash_weight"])

    agg_funds: dict[str, dict[str, Any]] = {}
    agg_cash = scale * cash_w

    for pos in positions:
        w = scale * float(pos["weight"])
        if w <= 0:
            continue
        if pos["kind"] == "sleeve":
            sleeve_meta = store.get_portfolio(pos["id"])
            child_funds, child_cash = _compute_lookthrough_raw(
                store,
                pos["id"],
                scale=w,
                source_label=sleeve_meta["name"],
                visited=seen,
            )
            agg_cash += child_cash
            for fid, finfo in child_funds.items():
                if fid not in agg_funds:
                    agg_funds[fid] = {
                        "label": finfo["label"],
                        "weight": finfo["weight"],
                        "sources": list(finfo["sources"]),
                        "price_date": finfo["price_date"],
                        "staleness_days": finfo["staleness_days"],
                    }
                else:
                    agg_funds[fid]["weight"] += finfo["weight"]
                    for src in finfo["sources"]:
                        if src not in agg_funds[fid]["sources"]:
                            agg_funds[fid]["sources"].append(src)
                    agg_funds[fid]["staleness_days"] = max(
                        agg_funds[fid]["staleness_days"], finfo["staleness_days"]
                    )
        else:
            fid = pos["id"]
            if fid not in agg_funds:
                agg_funds[fid] = {
                    "label": pos.get("label") or fid,
                    "weight": w,
                    "sources": [source_label],
                    "price_date": pos.get("price_date"),
                    "staleness_days": int(pos.get("staleness_days", 0)),
                }
            else:
                agg_funds[fid]["weight"] += w
                if source_label not in agg_funds[fid]["sources"]:
                    agg_funds[fid]["sources"].append(source_label)
                agg_funds[fid]["staleness_days"] = max(
                    agg_funds[fid]["staleness_days"], int(pos.get("staleness_days", 0))
                )

    return agg_funds, agg_cash


def _build_lookthrough_holdings(
    store: LiveStore, portfolio_id: str
) -> tuple[list[LookThroughHolding], float, float | None]:
    raw_funds, cash_w = _compute_lookthrough_raw(store, portfolio_id)
    holdings: list[LookThroughHolding] = []
    ter_weighted_sum = 0.0
    ter_covered_weight = 0.0

    for sid, info in raw_funds.items():
        local = store.get_fund_metadata(sid) or {}
        fde = _fde_meta_safe(sid)
        ter = local.get("ter_bps")
        if ter is not None and np.isfinite(float(ter)):
            ter_weighted_sum += float(ter) * info["weight"]
            ter_covered_weight += info["weight"]
        holdings.append(
            LookThroughHolding(
                series_id=sid,
                label=str(fde.get("name") or info["label"] or sid),
                weight=float(info["weight"]),
                sources=info["sources"],
                currency=fde.get("currency"),
                isin=local.get("isin"),
                asset_class=local.get("asset_class"),
                region=local.get("region"),
                category=local.get("category"),
                ter_bps=float(ter) if ter is not None else None,
                srri=int(local["srri"]) if local.get("srri") is not None else None,
                manager=local.get("manager"),
                price_date=info["price_date"],
                staleness_days=int(info["staleness_days"]),
            )
        )
    holdings.sort(key=lambda h: h.weight, reverse=True)
    weighted_ter = _finite(ter_weighted_sum / ter_covered_weight) if ter_covered_weight > 0 else None
    return holdings, float(cash_w), weighted_ter


def _breakdown(
    holdings: list[LookThroughHolding],
    cash_weight: float,
    attr: str,
    cash_label: str = "Trésorerie",
    fallback: str = "Non classé",
) -> list[BreakdownSlice]:
    buckets: dict[str, float] = {}
    for h in holdings:
        key = getattr(h, attr) or fallback
        buckets[key] = buckets.get(key, 0.0) + h.weight
    if cash_weight > 1e-6:
        buckets[cash_label] = buckets.get(cash_label, 0.0) + cash_weight
    slices = [BreakdownSlice(label=k, weight=float(v)) for k, v in buckets.items()]
    slices.sort(key=lambda s: s.weight, reverse=True)
    return slices


def _direct_contributions(vals: list[dict[str, Any]]) -> list[ContributionRow]:
    """Compute approximate return contribution of each direct holding since first valuation."""
    if len(vals) < 2:
        return []
    first_pos = {(p["kind"], p["id"]): p for p in vals[0]["positions"]}
    last_pos = vals[-1]["positions"]
    rows: list[ContributionRow] = []
    for pos in last_pos:
        key = (pos["kind"], pos["id"])
        w_last = float(pos["weight"])
        start = first_pos.get(key)
        ret = None
        contrib = None
        if start is not None and float(start["price"]) > 0:
            ret = _finite(float(pos["price"]) / float(start["price"]) - 1.0)
            avg_w = 0.5 * (float(start["weight"]) + w_last)
            contrib = _finite(avg_w * ret) if ret is not None else None
        rows.append(
            ContributionRow(
                id=pos["id"],
                kind=pos["kind"],
                label=pos.get("label") or pos["id"],
                weight=w_last,
                return_pct=ret,
                contribution=contrib,
            )
        )
    rows.sort(key=lambda r: abs(r.contribution or 0.0), reverse=True)
    return rows


def build_portfolio_composition(
    store: LiveStore, portfolio_id: str
) -> CompositionResponse:
    """Build direct positions, recursive look-through, breakdowns and weighted TER."""
    portfolio = store.get_portfolio(portfolio_id)
    vals = store.get_valuations(portfolio_id)
    executed = store.list_rebalances(portfolio_id, executed_only=True)
    latest_reb = executed[-1] if executed else None
    last_val = vals[-1] if vals else None

    direct_positions, _ = _drift_and_positions(last_val, latest_reb)
    lt_holdings, lt_cash, weighted_ter = _build_lookthrough_holdings(store, portfolio_id)

    return CompositionResponse(
        portfolio_id=portfolio["id"],
        as_of=last_val["val_date"] if last_val else None,
        direct_positions=direct_positions,
        direct_cash_weight=float(last_val["cash_weight"]) if last_val else 0.0,
        lookthrough_holdings=lt_holdings,
        lookthrough_cash_weight=lt_cash,
        weighted_ter_bps=weighted_ter,
        by_asset_class=_breakdown(lt_holdings, lt_cash, "asset_class"),
        by_region=_breakdown(lt_holdings, lt_cash, "region"),
        by_currency=_breakdown(lt_holdings, lt_cash, "currency", cash_label=portfolio["currency"]),
        by_category=_breakdown(lt_holdings, lt_cash, "category"),
        contributions=_direct_contributions(vals),
    )


def compare_portfolios(
    store: LiveStore,
    portfolio_ids: list[str],
    *,
    price_loader: PriceLoader = fde_price_loader,
) -> ComparePortfoliosResponse:
    """Compare 2 to N live portfolios side by side on normalized base 100 and look-through."""
    unique_ids = list(dict.fromkeys(portfolio_ids))
    if len(unique_ids) < 2:
        raise ValueError("Select at least two distinct portfolios to compare")

    val_series: dict[str, pd.Series] = {}
    gross_series: dict[str, pd.Series] = {}
    portfolios: dict[str, dict[str, Any]] = {}
    for pid in unique_ids:
        p = store.get_portfolio(pid)
        portfolios[pid] = p
        vals = store.get_valuations(pid)
        if vals:
            dates = [date.fromisoformat(v["val_date"]) for v in vals]
            val_series[pid] = pd.Series([v["nav_net"] for v in vals], index=dates)
            gross_series[pid] = pd.Series([v["nav_gross"] for v in vals], index=dates)
        else:
            val_series[pid] = pd.Series(dtype=float)
            gross_series[pid] = pd.Series(dtype=float)

    # Determine common date window when all portfolios have overlapping valuations.
    non_empty = [s for s in val_series.values() if not s.empty]
    common_start: date | None = None
    common_end: date | None = None
    if len(non_empty) == len(unique_ids):
        start_c = max(s.index[0] for s in non_empty)
        end_c = min(s.index[-1] for s in non_empty)
        if start_c <= end_c:
            common_start, common_end = start_c, end_c

    entries: list[ComparePortfolioEntry] = []
    for pid in unique_ids:
        p = portfolios[pid]
        summary = build_portfolio_summary(store, p, price_loader=price_loader)
        net_s = val_series[pid]
        gross_s = gross_series[pid]
        if common_start is not None and common_end is not None and not net_s.empty:
            sliced_net = net_s[(net_s.index >= common_start) & (net_s.index <= common_end)]
            sliced_gross = gross_s[(gross_s.index >= common_start) & (gross_s.index <= common_end)]
        else:
            sliced_net = net_s
            sliced_gross = gross_s

        bench = _load_benchmark_aligned(
            p["benchmark_id"],
            p["currency"],
            list(sliced_net.index),
            100.0,
            price_loader,
        )
        metrics, _ = _compute_metrics(sliced_net, sliced_gross, bench)
        base_100: list[tuple[str, float]] = []
        if not sliced_net.empty and float(sliced_net.iloc[0]) > 0:
            norm = sliced_net / float(sliced_net.iloc[0]) * 100.0
            base_100 = [(d.isoformat(), float(v)) for d, v in norm.items()]

        lt_holdings, lt_cash, weighted_ter = _build_lookthrough_holdings(store, pid)
        entries.append(
            ComparePortfolioEntry(
                portfolio=summary,
                metrics=metrics,
                base_100_series=base_100,
                lookthrough=lt_holdings,
                lookthrough_cash_weight=lt_cash,
                weighted_ter_bps=weighted_ter,
            )
        )

    return ComparePortfoliosResponse(
        common_start=common_start.isoformat() if common_start else None,
        common_end=common_end.isoformat() if common_end else None,
        entries=entries,
    )
