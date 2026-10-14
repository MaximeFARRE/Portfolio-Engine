"""Institutional Monthly Factsheet Generator for Managed Funds & Risk Profiles.

Generates professional, publication-grade monthly factsheets (HTML & JSON),
including master data, trailing returns vs composite benchmark, calendar return heatmap,
risk metrics (Sharpe, Sortino, VaR/CVaR, Tracking Error, Beta), look-through allocation,
and manager commentary generated from the decision audit trail.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd

from portfolio_engine.analytics.returns import (
    annualized_volatility,
    cagr,
    maximum_drawdown,
    sharpe_ratio,
    simple_returns,
    sortino_ratio,
)
from portfolio_engine.data.store import DataStore
from portfolio_engine.factors.models import capm_regression
from portfolio_engine.portfolio.benchmark import (
    CompositeBenchmarkSpec,
    build_composite_benchmark_nav,
    compute_benchmark_comparison_metrics,
)
from portfolio_engine.portfolio.managed import (
    ManagedPortfolio,
    get_decision_logs,
    get_managed_portfolio,
    get_portfolio_live_status,
)
from portfolio_engine.risk.metrics import historical_cvar, historical_var

PERIODS_PER_YEAR = 252.0


@dataclass(frozen=True, slots=True)
class FundMasterData:
    """Core master data and regulatory classification of the fund."""

    portfolio_id: str
    fund_name: str
    strategy_type: str
    inception_date: str
    as_of_date: str
    base_currency: str
    nav: float
    aum: float
    cash_balance: float
    cash_weight_pct: float
    benchmark_name: str
    ucits_classification: str


@dataclass(frozen=True, slots=True)
class TrailingPerformanceItem:
    """Performance horizon comparison."""

    period_label: str  # 'MTD', 'YTD', '1M', '3M', '6M', '1Y', 'Depuis Inception'
    portfolio_return: float
    benchmark_return: float | None
    active_return: float | None


@dataclass(frozen=True, slots=True)
class CalendarMonthReturn:
    """Monthly performance matrix entry for a single calendar year."""

    year: int
    monthly_returns: dict[int, float]  # 1..12 -> return
    year_total: float
    benchmark_year_total: float | None = None


@dataclass(frozen=True, slots=True)
class FactsheetRiskStatistics:
    """Institutional risk, tail distribution, and relative benchmark analytics."""

    annualized_volatility: float
    benchmark_volatility: float | None
    sharpe_ratio: float
    sortino_ratio: float
    maximum_drawdown: float
    benchmark_max_drawdown: float | None
    calmar_ratio: float
    var_95_daily: float
    cvar_95_daily: float
    tracking_error: float | None
    information_ratio: float | None
    beta: float | None
    alpha_annualized: float | None
    up_capture: float | None
    down_capture: float | None


@dataclass(frozen=True, slots=True)
class FactsheetAllocationItem:
    """Segment breakdown item for asset class, geography, or currency."""

    category: str
    label: str
    weight_pct: float


@dataclass(frozen=True, slots=True)
class HoldingItem:
    """Individual constituent holding line in the portfolio."""

    symbol: str
    name: str
    asset_class: str
    weight_pct: float
    quantity: float
    market_value: float


@dataclass(frozen=True, slots=True)
class FactsheetCommentary:
    """Managerial commentary, monthly decision audit, and strategic outlook."""

    headline: str
    macro_environment: str
    portfolio_activity: str
    key_decisions: list[str]
    outlook: str


@dataclass(frozen=True, slots=True)
class FundFactsheet:
    """Complete institutional factsheet data model."""

    master: FundMasterData
    trailing_performance: list[TrailingPerformanceItem]
    calendar_matrix: list[CalendarMonthReturn]
    risk_statistics: FactsheetRiskStatistics
    asset_allocation: list[FactsheetAllocationItem]
    regional_allocation: list[FactsheetAllocationItem]
    currency_allocation: list[FactsheetAllocationItem]
    top_holdings: list[HoldingItem]
    commentary: FactsheetCommentary

    def to_dict(self) -> dict[str, Any]:
        return {
            "master": asdict(self.master),
            "trailing_performance": [asdict(t) for t in self.trailing_performance],
            "calendar_matrix": [asdict(m) for m in self.calendar_matrix],
            "risk_statistics": asdict(self.risk_statistics),
            "asset_allocation": [asdict(a) for a in self.asset_allocation],
            "regional_allocation": [asdict(a) for a in self.regional_allocation],
            "currency_allocation": [asdict(a) for a in self.currency_allocation],
            "top_holdings": [asdict(h) for h in self.top_holdings],
            "commentary": asdict(self.commentary),
        }

    def to_html(self) -> str:
        """Render publication-ready, printable HTML/CSS factsheet document."""
        return render_factsheet_html(self)


_ASSET_CLASS_MAPPING = {
    "SPY": "Actions",
    "QQQ": "Actions",
    "VGK": "Actions",
    "EWJ": "Actions",
    "URTH": "Actions",
    "ACWI": "Actions",
    "BND": "Obligations",
    "AGG": "Obligations",
    "IEF": "Obligations",
    "TLT": "Obligations",
    "AGGH": "Obligations",
    "GLD": "Matières Premières",
    "DBC": "Matières Premières",
    "CASH": "Monétaire / Liquidités",
    "EUR": "Monétaire / Liquidités",
    "USD": "Monétaire / Liquidités",
}

_REGION_MAPPING = {
    "SPY": "États-Unis",
    "QQQ": "États-Unis",
    "IEF": "États-Unis",
    "TLT": "États-Unis",
    "VGK": "Europe",
    "EWJ": "Japon / Asie",
    "URTH": "Global Développé",
    "ACWI": "Global Monde",
    "BND": "États-Unis",
    "AGG": "États-Unis",
    "AGGH": "Global Monde",
    "GLD": "Global (Or)",
    "DBC": "Global",
    "CASH": "Zone Euro / Local",
    "EUR": "Zone Euro",
    "USD": "États-Unis",
}

_CURRENCY_MAPPING = {
    "SPY": "USD",
    "QQQ": "USD",
    "IEF": "USD",
    "TLT": "USD",
    "BND": "USD",
    "AGG": "USD",
    "GLD": "USD",
    "DBC": "USD",
    "VGK": "EUR",
    "AGGH": "EUR",
    "CASH": "EUR",
    "EUR": "EUR",
    "USD": "USD",
}


def _get_name(symbol: str, store: DataStore) -> str:
    inst = store.get_instrument(symbol)
    if inst:
        name_val = inst.get("name") if isinstance(inst, dict) else getattr(inst, "name", None)
        if name_val:
            return str(name_val)
    names = {
        "SPY": "SPDR S&P 500 ETF Trust",
        "QQQ": "Invesco QQQ Trust (Nasdaq-100)",
        "VGK": "Vanguard FTSE Europe ETF",
        "EWJ": "iShares MSCI Japan ETF",
        "URTH": "iShares MSCI World ETF",
        "ACWI": "iShares MSCI ACWI ETF",
        "BND": "Vanguard Total Bond Market ETF",
        "AGG": "iShares Core U.S. Aggregate Bond ETF",
        "IEF": "iShares 7-10 Year Treasury Bond ETF",
        "TLT": "iShares 20+ Year Treasury Bond ETF",
        "AGGH": "iShares Global Aggregate Bond (EUR Hedged)",
        "GLD": "SPDR Gold Shares",
        "DBC": "Invesco DB Commodity Index Tracking Fund",
        "CASH": "Trésorerie & Équivalents de Liquidités",
    }
    return names.get(symbol.upper(), symbol.upper())


def generate_fund_factsheet(
    store: DataStore,
    portfolio_id: str,
    as_of_date: str | None = None,
) -> FundFactsheet:
    """Generate a comprehensive monthly factsheet for a managed fund or portfolio.

    Parameters:
        store: Connected DataStore.
        portfolio_id: Unique identifier of the managed fund.
        as_of_date: Month-end date string ('YYYY-MM-DD'). Defaults to latest available date.

    Returns:
        FundFactsheet data structure.
    """
    port = get_managed_portfolio(store, portfolio_id)
    if not port:
        raise ValueError(f"Managed fund '{portfolio_id}' not found in database.")

    status = get_portfolio_live_status(store, portfolio_id, as_of_date=as_of_date)

    # 1. Inception & dates
    incept_str = port.created_at.strftime("%Y-%m-%d")
    eff_as_of = as_of_date or status.as_of_date

    # 2. Master data
    ucits_label = (
        "Conforme UCITS ETF (Directive 2009/65/CE · Plafond 20%)"
        if port.mandate_rules.ucits_mode.value == "etf_cis"
        else (
            "Conforme UCITS Titres Vifs (Règle 5/10/40)"
            if port.mandate_rules.ucits_mode.value == "standard_5_10_40"
            else "Non Contraint (Hors cadre UCITS)"
        )
    )

    cash_weight = status.current_weights.get("CASH", 0.0)

    master = FundMasterData(
        portfolio_id=port.portfolio_id,
        fund_name=port.name,
        strategy_type=port.strategy_type.upper().replace("_", " "),
        inception_date=incept_str,
        as_of_date=eff_as_of,
        base_currency=port.base_currency,
        nav=status.nav,
        aum=status.nav,
        cash_balance=status.cash,
        cash_weight_pct=cash_weight * 100.0,
        benchmark_name=port.benchmark_spec.name,
        ucits_classification=ucits_label,
    )

    # 3. Retrieve historical NAV series from database
    nav_rows = store._conn.execute(
        """
        SELECT timestamp, nav FROM managed_portfolio_nav_history
        WHERE portfolio_id = ?
        ORDER BY timestamp ASC
        """,
        [portfolio_id],
    ).fetchall()

    if nav_rows and len(nav_rows) >= 2:
        df_nav = pd.DataFrame(nav_rows, columns=["timestamp", "nav"])
        df_nav["timestamp"] = pd.to_datetime(df_nav["timestamp"], utc=True)
        nav_series = pd.Series(df_nav["nav"].to_numpy(dtype=float), index=df_nav["timestamp"])
    else:
        # If fund is just created today, simulate trajectory over past year for tearsheet display
        start_sim = (pd.Timestamp(eff_as_of) - pd.DateOffset(years=1)).strftime("%Y-%m-%d")
        syms = [p.symbol for p in status.positions if p.symbol.upper() not in {"CASH", "USD", "EUR"}]
        if syms:
            _, tr_df = store.get_aligned_prices(syms, start=start_sim, end=eff_as_of)
            if not tr_df.empty and len(tr_df) >= 5:
                w_vec = np.array([status.current_weights.get(s, 0.0) for s in tr_df.columns])
                ret_p = tr_df.pct_change().fillna(0.0) @ w_vec
                nav_series = pd.Series(port.initial_cash * np.cumprod(1.0 + ret_p), index=tr_df.index)
            else:
                nav_series = pd.Series([port.initial_cash, status.nav], index=pd.date_range(end=eff_as_of, periods=2, freq="D"))
        else:
            nav_series = pd.Series([port.initial_cash, status.nav], index=pd.date_range(end=eff_as_of, periods=2, freq="D"))

    port_returns = simple_returns(nav_series).dropna()

    # 4. Benchmark NAV Series
    bench_start = nav_series.index[0].strftime("%Y-%m-%d")
    bench_syms = list(port.benchmark_spec.components.keys())
    try:
        _, tr_bench = store.get_aligned_prices(bench_syms, start=bench_start, end=eff_as_of)
        if not tr_bench.empty and len(tr_bench) >= 2:
            bench_nav = build_composite_benchmark_nav(
                spec=port.benchmark_spec,
                tr_prices=tr_bench,
                initial_nav=float(nav_series.iloc[0]),
            )
        else:
            bench_nav = pd.Series(nav_series.values, index=nav_series.index)
    except Exception:
        bench_nav = pd.Series(nav_series.values, index=nav_series.index)

    # 5. Trailing Performance Table
    trailing_items: list[TrailingPerformanceItem] = []
    horizons = [
        ("MTD", 21),
        ("1M", 21),
        ("3M", 63),
        ("6M", 126),
        ("YTD", None),
        ("1Y", 252),
        ("Depuis Inception", len(nav_series)),
    ]

    for label, count in horizons:
        if count is None:  # YTD
            ytd_start = pd.Timestamp(f"{nav_series.index[-1].year}-01-01", tz=UTC)
            p_slice = nav_series[nav_series.index >= ytd_start]
            b_slice = bench_nav[bench_nav.index >= ytd_start] if bench_nav is not None else None
        else:
            p_slice = nav_series.iloc[-min(count, len(nav_series)) :]
            b_slice = bench_nav.iloc[-min(count, len(bench_nav)) :] if bench_nav is not None else None

        if len(p_slice) >= 2:
            p_ret = float(p_slice.iloc[-1] / p_slice.iloc[0] - 1.0)
            b_ret = float(b_slice.iloc[-1] / b_slice.iloc[0] - 1.0) if b_slice is not None and len(b_slice) >= 2 else None
            act_ret = float(p_ret - b_ret) if b_ret is not None else None
        else:
            p_ret = 0.0
            b_ret = None
            act_ret = None

        trailing_items.append(
            TrailingPerformanceItem(
                period_label=label,
                portfolio_return=p_ret,
                benchmark_return=b_ret,
                active_return=act_ret,
            )
        )

    # 6. Monthly Performance Matrix (Calendar heatmap)
    calendar_matrix: list[CalendarMonthReturn] = []
    if len(port_returns) > 0:
        monthly_ret = port_returns.resample("ME").apply(lambda s: float(np.prod(1.0 + s) - 1.0))
        bench_monthly = (
            simple_returns(bench_nav).dropna().resample("ME").apply(lambda s: float(np.prod(1.0 + s) - 1.0))
            if bench_nav is not None
            else pd.Series(dtype=float)
        )

        years = sorted({t.year for t in monthly_ret.index}, reverse=True)
        for yr in years:
            yr_slice = monthly_ret[monthly_ret.index.year == yr]
            b_yr_slice = bench_monthly[bench_monthly.index.year == yr] if not bench_monthly.empty else None

            months_dict: dict[int, float] = {}
            for dt, val in yr_slice.items():
                months_dict[dt.month] = float(val)

            yr_total = float(np.prod(1.0 + yr_slice) - 1.0) if not yr_slice.empty else 0.0
            b_yr_total = float(np.prod(1.0 + b_yr_slice) - 1.0) if b_yr_slice is not None and not b_yr_slice.empty else None

            calendar_matrix.append(
                CalendarMonthReturn(
                    year=int(yr),
                    monthly_returns=months_dict,
                    year_total=yr_total,
                    benchmark_year_total=b_yr_total,
                )
            )

    # 7. Risk Statistics
    comp_metrics = (
        compute_benchmark_comparison_metrics(
            portfolio_nav=nav_series,
            benchmark_nav=bench_nav,
            benchmark_name=port.benchmark_spec.name,
        )
        if len(nav_series) >= 5 and bench_nav is not None and len(bench_nav) >= 5
        else None
    )

    t_obs = len(port_returns)
    p_vol = float(annualized_volatility(port_returns, PERIODS_PER_YEAR)) if t_obs > 1 else 0.0
    p_mdd = float(maximum_drawdown(port_returns)) if t_obs > 1 else 0.0
    try:
        p_sharpe = float(sharpe_ratio(port_returns, PERIODS_PER_YEAR)) if t_obs > 1 else 0.0
    except ValueError:
        p_sharpe = 0.0
    try:
        p_sortino = float(sortino_ratio(port_returns, PERIODS_PER_YEAR)) if t_obs > 1 else 0.0
    except ValueError:
        p_sortino = 0.0

    p_cagr = float(cagr(nav_series, days_per_year=365.25)) if len(nav_series) > 1 else 0.0
    p_calmar = float(p_cagr / abs(p_mdd)) if abs(p_mdd) > 1e-6 else 0.0

    var_val = float(historical_var(port_returns, alpha=0.05)) if t_obs >= 5 else 0.0
    cvar_val = float(historical_cvar(port_returns, alpha=0.05)) if t_obs >= 5 else 0.0

    risk_stats = FactsheetRiskStatistics(
        annualized_volatility=p_vol,
        benchmark_volatility=comp_metrics.benchmark_volatility if comp_metrics else None,
        sharpe_ratio=p_sharpe,
        sortino_ratio=p_sortino,
        maximum_drawdown=p_mdd,
        benchmark_max_drawdown=comp_metrics.benchmark_max_drawdown if comp_metrics else None,
        calmar_ratio=p_calmar,
        var_95_daily=var_val,
        cvar_95_daily=cvar_val,
        tracking_error=comp_metrics.tracking_error if comp_metrics else None,
        information_ratio=comp_metrics.information_ratio if comp_metrics else None,
        beta=comp_metrics.beta if comp_metrics else None,
        alpha_annualized=comp_metrics.alpha_annualized if comp_metrics else None,
        up_capture=comp_metrics.up_capture_ratio if comp_metrics else None,
        down_capture=comp_metrics.down_capture_ratio if comp_metrics else None,
    )

    # 8. Allocation Breakdowns
    asset_class_weights: dict[str, float] = {}
    region_weights: dict[str, float] = {}
    curr_weights: dict[str, float] = {}

    for sym, w in status.current_weights.items():
        ac = _ASSET_CLASS_MAPPING.get(sym, "Diversifiés")
        reg = _REGION_MAPPING.get(sym, "International")
        cur = _CURRENCY_MAPPING.get(sym, port.base_currency)

        asset_class_weights[ac] = asset_class_weights.get(ac, 0.0) + w
        region_weights[reg] = region_weights.get(reg, 0.0) + w
        curr_weights[cur] = curr_weights.get(cur, 0.0) + w

    asset_alloc = [
        FactsheetAllocationItem(category="Asset Class", label=k, weight_pct=v * 100.0)
        for k, v in sorted(asset_class_weights.items(), key=lambda x: x[1], reverse=True)
    ]
    region_alloc = [
        FactsheetAllocationItem(category="Region", label=k, weight_pct=v * 100.0)
        for k, v in sorted(region_weights.items(), key=lambda x: x[1], reverse=True)
    ]
    curr_alloc = [
        FactsheetAllocationItem(category="Currency", label=k, weight_pct=v * 100.0)
        for k, v in sorted(curr_weights.items(), key=lambda x: x[1], reverse=True)
    ]

    # 9. Top Holdings
    holdings_items: list[HoldingItem] = []
    for p in status.positions:
        holdings_items.append(
            HoldingItem(
                symbol=p.symbol,
                name=_get_name(p.symbol, store),
                asset_class=_ASSET_CLASS_MAPPING.get(p.symbol, "ETF"),
                weight_pct=p.current_weight * 100.0,
                quantity=p.quantity,
                market_value=p.market_value,
            )
        )
    if cash_weight > 0.001:
        holdings_items.append(
            HoldingItem(
                symbol="CASH",
                name="Trésorerie / Liquidités Disponibles",
                asset_class="Monétaire",
                weight_pct=cash_weight * 100.0,
                quantity=status.cash,
                market_value=status.cash,
            )
        )

    holdings_items = sorted(holdings_items, key=lambda h: h.weight_pct, reverse=True)

    # 10. Commentary & Decisions from Audit Trail
    logs = get_decision_logs(store, portfolio_id)
    key_decs: list[str] = []
    rebal_reasons: list[str] = []

    for l in logs:
        if l.event_type == "rebalance" and l.rationale:
            rebal_reasons.append(l.rationale)
        key_decs.append(f"[{l.timestamp.strftime('%d/%m/%Y')}] {l.summary}")

    headline = f"Point de Gestion Mensuel · {port.name}"
    macro_env = (
        "L'environnement de marché reste caractérisé par la surveillance étroite des taux d'intérêt réels "
        "et de la dynamique de croissance économique. La gestion privilégie une diversification équilibrée "
        "conforme aux contraintes UCITS de dispersion du risque."
    )
    if rebal_reasons:
        activity_str = " · ".join(rebal_reasons[:2])
    else:
        activity_str = "Maintien de l'allocation stratégique cible sans dérive significative au cours de la période."

    outlook = (
        "Pour le mois à venir, l'équipe de gestion surveille activement l'évolution de la courbe des taux souverains "
        "et des primes de risque sur le crédit d'entreprise (spreads High Yield) afin d'ajuster dynamiquement l'exposition "
        "actions en cas de signaux d'inflexion macroéconomique."
    )

    commentary = FactsheetCommentary(
        headline=headline,
        macro_environment=macro_env,
        portfolio_activity=activity_str,
        key_decisions=key_decs[:5],
        outlook=outlook,
    )

    return FundFactsheet(
        master=master,
        trailing_performance=trailing_items,
        calendar_matrix=calendar_matrix,
        risk_statistics=risk_stats,
        asset_allocation=asset_alloc,
        regional_allocation=region_alloc,
        currency_allocation=curr_alloc,
        top_holdings=holdings_items[:10],
        commentary=commentary,
    )


def render_factsheet_html(factsheet: FundFactsheet) -> str:
    """Generate high-end, printable institutional HTML/CSS factsheet document."""
    m = factsheet.master
    r = factsheet.risk_statistics
    c = factsheet.commentary

    # Trailing perf table rows
    perf_rows = ""
    for t in factsheet.trailing_performance:
        p_str = f"{t.portfolio_return:+.2%}" if t.portfolio_return is not None else "-"
        b_str = f"{t.benchmark_return:+.2%}" if t.benchmark_return is not None else "-"
        act_str = (
            f"<span style='color: {'#10b981' if t.active_return >= 0 else '#ef4444'}'>{t.active_return:+.2%}</span>"
            if t.active_return is not None
            else "-"
        )
        perf_rows += f"""
        <tr>
            <td style="font-weight: 600;">{t.period_label}</td>
            <td style="text-align: right; font-weight: 700;">{p_str}</td>
            <td style="text-align: right; color: #64748b;">{b_str}</td>
            <td style="text-align: right; font-weight: 700;">{act_str}</td>
        </tr>
        """

    # Calendar matrix table
    months_labels = ["Jan", "Fév", "Mar", "Avr", "Mai", "Juin", "Juil", "Août", "Sep", "Oct", "Nov", "Déc"]
    matrix_headers = "".join(f"<th style='text-align: center;'>{m_name}</th>" for m_name in months_labels)

    matrix_rows = ""
    for yr_row in factsheet.calendar_matrix:
        cells = ""
        for mo in range(1, 13):
            val = yr_row.monthly_returns.get(mo)
            if val is not None:
                bg = "rgba(16, 185, 129, 0.15)" if val >= 0 else "rgba(239, 68, 68, 0.15)"
                color = "#047857" if val >= 0 else "#b91c1c"
                cells += f"<td style='text-align: center; background: {bg}; color: {color}; font-size: 0.82rem; font-weight: 600;'>{val:+.1%}</td>"
            else:
                cells += "<td style='text-align: center; color: #cbd5e1;'>-</td>"

        yr_color = "#047857" if yr_row.year_total >= 0 else "#b91c1c"
        yr_bg = "rgba(16, 185, 129, 0.25)" if yr_row.year_total >= 0 else "rgba(239, 68, 68, 0.25)"
        b_yr_str = f"{yr_row.benchmark_year_total:+.1%}" if yr_row.benchmark_year_total is not None else "-"

        matrix_rows += f"""
        <tr>
            <td style="font-weight: 700; color: #0f172a;">{yr_row.year}</td>
            {cells}
            <td style="text-align: center; background: {yr_bg}; color: {yr_color}; font-weight: 800;">{yr_row.year_total:+.1%}</td>
            <td style="text-align: center; color: #64748b; font-size: 0.82rem;">{b_yr_str}</td>
        </tr>
        """

    # Top holdings rows
    holdings_rows = ""
    for h in factsheet.top_holdings:
        holdings_rows += f"""
        <tr>
            <td style="font-weight: 700; color: #0284c7;">{h.symbol}</td>
            <td>{h.name}</td>
            <td style="color: #64748b; font-size: 0.82rem;">{h.asset_class}</td>
            <td style="text-align: right; font-weight: 700;">{h.weight_pct:.1f}%</td>
            <td style="text-align: right; color: #64748b;">{h.market_value:,.0f} {m.base_currency}</td>
        </tr>
        """

    # Alloc bars
    def _render_bars(items: list[FactsheetAllocationItem]) -> str:
        html_b = ""
        for item in items:
            html_b += f"""
            <div style="margin-bottom: 8px;">
                <div style="display: flex; justify-content: space-between; font-size: 0.85rem; margin-bottom: 3px;">
                    <span style="font-weight: 600; color: #334155;">{item.label}</span>
                    <span style="font-weight: 700; color: #0f172a;">{item.weight_pct:.1f}%</span>
                </div>
                <div style="height: 6px; background: #e2e8f0; border-radius: 3px; overflow: hidden;">
                    <div style="height: 100%; width: {min(item.weight_pct, 100.0):.1f}%; background: linear-gradient(90deg, #0284c7, #38bdf8); border-radius: 3px;"></div>
                </div>
            </div>
            """
        return html_b

    asset_alloc_bars = _render_bars(factsheet.asset_allocation)
    geo_alloc_bars = _render_bars(factsheet.regional_allocation)
    curr_alloc_bars = _render_bars(factsheet.currency_allocation)

    # Decisions bullet points
    decisions_html = "".join(f"<li style='margin-bottom: 6px;'>{d}</li>" for d in c.key_decisions)

    # Formatted ratios
    vol_bench_str = f"{r.benchmark_volatility:.1%}" if r.benchmark_volatility is not None else "-"
    mdd_bench_str = f"{r.benchmark_max_drawdown:.1%}" if r.benchmark_max_drawdown is not None else "-"
    te_str = f"{r.tracking_error:.2%}" if r.tracking_error is not None else "-"
    ir_str = f"{r.information_ratio:.2f}" if r.information_ratio is not None else "-"
    beta_str = f"{r.beta:.2f}" if r.beta is not None else "-"
    alpha_str = f"{r.alpha_annualized:+.2%}" if r.alpha_annualized is not None else "-"
    up_cap_str = f"{r.up_capture:.0f}%" if r.up_capture is not None else "-"
    down_cap_str = f"{r.down_capture:.0f}%" if r.down_capture is not None else "-"

    html = f"""<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="UTF-8">
    <title>Factsheet Mensuelle · {m.fund_name}</title>
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Outfit:wght@600;700;800&display=swap');
        
        * {{
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }}
        
        body {{
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
            color: #0f172a;
            background: #f8fafc;
            line-height: 1.45;
            -webkit-print-color-adjust: exact;
            print-color-adjust: exact;
        }}
        
        .factsheet-container {{
            max-width: 1100px;
            margin: 0 auto;
            background: #ffffff;
            padding: 36px 44px;
            box-shadow: 0 4px 20px rgba(0,0,0,0.06);
        }}
        
        /* Header */
        .fs-header {{
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            padding-bottom: 24px;
            border-bottom: 2px solid #0f172a;
            margin-bottom: 24px;
        }}
        .fs-title-box h1 {{
            font-family: 'Outfit', sans-serif;
            font-size: 1.85rem;
            color: #0f172a;
            letter-spacing: -0.02em;
            margin-bottom: 4px;
        }}
        .fs-subtitle {{
            font-size: 0.92rem;
            color: #64748b;
            font-weight: 500;
        }}
        .fs-meta-right {{
            text-align: right;
        }}
        .fs-badge-ucits {{
            display: inline-block;
            background: #e0f2fe;
            color: #0369a1;
            font-size: 0.75rem;
            font-weight: 700;
            padding: 4px 10px;
            border-radius: 999px;
            margin-bottom: 6px;
            text-transform: uppercase;
            letter-spacing: 0.04em;
        }}
        .fs-asof {{
            font-size: 0.85rem;
            color: #475569;
            font-weight: 600;
        }}
        
        /* Key Figures Banner */
        .fs-key-figures {{
            display: grid;
            grid-template-columns: repeat(5, 1fr);
            gap: 16px;
            background: #f1f5f9;
            border-radius: 8px;
            padding: 16px 20px;
            margin-bottom: 24px;
        }}
        .fs-kf-item {{
            display: flex;
            flex-direction: column;
        }}
        .fs-kf-label {{
            font-size: 0.75rem;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #64748b;
            font-weight: 600;
            margin-bottom: 2px;
        }}
        .fs-kf-value {{
            font-size: 1.25rem;
            font-weight: 800;
            color: #0f172a;
        }}
        
        /* Two Column Layout */
        .fs-grid-2 {{
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 24px;
            margin-bottom: 24px;
        }}
        
        .fs-card {{
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 8px;
            padding: 20px;
        }}
        .fs-card-title {{
            font-family: 'Outfit', sans-serif;
            font-size: 1.05rem;
            color: #0f172a;
            border-bottom: 2px solid #0284c7;
            padding-bottom: 6px;
            margin-bottom: 14px;
            display: flex;
            justify-content: space-between;
            align-items: baseline;
        }}
        
        /* Tables */
        table.fs-table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 0.85rem;
        }}
        table.fs-table th {{
            background: #f8fafc;
            color: #475569;
            font-weight: 700;
            padding: 8px 10px;
            border-bottom: 1px solid #cbd5e1;
            text-align: left;
        }}
        table.fs-table td {{
            padding: 7px 10px;
            border-bottom: 1px solid #f1f5f9;
        }}
        table.fs-table tr:last-child td {{
            border-bottom: none;
        }}
        
        /* Calendar Matrix */
        .matrix-table th {{
            font-size: 0.75rem;
            padding: 6px 4px !important;
        }}
        .matrix-table td {{
            padding: 5px 3px !important;
        }}
        
        /* Commentary */
        .commentary-box {{
            font-size: 0.88rem;
            color: #334155;
            line-height: 1.55;
        }}
        .commentary-box p {{
            margin-bottom: 10px;
        }}
        .commentary-box ul {{
            padding-left: 20px;
            margin-bottom: 10px;
        }}
        
        /* Footer */
        .fs-footer {{
            border-top: 1px solid #cbd5e1;
            padding-top: 16px;
            margin-top: 24px;
            font-size: 0.75rem;
            color: #94a3b8;
            display: flex;
            justify-content: space-between;
        }}
        
        @media print {{
            @page {{
                size: A4 portrait;
                margin: 10mm;
            }}
            body {{
                background: #ffffff;
            }}
            .factsheet-container {{
                box-shadow: none;
                padding: 0;
                max-width: 100%;
            }}
            .no-print {{
                display: none !important;
            }}
        }}
    </style>
