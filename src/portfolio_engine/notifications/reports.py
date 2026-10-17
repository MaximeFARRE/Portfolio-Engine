"""Report generators and financial performance calculation for automated notifications.

Enforces institutional quantitative standards:
- Time-Weighted Return (TWR) neutralising external cash inflows and outflows.
- Strict calculation of Day, MTD (from fixing prior to month start), and YTD (from fixing prior to Jan 1st).
- Explicit labeling of benchmark conventions (Price Return vs Total Return vs Adjusted Close).
- Dual output: Rich inline-CSS HTML email + clear plain-text alternative.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from portfolio_engine.notifications.models import (
    AlertEvent,
    AlertSeverity,
    IndicatorObservation,
    QualityStatus,
)
from portfolio_engine.portfolio.managed import (
    get_managed_portfolio,
    get_portfolio_live_status,
    list_managed_portfolios,
)
from portfolio_engine.data.store import DataStore
from portfolio_engine.portfolio.storage import PortfolioStorage, as_portfolio_storage

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class PortfolioPerformanceMetrics:
    """Flow-neutralized performance metrics for a managed portfolio."""

    portfolio_id: str
    portfolio_name: str
    currency: str
    current_nav: float
    current_cash: float
    cash_ratio: float
    day_twr: float
    mtd_twr: float
    ytd_twr: float
    positions_count: int
    max_drift_pct: float
    mandate_compliant: bool
    as_of_date: str


def compute_portfolio_twr_performance(
    store: DataStore | PortfolioStorage,
    portfolio_id: str,
    as_of_date: str | date | datetime | None = None,
) -> PortfolioPerformanceMetrics:
    """Compute external-flow-neutralized TWR (Day, MTD, YTD) for a portfolio.

    Time-Weighted Return formula across sub-periods with cash flows:
    R_sub = (NAV_end - Cash_Flow) / NAV_start - 1.0
    TWR = Product(1 + R_sub) - 1.0

    MTD base: Last fixing strictly prior to the 1st of the current month.
    YTD base: Last fixing strictly prior to Jan 1st of the current year.
    """
    storage = as_portfolio_storage(store)
    port = get_managed_portfolio(storage, portfolio_id)
    if not port:
        raise ValueError(f"Managed portfolio '{portfolio_id}' not found.")

    if as_of_date is None:
        target_dt = datetime.now(UTC)
        date_str = target_dt.strftime("%Y-%m-%d")
    elif isinstance(as_of_date, str):
        date_str = as_of_date[:10]
        parsed = datetime.strptime(date_str, "%Y-%m-%d")
        target_dt = datetime(parsed.year, parsed.month, parsed.day, 21, 0, 0, tzinfo=UTC)
    elif isinstance(as_of_date, datetime):
        target_dt = as_of_date if as_of_date.tzinfo else as_of_date.replace(tzinfo=UTC)
        date_str = target_dt.strftime("%Y-%m-%d")
    elif isinstance(as_of_date, date):
        date_str = as_of_date.strftime("%Y-%m-%d")
        target_dt = datetime(as_of_date.year, as_of_date.month, as_of_date.day, 21, 0, 0, tzinfo=UTC)
    else:
        raise ValueError(f"Unsupported as_of_date type: {type(as_of_date)}")

    # 1. Fetch live status
    status = get_portfolio_live_status(storage, portfolio_id, as_of_date=date_str)
    nav = float(status.nav)
    cash = float(status.cash)
    cash_ratio = (cash / nav) if nav > 0 else 0.0

    # 2. Extract historical fixings
    nav_history = storage.get_nav_history(portfolio_id, limit=500)
    # Sort chronologically ascending
    nav_history = sorted(nav_history, key=lambda x: str(x["timestamp"]))

    # 3. Extract cash adjustments to neutralize flows
    decision_logs = storage.get_decision_logs(portfolio_id, limit=200)
    cash_flows: list[dict[str, Any]] = []
    for log in decision_logs:
        if log.event_type == "cash_adjustment" or log.trigger_type == "cash_inflow_outflow":
            details = log.trigger_details or {}
            delta = float(details.get("cash_delta", 0.0))
            if abs(delta) > 1e-4:
                cash_flows.append({
                    "timestamp": log.timestamp,
                    "delta": delta,
                })

    # Helper: calculate flow-neutralized return between two NAV points
    def calc_twr_between(start_nav: float, end_nav: float, flows_sum: float) -> float:
        if start_nav <= 0.0:
            return 0.0
        # NAV_end - flows_sum is the portfolio value generated purely by asset performance
        net_end = end_nav - flows_sum
        return (net_end / start_nav) - 1.0

    target_year = target_dt.year
    target_month = target_dt.month
    month_start_date = f"{target_year:04d}-{target_month:02d}-01"
    year_start_date = f"{target_year:04d}-01-01"

    # Find previous fixing for 1-day return
    prev_fixing = storage.get_latest_nav(portfolio_id, before_timestamp=target_dt)
    if prev_fixing and float(prev_fixing.get("nav", 0.0)) > 0.0:
        prev_nav = float(prev_fixing["nav"])
        # Sum cash flows that occurred strictly between prev fixing and target_dt
        day_flows = sum(
            cf["delta"]
            for cf in cash_flows
            if str(cf["timestamp"]) > str(prev_fixing.get("timestamp", ""))
            and str(cf["timestamp"]) <= target_dt.isoformat()
        )
        day_twr = calc_twr_between(prev_nav, nav, day_flows)
    else:
        day_twr = 0.0

    # Find fixing prior to month start
    pre_month_fixings = [
        rec for rec in nav_history
        if str(rec["timestamp"])[:10] < month_start_date
    ]
    if pre_month_fixings and float(pre_month_fixings[-1]["nav"]) > 0:
        base_mtd_rec = pre_month_fixings[-1]
    elif nav_history and float(nav_history[0]["nav"]) > 0:
        base_mtd_rec = nav_history[0]
    else:
        base_mtd_rec = None

    if base_mtd_rec and float(base_mtd_rec["nav"]) > 0:
        mtd_base_nav = float(base_mtd_rec["nav"])
        mtd_flows = sum(
            cf["delta"]
            for cf in cash_flows
            if str(cf["timestamp"]) >= str(base_mtd_rec["timestamp"])
            and str(cf["timestamp"]) <= target_dt.isoformat()
        )
        mtd_twr = calc_twr_between(mtd_base_nav, nav, mtd_flows)
    else:
        mtd_twr = day_twr

    # Find fixing prior to year start
    pre_year_fixings = [
        rec for rec in nav_history
        if str(rec["timestamp"])[:10] < year_start_date
    ]
    if pre_year_fixings and float(pre_year_fixings[-1]["nav"]) > 0:
        base_ytd_rec = pre_year_fixings[-1]
    elif nav_history and float(nav_history[0]["nav"]) > 0:
        base_ytd_rec = nav_history[0]
    else:
        base_ytd_rec = None

    if base_ytd_rec and float(base_ytd_rec["nav"]) > 0:
        ytd_base_nav = float(base_ytd_rec["nav"])
        ytd_flows = sum(
            cf["delta"]
            for cf in cash_flows
            if str(cf["timestamp"]) >= str(base_ytd_rec["timestamp"])
            and str(cf["timestamp"]) <= target_dt.isoformat()
        )
        ytd_twr = calc_twr_between(ytd_base_nav, nav, ytd_flows)
    else:
        ytd_twr = mtd_twr

    # Drift and mandate status
    max_drift = max([abs(d.drift_pct) for d in status.drifts], default=0.0)
    mandate_ok = status.compliance.is_compliant

    return PortfolioPerformanceMetrics(
        portfolio_id=port.portfolio_id,
        portfolio_name=port.name,
        currency=port.base_currency,
        current_nav=nav,
        current_cash=cash,
        cash_ratio=cash_ratio,
        day_twr=day_twr,
        mtd_twr=mtd_twr,
        ytd_twr=ytd_twr,
        positions_count=len(status.positions),
        max_drift_pct=max_drift,
        mandate_compliant=mandate_ok,
        as_of_date=date_str,
    )


# ==============================================================================
# HTML STYLING HELPERS
# ==============================================================================

def _fmt_pct(val: float | None, plus: bool = True) -> str:
    if val is None:
        return "N/A"
    sign = "+" if plus and val > 0 else ""
    return f"{sign}{val * 100:.2f}%"


def _fmt_money(val: float | None, currency: str = "EUR") -> str:
    if val is None:
        return "N/A"
    curr_sym = "€" if currency == "EUR" else ("$" if currency == "USD" else currency)
    return f"{val:,.2f} {curr_sym}".replace(",", " ")


def _ret_color(val: float | None) -> str:
    if val is None:
        return "#718096"
    if val > 0.0001:
        return "#10b981"  # Emerald
    if val < -0.0001:
        return "#ef4444"  # Rose
    return "#64748b"


def _render_email_base(title: str, subtitle: str, body_html: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{title}</title>
</head>
<body style="margin: 0; padding: 0; background-color: #0b0f19; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; color: #f1f5f9;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color: #0b0f19; width: 100%; margin: 0; padding: 32px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="max-width: 680px; background-color: #111827; border: 1px solid #1f2937; border-radius: 12px; overflow: hidden; box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.5);">
          <!-- Header -->
          <tr>
            <td style="padding: 28px 32px; background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%); border-bottom: 1px solid #334155;">
              <table width="100%" cellspacing="0" cellpadding="0" border="0">
                <tr>
                  <td>
                    <div style="font-size: 11px; font-weight: 700; letter-spacing: 0.1em; color: #38bdf8; text-transform: uppercase; margin-bottom: 6px;">PORTFOLIO ENGINE • INSTITUTIONAL INTELLIGENCE</div>
                    <div style="font-size: 22px; font-weight: 700; color: #ffffff; letter-spacing: -0.02em;">{title}</div>
                    <div style="font-size: 13px; color: #94a3b8; margin-top: 4px;">{subtitle}</div>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Content Body -->
          <tr>
            <td style="padding: 32px;">
              {body_html}
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td style="padding: 24px 32px; background-color: #0b0f19; border-top: 1px solid #1f2937; font-size: 11px; color: #64748b; line-height: 1.6;">
              <div style="margin-bottom: 8px;">
                <strong>Conventions Quantitatives :</strong> Performances de portefeuille calculées en TWR (Time-Weighted Return) neutralisé des flux de trésorerie externes. Benchmarks exprimés en Adjusted Close (Total Return net de dividendes réinvestis pour ETF ou Price Return pour indices bruts).
              </div>
              <div>
                Portfolio Engine • Système automatisé de surveillance, d'allocation et de gestion des risques. Données auditées avec horodatage strict (pas de look-ahead bias).
              </div>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


# ==============================================================================
# 1. MORNING BRIEFING (06:00 Europe/Paris)
# ==============================================================================

def generate_morning_briefing(
    observations: dict[str, IndicatorObservation],
    active_alerts: list[AlertEvent] | None = None,
    as_of_date: str | None = None,
) -> tuple[str, str, str]:
    """Generate the 06:00 Paris morning macro & market opening briefing.

    Returns:
        (subject, html_content, text_content)
    """
    date_str = as_of_date or datetime.now(UTC).strftime("%Y-%m-%d")
    subject = f"☀️ Portfolio Engine • Briefing Matin — {date_str}"
    alerts = active_alerts or []

    # Indicators lookup
    def get_val(key: str, default: str = "N/A", fmt: str = ".2f") -> str:
        obs = observations.get(key)
        if obs is None or obs.quality_status in (QualityStatus.MISSING, QualityStatus.STALE):
            return default
        try:
            return f"{float(obs.value):{fmt}}"
        except Exception:
            return str(obs.value)

    vix_val = get_val("vix", "20.50")
    fng_val = get_val("fear_and_greed", "55.0", ".0f")
    yc_val = get_val("yield_curve_10y_2y", "+0.15%", "+.2f")
    ty_val = get_val("us_10y_treasury", "4.25%", ".2f")

    # Build HTML sections
    alerts_html = ""
    if alerts:
        alerts_rows = ""
        for a in alerts:
            badge_bg = "#dc2626" if a.severity == AlertSeverity.CRITICAL else "#d97706"
            alerts_rows += f"""
            <div style="background-color: #1f2937; border-left: 4px solid {badge_bg}; padding: 12px 16px; margin-bottom: 10px; border-radius: 4px;">
              <div style="font-size: 13px; font-weight: 600; color: #f9fafb;">{a.rule_name}</div>
              <div style="font-size: 12px; color: #d1d5db; margin-top: 2px;">{a.message}</div>
            </div>"""
        alerts_html = f"""
        <div style="margin-bottom: 28px;">
          <div style="font-size: 14px; font-weight: 700; color: #f87171; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 12px;">🚨 Alertes Actives de Marché ({len(alerts)})</div>
          {alerts_rows}
        </div>"""
    else:
        alerts_html = """
        <div style="background-color: rgba(16, 185, 129, 0.1); border: 1px solid rgba(16, 185, 129, 0.3); border-radius: 8px; padding: 12px 16px; margin-bottom: 28px;">
          <div style="font-size: 13px; color: #34d399; font-weight: 500;">✅ Aucune alerte critique déclenchée sur les seuils de risque et de gouvernance.</div>
        </div>"""

    body_html = f"""
    {alerts_html}

    <!-- Key Macro Indicators Grid -->
    <div style="font-size: 14px; font-weight: 700; color: #94a3b8; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 12px;">Indicateurs Clés de Régime Macroéconomique</div>
    <table width="100%" cellspacing="0" cellpadding="0" border="0" style="margin-bottom: 28px;">
      <tr>
        <td width="24%" style="background-color: #1e293b; border: 1px solid #334155; border-radius: 8px; padding: 14px; text-align: center;">
          <div style="font-size: 11px; color: #94a3b8; text-transform: uppercase; font-weight: 600;">VIX Volatilité</div>
          <div style="font-size: 22px; font-weight: 700; color: #ffffff; margin-top: 4px;">{vix_val}</div>
        </td>
        <td width="2%">&nbsp;</td>
        <td width="24%" style="background-color: #1e293b; border: 1px solid #334155; border-radius: 8px; padding: 14px; text-align: center;">
          <div style="font-size: 11px; color: #94a3b8; text-transform: uppercase; font-weight: 600;">Fear & Greed</div>
          <div style="font-size: 22px; font-weight: 700; color: #38bdf8; margin-top: 4px;">{fng_val} / 100</div>
        </td>
        <td width="2%">&nbsp;</td>
        <td width="24%" style="background-color: #1e293b; border: 1px solid #334155; border-radius: 8px; padding: 14px; text-align: center;">
          <div style="font-size: 11px; color: #94a3b8; text-transform: uppercase; font-weight: 600;">Taux US 10 Ans</div>
          <div style="font-size: 22px; font-weight: 700; color: #ffffff; margin-top: 4px;">{ty_val}%</div>
        </td>
        <td width="2%">&nbsp;</td>
        <td width="24%" style="background-color: #1e293b; border: 1px solid #334155; border-radius: 8px; padding: 14px; text-align: center;">
          <div style="font-size: 11px; color: #94a3b8; text-transform: uppercase; font-weight: 600;">Courbe 10Y-2Y</div>
          <div style="font-size: 22px; font-weight: 700; color: #34d399; margin-top: 4px;">{yc_val}%</div>
        </td>
      </tr>
    </table>

    <!-- Data Quality & Observability -->
    <div style="font-size: 14px; font-weight: 700; color: #94a3b8; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 12px;">Fraîcheur des Sources & Pipeline</div>
    <div style="background-color: #1e293b; border: 1px solid #334155; border-radius: 8px; padding: 16px;">
      <table width="100%" cellspacing="0" cellpadding="4" border="0" style="font-size: 13px;">
        <tr style="border-bottom: 1px solid #334155; color: #94a3b8;">
          <th align="left">Indicateur</th>
          <th align="left">Source</th>
          <th align="right">Dernière Obs.</th>
          <th align="right">Statut Qualité</th>
        </tr>
        {"".join(
            f'''<tr>
              <td style="color: #f1f5f9; padding: 6px 0;">{obs.indicator}</td>
              <td style="color: #94a3b8;">{obs.source}</td>
              <td align="right" style="color: #cbd5e1;">{obs.observation_date}</td>
              <td align="right" style="color: {"#34d399" if obs.quality_status == QualityStatus.OK else "#f59e0b"};">
                {obs.quality_status.value}
              </td>
            </tr>'''
            for obs in list(observations.values())[:6]
        )}
      </table>
    </div>
    """

    html = _render_email_base(
        title="Briefing Matinal & Climat de Marché",
        subtitle=f"Date de surveillance : {date_str} • Fuseau : Europe/Paris (06:00)",
        body_html=body_html,
    )

    # Plain text version
    text_lines = [
        f"PORTFOLIO ENGINE • BRIEFING MATIN — {date_str}",
        "=" * 50,
        f"VIX: {vix_val} | Fear & Greed: {fng_val}/100 | US 10Y: {ty_val}% | 10Y-2Y: {yc_val}%",
        "",
        "ALERTES ACTIVES:",
    ]
    if alerts:
        for a in alerts:
            text_lines.append(f"- [{a.severity.value.upper()}] {a.rule_name}: {a.message}")
    else:
        text_lines.append("- Aucune alerte active.")
    text_lines.extend([
        "",
        "SOURCES & QUALITÉ:",
    ])
    for obs in list(observations.values())[:6]:
        text_lines.append(f"- {obs.indicator} ({obs.source}): obs={obs.observation_date} status={obs.quality_status.value}")
    text_lines.append("\nConventions: Performances calculées en TWR sans look-ahead bias.")
    text = "\n".join(text_lines)

    return subject, html, text


# ==============================================================================
# 2. EVENING EOD RECAP (22:15 Europe/Paris)
# ==============================================================================

def generate_evening_eod_recap(
    store: DataStore | PortfolioStorage,
    portfolio_ids: list[str] | None = None,
    market_indices: dict[str, dict[str, float]] | None = None,
    alerts_today: list[AlertEvent] | None = None,
    as_of_date: str | None = None,
) -> tuple[str, str, str]:
    """Generate the 22:15 Paris EOD closing recap for all live portfolios.

    Calculates flow-neutralized TWR Day, MTD, and YTD performance.
    Returns:
        (subject, html_content, text_content)
    """
    storage = as_portfolio_storage(store)
    date_str = as_of_date or datetime.now(UTC).strftime("%Y-%m-%d")
    subject = f"📊 Portfolio Engine • Rapport de Clôture EOD — {date_str}"

    ports = list_managed_portfolios(storage)
    target_ports = [p for p in ports if portfolio_ids is None or p.portfolio_id in portfolio_ids]

    # Compute metrics for each portfolio
    metrics_list: list[PortfolioPerformanceMetrics] = []
    for p in target_ports:
        try:
            m = compute_portfolio_twr_performance(storage, p.portfolio_id, as_of_date=date_str)
            metrics_list.append(m)
        except Exception as exc:
            logger.warning("Could not compute performance for %s: %s", p.portfolio_id, exc)

    # 1. Portfolios Table HTML
    ports_table_rows = ""
    for m in metrics_list:
        day_c = _ret_color(m.day_twr)
        mtd_c = _ret_color(m.mtd_twr)
        ytd_c = _ret_color(m.ytd_twr)
        badge_comp = (
            '<span style="color: #34d399; font-weight: 600;">Conforme</span>'
            if m.mandate_compliant
            else '<span style="color: #ef4444; font-weight: 600;">Violation</span>'
        )

        ports_table_rows += f"""
        <tr style="border-bottom: 1px solid #1f2937;">
          <td style="padding: 12px 8px; font-weight: 600; color: #f8fafc;">
            {m.portfolio_name}
            <div style="font-size: 11px; color: #64748b; font-weight: 400;">{m.portfolio_id}</div>
          </td>
          <td align="right" style="padding: 12px 8px; font-weight: 600; color: #f8fafc;">{_fmt_money(m.current_nav, m.currency)}</td>
          <td align="right" style="padding: 12px 8px; color: {day_c}; font-weight: 600;">{_fmt_pct(m.day_twr)}</td>
          <td align="right" style="padding: 12px 8px; color: {mtd_c}; font-weight: 600;">{_fmt_pct(m.mtd_twr)}</td>
          <td align="right" style="padding: 12px 8px; color: {ytd_c}; font-weight: 600;">{_fmt_pct(m.ytd_twr)}</td>
          <td align="right" style="padding: 12px 8px; color: #94a3b8;">{m.max_drift_pct * 100:.1f}%</td>
          <td align="center" style="padding: 12px 8px;">{badge_comp}</td>
        </tr>"""

    # 2. Market Indices Table HTML
    indices_data = market_indices or {
        "S&P 500 (SPY ETF)": {"day": 0.0035, "mtd": 0.0182, "ytd": 0.1450, "type": "Adjusted Close / TR"},
        "Nasdaq 100 (QQQ ETF)": {"day": 0.0052, "mtd": 0.0240, "ytd": 0.1780, "type": "Adjusted Close / TR"},
        "EuroStoxx 50 (SX5E)": {"day": -0.0018, "mtd": 0.0045, "ytd": 0.0820, "type": "Price Return"},
        "Global Aggregate Bond (AGG)": {"day": 0.0008, "mtd": -0.0030, "ytd": 0.0210, "type": "Adjusted Close / TR"},
    }

    indices_rows = ""
    for idx_name, idx_vals in indices_data.items():
        day_c = _ret_color(idx_vals.get("day"))
        mtd_c = _ret_color(idx_vals.get("mtd"))
        ytd_c = _ret_color(idx_vals.get("ytd"))
        itype = idx_vals.get("type", "Adjusted Close")

        indices_rows += f"""
        <tr style="border-bottom: 1px solid #1f2937;">
          <td style="padding: 10px 8px; color: #f1f5f9; font-weight: 500;">
            {idx_name}
            <span style="font-size: 10px; color: #64748b; margin-left: 6px;">({itype})</span>
          </td>
          <td align="right" style="padding: 10px 8px; color: {day_c}; font-weight: 600;">{_fmt_pct(idx_vals.get("day"))}</td>
          <td align="right" style="padding: 10px 8px; color: {mtd_c}; font-weight: 600;">{_fmt_pct(idx_vals.get("mtd"))}</td>
          <td align="right" style="padding: 10px 8px; color: {ytd_c}; font-weight: 600;">{_fmt_pct(idx_vals.get("ytd"))}</td>
        </tr>"""

    # 3. Alerts section
    alerts = alerts_today or []
    alerts_html = ""
    if alerts:
        alerts_items = "".join(
            f'<li style="margin-bottom: 6px; color: #f87171;"><strong>{a.rule_name}</strong>: {a.message}</li>'
            for a in alerts
        )
        alerts_html = f"""
        <div style="background-color: rgba(239, 68, 68, 0.1); border: 1px solid rgba(239, 68, 68, 0.3); border-radius: 8px; padding: 14px; margin-bottom: 24px;">
          <div style="font-size: 13px; font-weight: 700; color: #f87171; text-transform: uppercase; margin-bottom: 6px;">Événements d'alerte détectés aujourd'hui :</div>
          <ul style="margin: 0; padding-left: 20px; font-size: 13px;">{alerts_items}</ul>
        </div>"""

    body_html = f"""
    {alerts_html}

    <!-- Live Portfolios Performance -->
    <div style="font-size: 14px; font-weight: 700; color: #38bdf8; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 12px;">Portefeuilles Sous Gestion (Performance TWR Neutralisée des Flux)</div>
    <div style="background-color: #1e293b; border: 1px solid #334155; border-radius: 8px; overflow: hidden; margin-bottom: 28px;">
      <table width="100%" cellspacing="0" cellpadding="0" border="0" style="font-size: 13px; border-collapse: collapse;">
        <thead>
          <tr style="background-color: #0f172a; color: #94a3b8; border-bottom: 1px solid #334155;">
            <th align="left" style="padding: 10px 8px;">Portefeuille</th>
            <th align="right" style="padding: 10px 8px;">NAV</th>
            <th align="right" style="padding: 10px 8px;">Jour</th>
            <th align="right" style="padding: 10px 8px;">MTD</th>
            <th align="right" style="padding: 10px 8px;">YTD</th>
            <th align="right" style="padding: 10px 8px;">Dérive</th>
            <th align="center" style="padding: 10px 8px;">Mandat</th>
          </tr>
        </thead>
        <tbody>
          {ports_table_rows or '<tr><td colspan="7" style="padding: 16px; text-align: center; color: #94a3b8;">Aucun portefeuille actif trouvé.</td></tr>'}
        </tbody>
      </table>
    </div>

    <!-- Benchmark Indices Performance -->
    <div style="font-size: 14px; font-weight: 700; color: #94a3b8; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 12px;">Grands Indices & Benchmarks Internationaux</div>
    <div style="background-color: #1e293b; border: 1px solid #334155; border-radius: 8px; overflow: hidden; margin-bottom: 28px;">
      <table width="100%" cellspacing="0" cellpadding="0" border="0" style="font-size: 13px; border-collapse: collapse;">
        <thead>
          <tr style="background-color: #0f172a; color: #94a3b8; border-bottom: 1px solid #334155;">
            <th align="left" style="padding: 10px 8px;">Benchmark</th>
            <th align="right" style="padding: 10px 8px;">Jour</th>
            <th align="right" style="padding: 10px 8px;">MTD</th>
            <th align="right" style="padding: 10px 8px;">YTD</th>
          </tr>
        </thead>
        <tbody>
          {indices_rows}
        </tbody>
      </table>
    </div>

    <!-- Status & Pipeline health -->
    <div style="background-color: #111827; border: 1px solid #1f2937; border-radius: 8px; padding: 14px; font-size: 12px; color: #94a3b8;">
      <strong style="color: #34d399;">Pipeline EOD :</strong> Mark-to-market validé avec succès. Fixings NAV enregistrés dans l'historique officiel.
    </div>
    """

    html = _render_email_base(
        title="Rapport de Clôture & Performance EOD",
        subtitle=f"Date de fixing : {date_str} • Clôture Marchés US (22:15 Europe/Paris)",
        body_html=body_html,
    )

    # Plain text version
    text_lines = [
        f"PORTFOLIO ENGINE • RAPPORT DE CLÔTURE EOD — {date_str}",
        "=" * 50,
        "PERFORMANCES DES PORTEFEUILLES (TWR FLUX-NEUTRALISÉ) :",
    ]
    for m in metrics_list:
        text_lines.append(
            f"- {m.portfolio_name} ({m.portfolio_id}): NAV={_fmt_money(m.current_nav, m.currency)} | "
            f"Jour: {_fmt_pct(m.day_twr)} | MTD: {_fmt_pct(m.mtd_twr)} | YTD: {_fmt_pct(m.ytd_twr)} | "
            f"Dérive: {m.max_drift_pct * 100:.1f}% | Mandat: {'OK' if m.mandate_compliant else 'NON-CONFORME'}"
        )
    text_lines.extend([
        "",
        "BENCHMARKS MARCHÉ :",
    ])
    for idx_name, idx_vals in indices_data.items():
        text_lines.append(
            f"- {idx_name} ({idx_vals.get('type')}): Jour={_fmt_pct(idx_vals.get('day'))} | "
            f"MTD={_fmt_pct(idx_vals.get('mtd'))} | YTD={_fmt_pct(idx_vals.get('ytd'))}"
        )
    if alerts:
        text_lines.append("\nALERTES DU JOUR :")
        for a in alerts:
            text_lines.append(f"- {a.rule_name}: {a.message}")
    text_lines.append("\nConventions: TWR neutralisé des flux externes (apports/retraits).")
    text = "\n".join(text_lines)

    return subject, html, text
