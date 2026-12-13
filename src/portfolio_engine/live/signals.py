"""Extensible signal rule registry and Terminal indicator bridge for live portfolios."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any

from portfolio_engine.live.contracts import (
    HoldingTarget,
    PortfolioSignalsResponse,
    RebalanceEventResponse,
    SignalEvaluationResponse,
    SignalRuleInfo,
)
from portfolio_engine.live.store import LiveStore
from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import (
    Period,
    SeriesLine,
    TableColumn,
    TableRow,
    TerminalPanel,
)
from portfolio_engine.terminal.indicators import resolve_indicator


@dataclass(frozen=True)
class SignalContext:
    """Read-only context supplied to a live portfolio signal rule."""

    portfolio: dict[str, Any]
    last_valuation: dict[str, Any] | None
    latest_rebalance: dict[str, Any] | None
    store: LiveStore


@dataclass(frozen=True)
class SignalRuleOutput:
    """Structured recommendation and explanatory Terminal panels returned by a signal rule."""

    status_badge: str
    summary: str
    needs_rebalance: bool = False
    proposed_holdings: list[HoldingTarget] = field(default_factory=list)
    panels: list[TerminalPanel] = field(default_factory=list)


@dataclass(frozen=True)
class _RegisteredRule:
    id: str
    name: str
    description: str
    fn: Callable[[SignalContext], SignalRuleOutput]


_SIGNAL_RULES: dict[str, _RegisteredRule] = {}


def register_signal_rule(rule_id: str, *, name: str, description: str):
    """Decorator to register a reusable Python signal rule for live portfolios."""

    def _decorator(fn: Callable[[SignalContext], SignalRuleOutput]):
        _SIGNAL_RULES[rule_id] = _RegisteredRule(
            id=rule_id, name=name, description=description, fn=fn
        )
        return fn

    return _decorator


def list_signal_rules() -> list[SignalRuleInfo]:
    """Return metadata for all registered signal rules."""
    return [
        SignalRuleInfo(id=r.id, name=r.name, description=r.description)
        for r in _SIGNAL_RULES.values()
    ]


@register_signal_rule(
    "drift_rebalance",
    name="Rééquilibrage sur dérive (Drift)",
    description="Surveille l'écart entre poids réels et cibles ; propose un retour aux cibles si la dérive dépasse le seuil configuré (défaut 200 bps).",
)
def _drift_rebalance_rule(ctx: SignalContext) -> SignalRuleOutput:
    if ctx.last_valuation is None or ctx.latest_rebalance is None:
        return SignalRuleOutput(
            status_badge="En attente",
            summary="Aucune valorisation disponible pour mesurer la dérive.",
            needs_rebalance=False,
        )

    threshold_bps = float(ctx.portfolio.get("drift_threshold_bps") or 200.0)
    targets = {
        (h["kind"], h["id"]): float(h["weight"]) for h in ctx.latest_rebalance["holdings"]
    }
    actuals = {
        (p["kind"], p["id"]): float(p["weight"]) for p in ctx.last_valuation["positions"]
    }
    labels = {
        (p["kind"], p["id"]): p.get("label") or p["id"] for p in ctx.last_valuation["positions"]
    }

    rows: list[TableRow] = []
    max_drift = 0.0
    for key, target_w in sorted(targets.items(), key=lambda kv: kv[1], reverse=True):
        actual_w = actuals.get(key, 0.0)
        drift = actual_w - target_w
        max_drift = max(max_drift, abs(drift))
        rows.append(
            TableRow(
                id=f"{key[0]}:{key[1]}",
                cells={
                    "holding": labels.get(key, key[1]),
                    "actual": round(actual_w * 100.0, 2),
                    "target": round(target_w * 100.0, 2),
                    "drift_bps": round(drift * 10_000.0, 1),
                },
            )
        )

    max_drift_bps = max_drift * 10_000.0
    needs_reb = max_drift_bps >= threshold_bps
    panel = TerminalPanel(
        id="signal_drift_table",
        title="Contrôle de dérive (Poids réels vs Cibles)",
        subtitle=f"Seuil d'alerte : {threshold_bps:.0f} bps · Dérive max : {max_drift_bps:.0f} bps",
        kind="table",
        span=12,
        custom=True,
        columns=[
            TableColumn(key="holding", label="Ligne", align="left", kind="text"),
            TableColumn(key="actual", label="Réel (%)", align="right", kind="percent"),
            TableColumn(key="target", label="Cible (%)", align="right", kind="percent"),
            TableColumn(key="drift_bps", label="Écart (bps)", align="right", kind="delta_bps"),
        ],
        rows=rows,
    )

    if needs_reb:
        proposed = [
            HoldingTarget(id=h["id"], kind=h["kind"], weight=float(h["weight"]))
            for h in ctx.latest_rebalance["holdings"]
        ]
        return SignalRuleOutput(
            status_badge="Rebalancement conseillé",
            summary=f"Dérive maximale de {max_drift_bps:.0f} bps (seuil {threshold_bps:.0f} bps). Retour aux poids cibles proposé.",
            needs_rebalance=True,
            proposed_holdings=proposed,
            panels=[panel],
        )

    return SignalRuleOutput(
        status_badge="Aligné",
        summary=f"Portefeuille dans les bornes (dérive max {max_drift_bps:.0f} bps < seuil {threshold_bps:.0f} bps).",
        needs_rebalance=False,
        panels=[panel],
    )


@register_signal_rule(
    "equal_weight_rebalance",
    name="Équipondération (1/N)",
    description="Propose de ramener l'ensemble des lignes actives du portefeuille à une pondération égale 1/N dès que la dérive dépasse le seuil.",
)
def _equal_weight_rule(ctx: SignalContext) -> SignalRuleOutput:
    if ctx.latest_rebalance is None or not ctx.latest_rebalance["holdings"]:
        return SignalRuleOutput(
            status_badge="En attente",
            summary="Aucune ligne active.",
            needs_rebalance=False,
        )
    holdings = ctx.latest_rebalance["holdings"]
    n = len(holdings)
    eq_w = round(1.0 / n, 6)
    threshold_bps = float(ctx.portfolio.get("drift_threshold_bps") or 200.0)
    actuals = (
        {(p["kind"], p["id"]): float(p["weight"]) for p in ctx.last_valuation["positions"]}
        if ctx.last_valuation
        else {(h["kind"], h["id"]): float(h["weight"]) for h in holdings}
    )
    max_drift_bps = max(
        abs(actuals.get((h["kind"], h["id"]), 0.0) - eq_w) * 10_000.0 for h in holdings
    )
    needs_reb = max_drift_bps >= threshold_bps
    proposed = (
        [HoldingTarget(id=h["id"], kind=h["kind"], weight=eq_w) for h in holdings]
        if needs_reb
        else []
    )
    return SignalRuleOutput(
        status_badge="Équipondération conseillée" if needs_reb else "Équilibré",
        summary=(
            f"Écart max vs 1/{n} ({eq_w * 100:.1f}%) : {max_drift_bps:.0f} bps."
        ),
        needs_rebalance=needs_reb,
        proposed_holdings=proposed,
    )


@register_signal_rule(
    "terminal_risk_regime",
    name="Régime de risque Terminal (VIX / Indicateur lié)",
    description="Surveille le z-score 1 an du premier indicateur Terminal lié (ou VIX par défaut) ; propose un allègement défensif à 70 % investi en cas de stress (z-score >= 1.5).",
)
def _terminal_risk_regime_rule(ctx: SignalContext) -> SignalRuleOutput:
    if ctx.latest_rebalance is None or not ctx.latest_rebalance["holdings"]:
        return SignalRuleOutput(
            status_badge="En attente",
            summary="Aucune ligne active pour appliquer le filtre de régime.",
            needs_rebalance=False,
        )

    linked = ctx.portfolio.get("indicator_ids") or []
    ind_id = linked[0] if linked else "risk_vix"
    resolved = resolve_indicator(ind_id)
    if resolved is None or len(resolved.values) < 20:
        return SignalRuleOutput(
            status_badge="Donnée indisponible",
            summary=f"Indicateur Terminal {ind_id!r} indisponible ou historique insuffisant (< 20 obs).",
            needs_rebalance=False,
        )

    window = resolved.values.tail(252)
    latest = float(window.iloc[-1])
    mean = float(window.mean())
    std = float(window.std())
    z_score = (latest - mean) / std if std > 1e-12 else 0.0
    stress = z_score >= 1.5

    panel = TerminalPanel(
        id="signal_risk_regime",
        title=f"Régime de risque — {resolved.name}",
        subtitle=f"Dernier : {latest:.2f} · Moyenne 1A : {mean:.2f} · Z-score : {z_score:+.2f}",
        kind="table",
        span=12,
        custom=True,
        columns=[
            TableColumn(key="indicator", label="Indicateur", align="left", kind="text"),
            TableColumn(key="latest", label="Dernier", align="right", kind="number"),
            TableColumn(key="z_score", label="Z-score 1A", align="right", kind="number"),
            TableColumn(key="regime", label="Régime", align="left", kind="text"),
        ],
        rows=[
            TableRow(
                id=resolved.id,
                cells={
                    "indicator": resolved.name,
                    "latest": round(latest, 2),
                    "z_score": round(z_score, 2),
                    "regime": "Stress (>= 1.5σ)" if stress else "Normal",
                },
            )
        ],
    )

    if stress:
        holdings = ctx.latest_rebalance["holdings"]
        total_w = sum(float(h["weight"]) for h in holdings)
        scale = 0.70 / total_w if total_w > 0.70 else 1.0
        proposed = [
            HoldingTarget(id=h["id"], kind=h["kind"], weight=round(float(h["weight"]) * scale, 6))
            for h in holdings
            if float(h["weight"]) * scale > 1e-6
        ]
        return SignalRuleOutput(
            status_badge="Stress — Défensif",
            summary=(
                f"{resolved.name} en stress (z-score {z_score:+.2f} >= 1.50). "
                "Allègement défensif à 70 % investi / 30 % cash proposé."
            ),
            needs_rebalance=scale < 0.999,
            proposed_holdings=proposed if scale < 0.999 else [],
            panels=[panel],
        )

    return SignalRuleOutput(
        status_badge="Régime normal",
        summary=f"{resolved.name} dans sa zone normale (z-score {z_score:+.2f} < 1.50).",
        needs_rebalance=False,
        panels=[panel],
    )


@register_signal_rule(
    "momentum_tilt",
    name="Tilt Momentum relatif",
    description="Classe les lignes actives selon leur momentum glissant sur l'historique valorisé et propose une surpondération des leaders positifs.",
)
def _momentum_tilt_rule(ctx: SignalContext) -> SignalRuleOutput:
    vals = ctx.store.get_valuations(ctx.portfolio["id"])
    if len(vals) < 20 or ctx.latest_rebalance is None or not ctx.latest_rebalance["holdings"]:
        return SignalRuleOutput(
            status_badge="Historique insuffisant",
            summary="Au moins 20 séances valorisées sont nécessaires pour calculer le momentum.",
            needs_rebalance=False,
        )

    lookback = vals[-min(len(vals), 126)]
    latest = vals[-1]
    start_px = {(p["kind"], p["id"]): float(p["price"]) for p in lookback["positions"]}
    end_px = {(p["kind"], p["id"]): float(p["price"]) for p in latest["positions"]}
    labels = {(p["kind"], p["id"]): p.get("label") or p["id"] for p in latest["positions"]}

    holdings = ctx.latest_rebalance["holdings"]
    total_target = sum(float(h["weight"]) for h in holdings)
    scores: list[tuple[dict[str, Any], float]] = []
    for h in holdings:
        key = (h["kind"], h["id"])
        p0, p1 = start_px.get(key), end_px.get(key)
        mom = (p1 / p0 - 1.0) if (p0 and p1 and p0 > 0) else 0.0
        scores.append((h, mom))

    raw_weights = [max(0.05, 1.0 + mom) for _, mom in scores]
    raw_sum = sum(raw_weights)
    proposed_pairs = [
        (h, mom, round(total_target * (rw / raw_sum), 6))
        for (h, mom), rw in zip(scores, raw_weights)
    ]

    rows = [
        TableRow(
            id=f"{h['kind']}:{h['id']}",
            cells={
                "holding": labels.get((h["kind"], h["id"]), h["id"]),
                "momentum": round(mom * 100.0, 2),
                "target": round(float(h["weight"]) * 100.0, 2),
                "proposed": round(pw * 100.0, 2),
            },
        )
        for h, mom, pw in sorted(proposed_pairs, key=lambda x: x[1], reverse=True)
    ]
    max_shift_bps = max(abs(pw - float(h["weight"])) * 10_000.0 for h, _, pw in proposed_pairs)
    threshold_bps = float(ctx.portfolio.get("drift_threshold_bps") or 200.0)
    needs_reb = max_shift_bps >= threshold_bps

    panel = TerminalPanel(
        id="signal_momentum_table",
        title="Classement Momentum relatif",
        subtitle=f"Fenêtre : {lookback['val_date']} → {latest['val_date']} · Écart max : {max_shift_bps:.0f} bps",
        kind="table",
        span=12,
        custom=True,
        columns=[
            TableColumn(key="holding", label="Ligne", align="left", kind="text"),
            TableColumn(key="momentum", label="Momentum (%)", align="right", kind="percent"),
            TableColumn(key="target", label="Cible actuelle (%)", align="right", kind="percent"),
            TableColumn(key="proposed", label="Cible tilt (%)", align="right", kind="percent"),
        ],
        rows=rows,
    )

    return SignalRuleOutput(
        status_badge="Tilt conseillé" if needs_reb else "Aligné",
        summary=(
            f"Écart maximal momentum vs cible : {max_shift_bps:.0f} bps (seuil {threshold_bps:.0f} bps)."
        ),
        needs_rebalance=needs_reb,
        proposed_holdings=(
            [HoldingTarget(id=h["id"], kind=h["kind"], weight=pw) for h, _, pw in proposed_pairs]
            if needs_reb
            else []
        ),
        panels=[panel],
    )


def build_linked_indicator_panels(
    indicator_ids: list[str], *, period: Period = "1Y"
) -> list[TerminalPanel]:
    """Resolve Terminal indicators linked to a portfolio into standard TerminalPanel widgets."""
    panels: list[TerminalPanel] = []
    for ind_id in indicator_ids:
        resolved = resolve_indicator(ind_id)
        if resolved is None or resolved.values.empty:
            continue
        sliced = calc.slice_period(resolved.values, period)
        if sliced.empty:
            sliced = resolved.values
        points = [(ts.strftime("%Y-%m-%d"), float(val)) for ts, val in sliced.items()]
        panels.append(
            TerminalPanel(
                id=f"live_ind_{resolved.id}",
                title=resolved.name,
                subtitle=resolved.category,
                kind="timeseries",
                span=6,
                custom=resolved.custom,
                currency=resolved.currency,
                indicator_id=resolved.id,
                y_suffix=resolved.y_suffix,
                effective_period=period,
                series=[
                    SeriesLine(
                        name=resolved.name,
                        points=points,
                        currency=resolved.currency,
                        unit=resolved.unit,
                        indicator_id=resolved.id,
                    )
                ],
            )
        )
    return panels


def get_portfolio_signals(
    store: LiveStore,
    portfolio_id: str,
    *,
    period: Period = "1Y",
) -> PortfolioSignalsResponse:
    """Evaluate a portfolio's attached signal rule, resolve linked indicators and list pending proposals."""
    portfolio = store.get_portfolio(portfolio_id)
    vals = store.get_valuations(portfolio_id)
    rebalances = store.list_rebalances(portfolio_id)
    executed = [r for r in rebalances if r["status"] == "executed"]
    pending = [RebalanceEventResponse(**r) for r in rebalances if r["status"] == "proposed"]

    panels: list[TerminalPanel] = []
    evaluation: SignalEvaluationResponse | None = None
    rule_id = portfolio.get("signal_rule_id")

    if rule_id and rule_id in _SIGNAL_RULES:
        rule = _SIGNAL_RULES[rule_id]
        ctx = SignalContext(
            portfolio=portfolio,
            last_valuation=vals[-1] if vals else None,
            latest_rebalance=executed[-1] if executed else None,
            store=store,
        )
        out = rule.fn(ctx)
        panels.extend(out.panels)
        evaluation = SignalEvaluationResponse(
            rule_id=rule.id,
            status_badge=out.status_badge,
            summary=out.summary,
            needs_rebalance=out.needs_rebalance,
            proposed_holdings=out.proposed_holdings,
            evaluated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )

    panels.extend(build_linked_indicator_panels(portfolio.get("indicator_ids") or [], period=period))

    return PortfolioSignalsResponse(
        portfolio_id=portfolio_id,
        signal_rule_id=rule_id,
        indicator_ids=portfolio.get("indicator_ids") or [],
        available_rules=list_signal_rules(),
        evaluation=evaluation,
        panels=panels,
        pending_proposals=pending,
    )


def evaluate_and_propose(
    store: LiveStore,
    portfolio_id: str,
    *,
    create_proposal: bool = True,
    trade_date: str | None = None,
    period: Period = "1Y",
    today: date | None = None,
) -> PortfolioSignalsResponse:
    """Evaluate the portfolio's signal rule and optionally persist a pending proposal if triggered."""
    result = get_portfolio_signals(store, portfolio_id, period=period)
    if (
        create_proposal
        and result.evaluation is not None
        and result.evaluation.needs_rebalance
        and result.evaluation.proposed_holdings
    ):
        target_date = trade_date or (today or date.today()).isoformat()
        store.create_proposal(
            portfolio_id,
            trade_date=target_date,
            holdings=result.evaluation.proposed_holdings,
            rationale=f"[{result.evaluation.rule_id}] {result.evaluation.summary}",
            source="rule_proposal",
        )
        result = get_portfolio_signals(store, portfolio_id, period=period)
    return result


# Register built-in UCITS aggressive multi-asset and GICS sector rotation signal rules on module import.
import portfolio_engine.live.sector_rotation_rules as _sector_rotation_rules  # noqa: E402, F401
import portfolio_engine.live.ucits_rules as _ucits_rules  # noqa: E402, F401
