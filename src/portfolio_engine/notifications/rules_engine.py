"""Alert rules surveillance, hysteresis re-arming, cooldown tracking, and catalogue manager.

Ensures strict quantitative surveillance without false alarms and without look-ahead bias:
- Enforces hysteresis re-arming (e.g. VIX crosses 25, re-arms only below 22).
- Enforces minimal cooldown intervals between alerts.
- Data staleness or absence never generates a false financial signal; instead, produces a DATA_QUALITY alert.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from portfolio_engine.notifications.models import (
    AlertChannel,
    AlertEvent,
    AlertOperator,
    AlertRule,
    AlertSeverity,
    IndicatorObservation,
    QualityStatus,
)
from portfolio_engine.notifications.storage import NotificationStore

logger = logging.getLogger(__name__)


DEFAULT_ALERT_RULES: list[dict[str, Any]] = [
    {
        "rule_id": "rule_vix_elevated_20",
        "name": "VIX Supérieur à 20 (Régime Volatilité Modérée)",
        "indicator": "vix",
        "operator": "cross_above",
        "threshold": 20.0,
        "rearm_threshold": 18.0,
        "severity": "info",
        "cooldown_minutes": 1440,
        "max_staleness_hours": 36.0,
        "channel": "both",
        "parameters": {"description": "Le VIX a franchi 20 points, signalant une montée de l'incertitude sur les marchés actions."},
    },
    {
        "rule_id": "rule_vix_high_25",
        "name": "VIX Supérieur à 25 (Alerte Tension Marché)",
        "indicator": "vix",
        "operator": "cross_above",
        "threshold": 25.0,
        "rearm_threshold": 22.0,
        "severity": "warning",
        "cooldown_minutes": 1440,
        "max_staleness_hours": 36.0,
        "channel": "both",
        "parameters": {"description": "Le VIX a franchi 25 points. Pression vendeuse marquée."},
    },
    {
        "rule_id": "rule_vix_panic_30",
        "name": "VIX Supérieur à 30 (Stress Extrême / Panique)",
        "indicator": "vix",
        "operator": "cross_above",
        "threshold": 30.0,
        "rearm_threshold": 26.0,
        "severity": "critical",
        "cooldown_minutes": 720,
        "max_staleness_hours": 36.0,
        "channel": "both",
        "parameters": {"description": "Le VIX dépasse 30 points. Régime de crise ou de capitulation boursière."},
    },
    {
        "rule_id": "rule_fear_extreme_fear_25",
        "name": "Fear & Greed en Peur Extrême (< 25)",
        "indicator": "fear_and_greed",
        "operator": "cross_below",
        "threshold": 25.0,
        "rearm_threshold": 30.0,
        "severity": "warning",
        "cooldown_minutes": 1440,
        "max_staleness_hours": 48.0,
        "channel": "both",
        "parameters": {"description": "Sentiment de marché en zone de peur extrême (potentielle opportunité contrarienne)."},
    },
    {
        "rule_id": "rule_fear_extreme_greed_75",
        "name": "Fear & Greed en Euphorie / Cupidité Extrême (> 75)",
        "indicator": "fear_and_greed",
        "operator": "cross_above",
        "threshold": 75.0,
        "rearm_threshold": 70.0,
        "severity": "info",
        "cooldown_minutes": 1440,
        "max_staleness_hours": 48.0,
        "channel": "both",
        "parameters": {"description": "Sentiment de marché en surchauffe haussière (risque de consolidation)."},
    },
    {
        "rule_id": "rule_yield_curve_inversion",
        "name": "Inversion de la Courbe des Taux (10Y-2Y < 0.0%)",
        "indicator": "yield_curve_10y2y",
        "operator": "cross_below",
        "threshold": 0.0,
        "rearm_threshold": 0.05,
        "severity": "warning",
        "cooldown_minutes": 2880,
        "max_staleness_hours": 72.0,
        "channel": "digest",
        "parameters": {"description": "L'écart 10 ans - 2 ans est négatif, signal précurseur classique de récession."},
    },
    {
        "rule_id": "rule_sahm_recession_signal",
        "name": "Déclenchement Règle de Sahm (Chômage US >= 0.50%)",
        "indicator": "sahm_rule",
        "operator": "gte",
        "threshold": 0.50,
        "rearm_threshold": 0.40,
        "severity": "critical",
        "cooldown_minutes": 4320,
        "max_staleness_hours": 720.0,
        "channel": "both",
        "parameters": {"description": "L'indicateur de Sahm a atteint 0.50%, signal statistique de début de récession américaine."},
    },
    {
        "rule_id": "rule_hy_spread_stress",
        "name": "Écartement Spread High Yield US (> 5.0%)",
        "indicator": "hy_spread",
        "operator": "cross_above",
        "threshold": 5.0,
        "rearm_threshold": 4.5,
        "severity": "warning",
        "cooldown_minutes": 2880,
        "max_staleness_hours": 72.0,
        "channel": "digest",
        "parameters": {"description": "Les spreads de crédit High Yield s'écartent, traduisant un durcissement des conditions de refinancement."},
    },
    {
        "rule_id": "rule_equity_sharp_drawdown",
        "name": "Baisse Quotidienne Forte Action Monde (<-2.5%)",
        "indicator": "equity_world_daily_return",
        "operator": "lt",
        "threshold": -0.025,
        "rearm_threshold": -0.010,
        "severity": "warning",
        "cooldown_minutes": 720,
        "max_staleness_hours": 24.0,
        "channel": "both",
        "parameters": {"description": "L'indice actions monde a chuté de plus de 2.5% sur la séance."},
    },
    {
        "rule_id": "rule_portfolio_mandate_breach",
        "name": "Violation de Mandat Réglementaire / UCITS",
        "indicator": "portfolio_mandate_breach",
        "operator": "gt",
        "threshold": 0.0,
        "rearm_threshold": 0.0,
        "severity": "critical",
        "cooldown_minutes": 720,
        "max_staleness_hours": 24.0,
        "channel": "both",
        "parameters": {"description": "Un portefeuille sous gestion présente une infraction active aux règles de son mandat."},
    },
    {
        "rule_id": "rule_portfolio_drift_large",
        "name": "Dérive d'Allocation Portefeuille (> 5.0%)",
        "indicator": "portfolio_max_drift",
        "operator": "gt",
        "threshold": 0.05,
        "rearm_threshold": 0.03,
        "severity": "warning",
        "cooldown_minutes": 1440,
        "max_staleness_hours": 24.0,
        "channel": "both",
        "parameters": {"description": "L'allocation d'un portefeuille dévie de plus de 5% de sa cible stratégique."},
    },
    {
        "rule_id": "rule_eod_runner_failed",
        "name": "Échec Pipeline de Clôture EOD",
        "indicator": "eod_pipeline_status",
        "operator": "eq",
        "threshold": 0.0,  # 0 = failed, 1 = success
        "rearm_threshold": 1.0,
        "severity": "critical",
        "cooldown_minutes": 360,
        "max_staleness_hours": 24.0,
        "channel": "both",
        "parameters": {"description": "Le pipeline quotidien de fixing et mark-to-market EOD s'est terminé en erreur."},
    },
]


def seed_default_alert_rules(store: NotificationStore) -> list[AlertRule]:
    """Populate default institutional surveillance rules if database is empty."""
    existing = {r.rule_id: r for r in store.list_rules(active_only=False)}
    created: list[AlertRule] = []
    for item in DEFAULT_ALERT_RULES:
        if item["rule_id"] not in existing:
            rule = AlertRule.from_dict(item)
            store.create_or_update_rule(rule)
            created.append(rule)
    return created


def evaluate_single_rule(
    rule: AlertRule,
    observation: IndicatorObservation | None,
    now: datetime | None = None,
) -> tuple[AlertEvent | None, bool]:
    """Evaluate an alert rule against an observation with hysteresis and cooldown.

    Returns:
        tuple of (generated AlertEvent or None, updated is_armed status).
    """
    now_utc = now or datetime.now(UTC)

    # 1. Quality & Freshness check
    if observation is None or observation.quality_status in (QualityStatus.MISSING, QualityStatus.STALE):
        # Data absence or staleness is NEVER a financial signal; emit DATA_QUALITY event if rule is critical
        if rule.severity == AlertSeverity.CRITICAL and rule.is_armed:
            msg = (
                f"Qualité des données dégradée pour {rule.name} : donnée pour '{rule.indicator}' "
                f"est {'absente' if observation is None else observation.quality_status.value}."
            )
            event = AlertEvent(
                event_id=f"evt_dq_{rule.rule_id}_{now_utc.strftime('%Y%m%d%H%M')}_{uuid.uuid4().hex[:4]}",
                rule_id=rule.rule_id,
                rule_name=f"[QUALITÉ DONNÉES] {rule.name}",
                indicator=rule.indicator,
                value=0.0,
                threshold=rule.threshold,
                severity=AlertSeverity.WARNING,
                message=msg,
                triggered_at=now_utc,
                context={"quality_status": "missing" if observation is None else observation.quality_status.value},
            )
            return event, rule.is_armed
        return None, rule.is_armed

    val = float(observation.value)
    thresh = float(rule.threshold)
    rearm = float(rule.rearm_threshold) if rule.rearm_threshold is not None else thresh

    # 2. Hysteresis re-arming evaluation
    is_armed = rule.is_armed
    if not is_armed:
        if rule.operator in (AlertOperator.GREATER_THAN, AlertOperator.GREATER_EQUAL, AlertOperator.CROSS_ABOVE):
            if val < rearm:
                is_armed = True
                logger.info("Alert rule '%s' re-armed: value %.4f fell below rearm threshold %.4f", rule.rule_id, val, rearm)
        elif rule.operator in (AlertOperator.LESS_THAN, AlertOperator.LESS_EQUAL, AlertOperator.CROSS_BELOW):
            if val > rearm:
                is_armed = True
                logger.info("Alert rule '%s' re-armed: value %.4f rose above rearm threshold %.4f", rule.rule_id, val, rearm)
        elif rule.operator == AlertOperator.EQUAL:
            if abs(val - thresh) > 1e-6:
                is_armed = True

    # 3. Condition evaluation
    condition_met = False
    if rule.operator == AlertOperator.GREATER_THAN:
        condition_met = val > thresh
    elif rule.operator == AlertOperator.GREATER_EQUAL:
        condition_met = val >= thresh
    elif rule.operator == AlertOperator.LESS_THAN:
        condition_met = val < thresh
    elif rule.operator == AlertOperator.LESS_EQUAL:
        condition_met = val <= thresh
    elif rule.operator == AlertOperator.EQUAL:
        condition_met = abs(val - thresh) < 1e-6
    elif rule.operator == AlertOperator.CROSS_ABOVE:
        condition_met = val >= thresh
    elif rule.operator == AlertOperator.CROSS_BELOW:
        condition_met = val <= thresh

    # 4. Cooldown check
    in_cooldown = False
    if rule.last_triggered_at is not None:
        elapsed = (now_utc - rule.last_triggered_at).total_seconds() / 60.0
        if elapsed < rule.cooldown_minutes:
            in_cooldown = True

    # 5. Trigger event if armed, condition met, and not in cooldown
    if condition_met and is_armed and not in_cooldown:
        is_armed = False  # Disarm until re-arm boundary is reached
        op_label = ">=" if "above" in rule.operator.value or "gte" in rule.operator.value else ("<=" if "below" in rule.operator.value or "lte" in rule.operator.value else str(rule.operator.value))
        msg = f"{rule.name} déclenchée : {rule.indicator} = {val:.4f} ({op_label} seuil {thresh:.4f})."
        event = AlertEvent(
            event_id=f"evt_{rule.rule_id}_{now_utc.strftime('%Y%m%d%H%M')}_{uuid.uuid4().hex[:4]}",
            rule_id=rule.rule_id,
            rule_name=rule.name,
            indicator=rule.indicator,
            value=val,
            threshold=thresh,
            severity=rule.severity,
            message=msg,
            triggered_at=now_utc,
            context={
                "operator": rule.operator.value,
                "observation_date": observation.observation_date,
                "rearm_threshold": rule.rearm_threshold,
                "source": observation.source,
            },
        )
        return event, is_armed

    return None, is_armed


def evaluate_all_rules(
    store: NotificationStore,
    observations: dict[str, IndicatorObservation],
    now: datetime | None = None,
) -> list[AlertEvent]:
    """Surveil all active rules against latest observations and record state changes."""
    now_utc = now or datetime.now(UTC)
    rules = store.list_rules(active_only=True)
    events: list[AlertEvent] = []

    for rule in rules:
        obs = observations.get(rule.indicator)
        event, new_armed = evaluate_single_rule(rule, obs, now=now_utc)

        new_triggered_at = now_utc if event else rule.last_triggered_at
        store.update_rule_state(
            rule_id=rule.rule_id,
            is_armed=new_armed,
            last_triggered_at=new_triggered_at,
            last_evaluated_at=now_utc,
        )

        if event:
            store.record_alert_event(event)
            events.append(event)
            logger.info("Alert triggered: %s", event.message)

    return events
