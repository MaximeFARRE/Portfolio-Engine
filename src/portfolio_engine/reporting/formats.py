"""Exporters for PortfolioTearsheet: Markdown, JSON, and HTML with SVG."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from portfolio_engine.reporting.tearsheet import PortfolioTearsheet


def tearsheet_to_json(tearsheet: PortfolioTearsheet, *, indent: int = 2) -> str:
    """Export tearsheet data as a formatted JSON string."""
    return json.dumps(tearsheet.to_dict(), indent=indent)


def tearsheet_to_markdown(tearsheet: PortfolioTearsheet) -> str:
    """Render tearsheet as a structured GitHub-flavored Markdown document."""
    p = tearsheet.performance
    t = tearsheet.tail_risk

    obs_str = f"({p.total_observations:,} observations, {p.calendar_years:.1f} years)"
    lines: list[str] = [
        f"# {tearsheet.title}",
        "",
        f"**Period:** `{p.start_date}` to `{p.end_date}` {obs_str}",
        "",
        "## 1. Executive Performance Overview",
        "",
        "| Metric | Portfolio |",
        "| :--- | :--- |",
        f"| **Cumulative Return** | `{p.cumulative_return:+.2%}` |",
        f"| **CAGR (Compound Annual Return)** | `{p.cagr:+.2%}` |",
        f"| **Annualized Volatility** | `{p.annualized_volatility:.2%}` |",
        f"| **Sharpe Ratio (rf=0)** | `{p.sharpe_ratio:.2f}` |",
        f"| **Sortino Ratio** | `{p.sortino_ratio:.2f}` |",
        f"| **Calmar Ratio** | `{p.calmar_ratio:.2f}` |",
        f"| **Maximum Drawdown** | `{p.maximum_drawdown:.2%}` |",
        f"| **Daily Win Rate** | `{p.win_rate_daily:.1%}` |",
        f"| **Best Day** | `{p.best_day:+.2%}` |",
        f"| **Worst Day** | `{p.worst_day:+.2%}` |",
        f"| **Initial NAV** | `${p.initial_nav:,.2f}` |",
        f"| **Final NAV** | `${p.final_nav:,.2f}` |",
        "",
        "## 2. Risk & Tail Distribution",
        "",
        "| Risk Metric | Value |",
        "| :--- | :--- |",
        f"| **Historical VaR (95%)** | `{t.var_95:.2%}` |",
        f"| **Historical CVaR (95%)** | `{t.cvar_95:.2%}` |",
        f"| **Historical VaR (99%)** | `{t.var_99:.2%}` |",
        f"| **Historical CVaR (99%)** | `{t.cvar_99:.2%}` |",
        f"| **Skewness** | `{t.skewness:+.2f}` |",
        f"| **Excess Kurtosis** | `{t.excess_kurtosis:+.2f}` |",
        "",
    ]

    if tearsheet.benchmark is not None:
        b = tearsheet.benchmark
        lines.extend(
            [
                "## 3. Benchmark Comparison",
                "",
                "| Metric | Portfolio | Benchmark | Relative / Regression |",
                "| :--- | :--- | :--- | :--- |",
                (
                    f"| **CAGR** | `{p.cagr:+.2%}` | `{b.benchmark_cagr:+.2%}` | "
                    f"`{p.cagr - b.benchmark_cagr:+.2%}` (Active) |"
                ),
                (
                    f"| **Volatility** | `{p.annualized_volatility:.2%}` | "
                    f"`{b.benchmark_volatility:.2%}` | `{b.tracking_error:.2%}` (TE) |"
                ),
                (
                    f"| **Sharpe Ratio** | `{p.sharpe_ratio:.2f}` | "
                    f"`{b.benchmark_sharpe:.2f}` | `{b.information_ratio:+.2f}` (IR) |"
                ),
                (
                    f"| **Max Drawdown** | `{p.maximum_drawdown:.2%}` | "
                    f"`{b.benchmark_max_drawdown:.2%}` | - |"
                ),
                f"| **Beta to Benchmark** | - | `1.00` | `{b.beta:.2f}` |",
                f"| **Jensen Alpha (Ann.)** | - | - | `{b.alpha_annualized:+.2%}` |",
                (
                    f"| **R2 / Corr** | - | - | `{b.r_squared:.2f}` / "
                    f"`{b.correlation:.2f}` |"
                ),
                "",
            ]
        )

    if not tearsheet.monthly_returns.empty:
        df_fmt = tearsheet.monthly_returns.map(
            lambda v: f"{v:+.1%}" if pd.notna(v) else "-"
        )
        lines.extend(
            [
                "## 4. Monthly & Annual Returns Matrix",
                "",
                _dataframe_to_markdown(df_fmt),
                "",
            ]
        )

    if not tearsheet.crisis_stress_tests.empty:
        df_crisis = tearsheet.crisis_stress_tests[
            [
                "scenario",
                "start",
                "end",
                "cumulative_return",
                "max_drawdown",
                "worst_day",
            ]
        ].copy()
        df_crisis["cumulative_return"] = df_crisis["cumulative_return"].map(
            lambda v: f"{v:+.2%}"
        )
        df_crisis["max_drawdown"] = df_crisis["max_drawdown"].map(lambda v: f"{v:.2%}")
        df_crisis["worst_day"] = df_crisis["worst_day"].map(lambda v: f"{v:+.2%}")
        lines.extend(
            [
                "## 5. Historical Crisis Stress Testing",
                "",
                _dataframe_to_markdown(df_crisis),
                "",
            ]
        )

    return "\n".join(lines)


def tearsheet_to_html(
    tearsheet: PortfolioTearsheet,
    nav_series: pd.Series[float] | None = None,
) -> str:
    """Generate a standalone premium dark-mode HTML report with native SVG."""
    p = tearsheet.performance
    t = tearsheet.tail_risk

    svg_nav_chart = (
        _generate_nav_svg(nav_series)
        if nav_series is not None and len(nav_series) > 1
        else ""
    )
    monthly_table_html = _build_monthly_html_table(tearsheet.monthly_returns)

    benchmark_html = ""
    if tearsheet.benchmark is not None:
        b = tearsheet.benchmark
        benchmark_html = f"""
        <div class="section-title">Benchmark Analysis</div>
        <div class="kpi-grid">
            <div class="kpi-card">
                <div class="kpi-label">Benchmark CAGR</div>
                <div class="kpi-value">{b.benchmark_cagr:+.2%}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Beta to Benchmark</div>
                <div class="kpi-value">{b.beta:.2f}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Jensen's Alpha</div>
                <div class="kpi-value">{b.alpha_annualized:+.2%}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Tracking Error</div>
                <div class="kpi-value">{b.tracking_error:.2%}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Information Ratio</div>
                <div class="kpi-value">{b.information_ratio:+.2f}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">R-Squared</div>
                <div class="kpi-value">{b.r_squared:.2f}</div>
            </div>
        </div>
        """

    crisis_html = ""
    if not tearsheet.crisis_stress_tests.empty:
        rows = []
        for _, row in tearsheet.crisis_stress_tests.iterrows():
            cum = float(row["cumulative_return"])
            mdd = float(row["max_drawdown"])
            wst = float(row["worst_day"])
            c_class = "negative" if cum < 0 else "positive"
            rows.append(
                f"""
            <tr>
                <td><strong>{row["scenario"]}</strong></td>
                <td>{row["start"]} &rarr; {row["end"]}</td>
                <td class="{c_class}">{cum:+.2%}</td>
                <td class="negative">{mdd:.2%}</td>
                <td class="negative">{wst:+.2%}</td>
            </tr>
            """
            )
        crisis_html = f"""
        <div class="section-title">Historical Crisis Stress Tests</div>
        <table class="data-table">
            <thead>
                <tr>
                    <th>Scenario</th>
                    <th>Date Window</th>
                    <th>Cumulative Return</th>
                    <th>Max Drawdown</th>
                    <th>Worst Single Day</th>
                </tr>
            </thead>
            <tbody>
                {"".join(rows)}
            </tbody>
        </table>
        """

    meta_str = (
        f"Window: {p.start_date} to {p.end_date} &bull; "
        f"{p.total_observations:,} obs &bull; {p.calendar_years:.1f} yrs"
    )
    cagr_cls = "positive" if p.cagr >= 0 else "negative"

    css_block = """
        :root {
            --bg: #0d1117;
            --surface: #161b22;
            --border: #30363d;
            --text-main: #f0f6fc;
            --text-muted: #8b949e;
            --accent: #58a6ff;
            --green: #3fb950;
            --red: #f85149;
        }
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
            background: var(--bg);
            color: var(--text-main);
            padding: 30px 20px;
            line-height: 1.5;
        }
        .container { max-width: 1100px; margin: 0 auto; }
        .header {
            margin-bottom: 30px;
            border-bottom: 1px solid var(--border);
            padding-bottom: 20px;
        }
        .header h1 {
            font-size: 28px;
            font-weight: 700;
            color: var(--text-main);
            margin-bottom: 6px;
        }
        .header .meta { color: var(--text-muted); font-size: 14px; }
        .section-title {
            font-size: 18px;
            font-weight: 600;
            margin: 30px 0 15px;
            color: var(--accent);
            border-left: 4px solid var(--accent);
            padding-left: 10px;
        }
        .kpi-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
            gap: 15px;
            margin-bottom: 25px;
        }
        .kpi-card {
            background: var(--surface);
            border: 1px solid var(--border);
            border-radius: 8px;
            padding: 16px;
            transition: transform 0.15s ease;
        }
        .kpi-card:hover { transform: translateY(-2px); border-color: var(--accent); }
        .kpi-label {
            font-size: 12px;
            text-transform: uppercase;
            color: var(--text-muted);
            margin-bottom: 6px;
        }
        .kpi-value { font-size: 22px; font-weight: 700; }
        .positive { color: var(--green); }
        .negative { color: var(--red); }
        .data-table {
            width: 100%;
            border-collapse: collapse;
            background: var(--surface);
            border: 1px solid var(--border);
            border-radius: 8px;
            overflow: hidden;
            margin-bottom: 25px;
        }
        .data-table th, .data-table td {
            padding: 10px 14px;
            text-align: left;
            font-size: 13px;
            border-bottom: 1px solid var(--border);
        }
        .data-table th {
            background: rgba(255,255,255,0.03);
            color: var(--text-muted);
            font-weight: 600;
        }
        .chart-container {
            background: var(--surface);
            border: 1px solid var(--border);
            border-radius: 8px;
            padding: 20px;
            margin-bottom: 25px;
        }
        .heat-cell {
            text-align: center !important;
            font-family: monospace;
            font-size: 12px !important;
        }
    """

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{tearsheet.title}</title>
    <style>{css_block}</style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>{tearsheet.title}</h1>
            <div class="meta">{meta_str}</div>
        </div>

        <div class="section-title">Key Performance Indicators</div>
        <div class="kpi-grid">
            <div class="kpi-card">
                <div class="kpi-label">CAGR</div>
                <div class="kpi-value {cagr_cls}">{p.cagr:+.2%}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Sharpe Ratio</div>
                <div class="kpi-value">{p.sharpe_ratio:.2f}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Annualized Volatility</div>
                <div class="kpi-value">{p.annualized_volatility:.2%}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Max Drawdown</div>
                <div class="kpi-value negative">{p.maximum_drawdown:.2%}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Sortino Ratio</div>
                <div class="kpi-value">{p.sortino_ratio:.2f}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Calmar Ratio</div>
                <div class="kpi-value">{p.calmar_ratio:.2f}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Daily Win Rate</div>
                <div class="kpi-value">{p.win_rate_daily:.1%}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">VaR (95% Daily)</div>
                <div class="kpi-value negative">{t.var_95:.2%}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">CVaR (95% Daily)</div>
                <div class="kpi-value negative">{t.cvar_95:.2%}</div>
            </div>
        </div>

        {svg_nav_chart}

        {benchmark_html}

        <div class="section-title">Monthly & Annual Performance Matrix</div>
        {monthly_table_html}

        {crisis_html}
    </div>
</body>
</html>
    """
    return html