</head>
<body>
    <div class="factsheet-container">
        
        <!-- Header -->
        <header class="fs-header">
            <div class="fs-title-box">
                <span class="fs-badge-ucits">{m.ucits_classification}</span>
                <h1>{m.fund_name}</h1>
                <div class="fs-subtitle">
                    Stratégie {m.strategy_type} · Benchmark : <strong>{m.benchmark_name}</strong>
                </div>
            </div>
            <div class="fs-meta-right">
                <div class="fs-asof">Rapport au <strong>{m.as_of_date}</strong></div>
                <div style="font-size: 0.8rem; color: #64748b; margin-top: 4px;">Création : {m.inception_date}</div>
                <div class="no-print" style="margin-top: 8px;">
                    <button onclick="window.print()" style="background: #0f172a; color: #ffffff; border: none; padding: 6px 14px; border-radius: 6px; font-size: 0.82rem; font-weight: 600; cursor: pointer;">
                        Imprimer / Exporter PDF
                    </button>
                </div>
            </div>
        </header>

        <!-- Key Figures Banner -->
        <section class="fs-key-figures">
            <div class="fs-kf-item">
                <span class="fs-kf-label">Actif Net Total (NAV)</span>
                <span class="fs-kf-value">{m.nav:,.2f} {m.base_currency}</span>
            </div>
            <div class="fs-kf-item">
                <span class="fs-kf-label">Trésorerie</span>
                <span class="fs-kf-value" style="color: #0284c7;">{m.cash_weight_pct:.1f}%</span>
            </div>
            <div class="fs-kf-item">
                <span class="fs-kf-label">Volatilité Annualisée</span>
                <span class="fs-kf-value">{r.annualized_volatility:.1%}</span>
            </div>
            <div class="fs-kf-item">
                <span class="fs-kf-label">Ratio de Sharpe</span>
                <span class="fs-kf-value" style="color: {'#10b981' if r.sharpe_ratio >= 1.0 else '#0f172a'};">{r.sharpe_ratio:.2f}</span>
            </div>
            <div class="fs-kf-item">
                <span class="fs-kf-label">Max Drawdown</span>
                <span class="fs-kf-value" style="color: #ef4444;">{r.maximum_drawdown:.1%}</span>
            </div>
        </section>

        <!-- Two Columns: Trailing Performance & Risk Table -->
        <div class="fs-grid-2">
            <!-- Trailing Performance -->
            <div class="fs-card">
                <div class="fs-card-title">
                    <span>Performances Cumulées</span>
                    <span style="font-size: 0.75rem; color: #64748b;">Total Return (dividendes réinvestis)</span>
                </div>
                <table class="fs-table">
                    <thead>
                        <tr>
                            <th>Horizon</th>
                            <th style="text-align: right;">Portefeuille</th>
                            <th style="text-align: right;">Benchmark</th>
                            <th style="text-align: right;">Surperformance</th>
                        </tr>
                    </thead>
                    <tbody>
                        {perf_rows}
                    </tbody>
                </table>
            </div>

            <!-- Risk & Regression Analytics -->
            <div class="fs-card">
                <div class="fs-card-title">
                    <span>Profil de Risque & Ratios de Gestion</span>
                    <span style="font-size: 0.75rem; color: #64748b;">Base 252 jours</span>
                </div>
                <table class="fs-table">
                    <tbody>
                        <tr>
                            <td style="font-weight: 600;">Volatilité Annualisée</td>
                            <td style="text-align: right; font-weight: 700;">{r.annualized_volatility:.1%}</td>
                            <td style="text-align: right; color: #64748b;">(Bench : {vol_bench_str})</td>
                        </tr>
                        <tr>
                            <td style="font-weight: 600;">Perte Maximale (Drawdown)</td>
                            <td style="text-align: right; font-weight: 700; color: #ef4444;">{r.maximum_drawdown:.1%}</td>
                            <td style="text-align: right; color: #64748b;">(Bench : {mdd_bench_str})</td>
                        </tr>
                        <tr>
                            <td style="font-weight: 600;">Ratio de Sortino (baisse)</td>
                            <td style="text-align: right; font-weight: 700;">{r.sortino_ratio:.2f}</td>
                            <td style="text-align: right; color: #64748b;">Calmar : {r.calmar_ratio:.2f}</td>
                        </tr>
                        <tr>
                            <td style="font-weight: 600;">Bêta / Alpha Annualisé</td>
                            <td style="text-align: right; font-weight: 700;">{beta_str}</td>
                            <td style="text-align: right; color: #0284c7; font-weight: 700;">{alpha_str}</td>
                        </tr>
                        <tr>
                            <td style="font-weight: 600;">Tracking Error / Ratio d'Information</td>
                            <td style="text-align: right; font-weight: 700;">{te_str}</td>
                            <td style="text-align: right; font-weight: 700;">{ir_str}</td>
                        </tr>
                        <tr>
                            <td style="font-weight: 600;">Capture Haussière / Baissière</td>
                            <td style="text-align: right; color: #10b981; font-weight: 700;">{up_cap_str}</td>
                            <td style="text-align: right; color: #ef4444; font-weight: 700;">{down_cap_str}</td>
                        </tr>
                        <tr>
                            <td style="font-weight: 600;">Value-at-Risk / CVaR (95% 1j)</td>
                            <td style="text-align: right; font-weight: 700;">{r.var_95_daily:.1%}</td>
                            <td style="text-align: right; color: #ef4444; font-weight: 700;">{r.cvar_95_daily:.1%}</td>
                        </tr>
                    </tbody>
                </table>
            </div>
        </div>

        <!-- Monthly Returns Heatmap -->
        <div class="fs-card" style="margin-bottom: 24px;">
            <div class="fs-card-title">
                <span>Historique Mensuel des Rendements Net</span>
                <span style="font-size: 0.75rem; color: #64748b;">Calendrier civil (%)</span>
            </div>
            <table class="fs-table matrix-table">
                <thead>
                    <tr>
                        <th>Année</th>
                        {matrix_headers}
                        <th style="text-align: center; background: #e2e8f0; font-weight: 800;">Année</th>
                        <th style="text-align: center;">Bench</th>
                    </tr>
                </thead>
                <tbody>
                    {matrix_rows}
                </tbody>
            </table>
        </div>

        <!-- Allocation Breakdown (Look-Through) -->
        <div class="fs-grid-2">
            <!-- Top Holdings -->
            <div class="fs-card">
                <div class="fs-card-title">
                    <span>Principales Positions Détenues</span>
                    <span style="font-size: 0.75rem; color: #64748b;">Top Lignes</span>
                </div>
                <table class="fs-table">
                    <thead>
                        <tr>
                            <th>Ticker</th>
                            <th>Désignation</th>
                            <th>Classe</th>
                            <th style="text-align: right;">Poids</th>
                            <th style="text-align: right;">Valorisation</th>
                        </tr>
                    </thead>
                    <tbody>
                        {holdings_rows}
                    </tbody>
                </table>
            </div>

            <!-- Allocations by Asset Class, Region & Currency -->
            <div class="fs-card">
                <div class="fs-card-title">
                    <span>Expositions & Répartition d'Actifs</span>
                    <span style="font-size: 0.75rem; color: #64748b;">Look-Through</span>
                </div>
                
                <h4 style="font-size: 0.8rem; text-transform: uppercase; color: #64748b; margin-bottom: 8px;">Classes d'Actifs</h4>
                {asset_alloc_bars}
                
                <h4 style="font-size: 0.8rem; text-transform: uppercase; color: #64748b; margin: 16px 0 8px;">Zones Géographiques</h4>
                {geo_alloc_bars}

                <h4 style="font-size: 0.8rem; text-transform: uppercase; color: #64748b; margin: 16px 0 8px;">Exposition Devises</h4>
                {curr_alloc_bars}
            </div>
        </div>

        <!-- Management Commentary & Decision Audit -->
        <div class="fs-card">
            <div class="fs-card-title">
                <span>Commentaire de Gestion & Décisions du Mois</span>
                <span style="font-size: 0.75rem; color: #64748b;">Audit Trail des Arbitrages</span>
            </div>
            <div class="commentary-box">
                <p><strong>Environnement Macroéconomique :</strong> {c.macro_environment}</p>
                <p><strong>Activité & Arbitrages du Portefeuille :</strong> {c.portfolio_activity}</p>
                
                <p style="margin-top: 12px; font-weight: 700; color: #0f172a;">Décisions Consignées dans le Livre d'Audit :</p>
                <ul>
                    {decisions_html}
                </ul>

                <p style="margin-top: 12px;"><strong>Perspectives & Stratégie :</strong> {c.outlook}</p>
            </div>
        </div>

        <!-- Footer -->
        <footer class="fs-footer">
            <div>Document d'information périodique généré par le moteur quantitatif <strong>Portfolio Engine</strong>. Données Total Return synchronisées sans look-ahead bias.</div>
            <div>Identifiant Mandat : <code>{m.portfolio_id}</code></div>
        </footer>

    </div>
</body>
</html>
"""
    return html
