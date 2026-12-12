"""Institutional PDF factsheet generator for live portfolios powered by Typst."""

from __future__ import annotations

from datetime import datetime, timezone

import typst

from portfolio_engine.live.analytics import build_portfolio_composition, build_portfolio_detail
from portfolio_engine.live.store import LiveStore
from portfolio_engine.live.valuation import PriceLoader, fde_price_loader


def _esc(value: object) -> str:
    text = str(value if value is not None else "—")
    for ch in ("\\", "#", "$", "*", "_", "`", "<", ">", "@", "[", "]"):
        text = text.replace(ch, f"\\{ch}")
    return text


def _fmt_pct(value: float | None, *, signed: bool = True, digits: int = 2) -> str:
    if value is None:
        return "—"
    pct = value * 100.0
    prefix = "+" if signed and pct > 0 else ""
    return f"{prefix}{pct:.{digits}f} %"


def _fmt_num(value: float | None, digits: int = 2) -> str:
    return "—" if value is None else f"{value:.{digits}f}"


def render_factsheet_pdf(
    store: LiveStore,
    portfolio_id: str,
    *,
    price_loader: PriceLoader = fde_price_loader,
) -> bytes:
    """Compile an institutional PDF factsheet for a live portfolio using Typst."""
    detail = build_portfolio_detail(store, portfolio_id, price_loader=price_loader)
    comp = build_portfolio_composition(store, portfolio_id)
    p = detail.portfolio
    m = detail.metrics
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    pos_rows = "\n".join(
        f"  [{_esc(pos.label)}], [{_esc('Poche' if pos.kind == 'sleeve' else 'Fonds')}], "
        f"[{_fmt_pct(pos.weight, signed=False)}], [{_fmt_pct(pos.target_weight, signed=False)}], "
        f"[{_fmt_pct(pos.drift, signed=True)}], [{_esc(pos.price_date)}],"
        for pos in detail.current_positions[:20]
    ) or "  [Aucune position valorisée], [—], [—], [—], [—], [—],"

    lt_rows = "\n".join(
        f"  [{_esc(h.label)}], [{_esc(h.asset_class or '—')}], [{_esc(h.region or '—')}], "
        f"[{_fmt_pct(h.weight, signed=False)}],"
        for h in comp.lookthrough_holdings[:15]
    ) or "  [—], [—], [—], [—],"

    cal_rows = "\n".join(
        f"  [{row.year}], [{_fmt_pct(row.net_return)}], [{_fmt_pct(row.gross_return)}], "
        f"[{_fmt_pct(row.benchmark_return)}],"
        for row in detail.calendar_returns
    ) or "  [—], [—], [—], [—],"

    reb_rows = "\n".join(
        f"  [{_esc(ev.trade_date)}], [{_esc(ev.source)}], [{_esc(ev.status)}], "
        f"[{_esc(ev.rationale or '—')}],"
        for ev in list(reversed(detail.rebalances))[:8]
    ) or "  [—], [—], [—], [—],"

    source = f"""
#set page(paper: "a4", margin: (x: 16mm, y: 16mm), footer: [
  #set text(size: 7.5pt, fill: rgb("#64748b"))
  Portfolio Engine V2 · Factsheet générée le {_esc(generated)}
  #h(1fr)
  Document interne à titre informatif — données Financial Data Engine
])
#set text(font: ("Helvetica", "Arial", "DejaVu Sans"), size: 9pt, fill: rgb("#0f172a"))

#box(fill: rgb("#0b1220"), inset: 12pt, radius: 4pt, width: 100%)[
  #set text(fill: white)
  #grid(
    columns: (1fr, auto),
    align: (left, right),
    [
      #text(size: 7.5pt, fill: rgb("#94a3b8"))[PORTFOLIO ENGINE · LIVE FACTSHEET] \\
      #text(size: 16pt, weight: "bold")[{_esc(p.name)}] \\
      #text(size: 8.5pt, fill: rgb("#cbd5e1"))[
        Type : {_esc(p.management_type)} · Devise : {_esc(p.currency)} · Lancement : {_esc(p.inception_date)}
        {" · Benchmark : " + _esc(p.benchmark_id) if p.benchmark_id else ""}
        {" · Source Lab : " + _esc(p.source_experiment_id) if p.source_experiment_id else ""}
      ]
    ],
    [
      #text(size: 7.5pt, fill: rgb("#94a3b8"))[VL NETTE ({_esc(p.last_val_date or "—")})] \\
      #text(size: 16pt, weight: "bold", fill: rgb("#38bdf8"))[{_fmt_num(p.nav_net, 2)}] \\
      #text(size: 8pt, fill: rgb("#cbd5e1"))[Frais : {_fmt_num(p.management_fee_bps, 0)} bps/an]
    ]
  )
]

#v(8pt)
#text(size: 10.5pt, weight: "bold")[1. Indicateurs clés de performance & risque]
#v(3pt)
#table(
  columns: (1fr, 1fr, 1fr, 1fr, 1fr, 1fr),
  stroke: 0.5pt + rgb("#cbd5e1"),
  inset: 5pt,
  fill: (_, y) => if y == 0 {{ rgb("#f1f5f9") }} else {{ white }},
  [*1J*], [*MTD*], [*YTD*], [*Inception*], [*Volatilité ann.*], [*Max DD*],
  [{_fmt_pct(m.returns.d1)}], [{_fmt_pct(m.returns.mtd)}], [{_fmt_pct(m.returns.ytd)}],
  [{_fmt_pct(m.returns.inception)}], [{_fmt_pct(m.volatility, signed=False)}], [{_fmt_pct(m.max_drawdown, signed=False)}],
  [*Sharpe*], [*Sortino*], [*Calmar*], [*Excès vs Bench*], [*Tracking Error*], [*Info Ratio*],
  [{_fmt_num(m.sharpe)}], [{_fmt_num(m.sortino)}], [{_fmt_num(m.calmar)}],
  [{_fmt_pct(m.excess_return)}], [{_fmt_pct(m.tracking_error, signed=False)}], [{_fmt_num(m.information_ratio)}],
)

#v(8pt)
#text(size: 10.5pt, weight: "bold")[2. Positions actuelles (Cash : {_fmt_pct(detail.cash_weight, signed=False)})]
#v(3pt)
#table(
  columns: (2.2fr, 0.8fr, 0.8fr, 0.8fr, 0.8fr, 1fr),
  stroke: 0.5pt + rgb("#cbd5e1"),
  inset: 4.5pt,
  fill: (_, y) => if y == 0 {{ rgb("#f1f5f9") }} else {{ white }},
  [*Ligne*], [*Type*], [*Réel*], [*Cible*], [*Drift*], [*Date cours*],
{pos_rows}
)

#v(8pt)
#grid(
  columns: (1.25fr, 1fr),
  gutter: 10pt,
  [
    #text(size: 10.5pt, weight: "bold")[3. Look-through consolidé]
    #v(3pt)
    #table(
      columns: (2fr, 1fr, 1fr, 0.9fr),
      stroke: 0.5pt + rgb("#cbd5e1"),
      inset: 4pt,
      fill: (_, y) => if y == 0 {{ rgb("#f1f5f9") }} else {{ white }},
      [*Sous-jacent*], [*Classe*], [*Zone*], [*Poids*],
{lt_rows}
    )
  ],
  [
    #text(size: 10.5pt, weight: "bold")[4. Performances calendaires]
    #v(3pt)
    #table(
      columns: (0.8fr, 1fr, 1fr, 1fr),
      stroke: 0.5pt + rgb("#cbd5e1"),
      inset: 4pt,
      fill: (_, y) => if y == 0 {{ rgb("#f1f5f9") }} else {{ white }},
      [*Année*], [*Net*], [*Brut*], [*Bench*],
{cal_rows}
    )
  ]
)

#v(8pt)
#text(size: 10.5pt, weight: "bold")[5. Journal des arbitrages récents]
#v(3pt)
#table(
  columns: (1fr, 1fr, 0.9fr, 3fr),
  stroke: 0.5pt + rgb("#cbd5e1"),
  inset: 4.5pt,
  fill: (_, y) => if y == 0 {{ rgb("#f1f5f9") }} else {{ white }},
  [*Date*], [*Source*], [*Statut*], [*Motif / Thèse*],
{reb_rows}
)
"""
    return typst.compile(source.encode("utf-8"))