def _build_monthly_html_table(df_monthly: pd.DataFrame) -> str:
    if df_monthly.empty:
        return "<p>No monthly data</p>"

    headers = ["Year"] + list(df_monthly.columns)
    th_html = "".join(f"<th>{h}</th>" for h in headers)

    rows: list[str] = []
    for yr, row in df_monthly.iterrows():
        tds = [f"<td><strong>{yr}</strong></td>"]
        for col in df_monthly.columns:
            val = row[col]
            if pd.isna(val) or val is None:
                tds.append("<td class='heat-cell' style='color:#555;'>-</td>")
            else:
                f_val = float(val)
                if f_val > 0:
                    alpha = min(0.8, max(0.15, f_val * 4))
                    bg = f"rgba(63, 185, 80, {alpha:.2f})"
                    color = "#ffffff" if alpha > 0.4 else "#3fb950"
                elif f_val < 0:
                    alpha = min(0.8, max(0.15, abs(f_val) * 4))
                    bg = f"rgba(248, 81, 73, {alpha:.2f})"
                    color = "#ffffff" if alpha > 0.4 else "#f85149"
                else:
                    bg = "transparent"
                    color = "var(--text-muted)"
                is_bold = "font-weight:700;" if col == "Year" else ""
                style = f"background:{bg};color:{color};{is_bold}"
                tds.append(f"<td class='heat-cell' style='{style}'>{f_val:+.1%}</td>")
        rows.append(f"<tr>{''.join(tds)}</tr>")

    return f"""
    <table class="data-table">
        <thead><tr>{th_html}</tr></thead>
        <tbody>{"".join(rows)}</tbody>
    </table>
    """


def _generate_nav_svg(nav: pd.Series[float]) -> str:
    if nav is None or len(nav) < 2:
        return ""

    width = 1000
    height = 240
    pad_left = 60
    pad_right = 20
    pad_top = 20
    pad_bottom = 30

    w_plot = width - pad_left - pad_right
    h_plot = height - pad_top - pad_bottom

    vals = nav.to_numpy(dtype=float)
    min_v, max_v = float(np.min(vals)), float(np.max(vals))
    span_v = max_v - min_v if max_v > min_v else 1.0

    n_pts = len(vals)
    pts: list[str] = []
    for i, v in enumerate(vals):
        x = pad_left + (i / (n_pts - 1)) * w_plot
        y = pad_top + (1.0 - (v - min_v) / span_v) * h_plot
        pts.append(f"{x:.1f},{y:.1f}")

    polyline = " ".join(pts)
    first_pt = pts[0].split(",")
    last_pt = pts[-1].split(",")
    bottom_y = pad_top + h_plot
    area_pts = f"{first_pt[0]},{bottom_y} {polyline} {last_pt[0]},{bottom_y}"

    x2_axis = pad_left + w_plot
    l1 = (
        f'<line x1="{pad_left}" y1="{pad_top}" '
        f'x2="{pad_left}" y2="{bottom_y}" stroke="#30363d"/>'
    )
    l2 = (
        f'<line x1="{pad_left}" y1="{bottom_y}" '
        f'x2="{x2_axis}" y2="{bottom_y}" stroke="#30363d"/>'
    )
    t1 = (
        f'<text x="{pad_left - 10}" y="{pad_top + 10}" fill="#8b949e" '
        f'font-size="11" text-anchor="end">${max_v:,.0f}</text>'
    )
    t2 = (
        f'<text x="{pad_left - 10}" y="{bottom_y}" fill="#8b949e" '
        f'font-size="11" text-anchor="end">${min_v:,.0f}</text>'
    )

    return f"""
    <div class="chart-container">
        <div class="kpi-label" style="margin-bottom:10px;">NAV Trajectory</div>
        <svg viewBox="0 0 {width} {height}" style="width:100%;height:auto;">
            <defs>
                <linearGradient id="navGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stop-color="#58a6ff" stop-opacity="0.3"/>
                    <stop offset="100%" stop-color="#58a6ff" stop-opacity="0.0"/>
                </linearGradient>
            </defs>
            {l1}
            {l2}
            {t1}
            {t2}
            <polygon points="{area_pts}" fill="url(#navGrad)"/>
            <polyline
                points="{polyline}"
                fill="none"
                stroke="#58a6ff"
                stroke-width="2"
            />
        </svg>
    </div>
    """


def _dataframe_to_markdown(df: pd.DataFrame) -> str:
    headers: list[str] = [str(col) for col in df.columns]
    has_index = df.index.name is not None or not isinstance(df.index, pd.RangeIndex)
    if has_index:
        idx_name = str(df.index.name or "")
        headers = [idx_name] + headers

    header_line = "| " + " | ".join(headers) + " |"
    sep_line = "| " + " | ".join([":---"] * len(headers)) + " |"

    row_lines: list[str] = []
    for idx_val, row in df.iterrows():
        vals = [str(v) if v is not None else "-" for v in row.values]
        if has_index:
            vals = [str(idx_val)] + vals
        row_lines.append("| " + " | ".join(vals) + " |")

    return "\n".join([header_line, sep_line] + row_lines)
