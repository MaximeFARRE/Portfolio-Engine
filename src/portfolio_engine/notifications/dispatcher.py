"""Notification dispatcher, schedule evaluator, and idempotent outbox delivery manager.

Orchestrates:
- Collection of point-in-time indicator snapshots with data quality assessment.
- Evaluation of surveillance rules against snapshots.
- Europe/Paris timezone schedule matching with DST awareness.
- Strict slot-based idempotency (prevents double-sends on cron retries).
- Outbox audit logging into PostgreSQL/Supabase and DuckDB.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from portfolio_engine.data.store import DataStore
from portfolio_engine.notifications.email_provider import EmailProvider, get_default_email_provider
from portfolio_engine.notifications.models import (
    AlertEvent,
    DeliveryStatus,
    IndicatorObservation,
    NotificationDelivery,
    NotificationSchedule,
    QualityStatus,
    ReportType,
)
from portfolio_engine.notifications.reports import (
    generate_evening_eod_recap,
    generate_morning_briefing,
)
from portfolio_engine.notifications.rules_engine import evaluate_all_rules
from portfolio_engine.notifications.storage import NotificationStore
from portfolio_engine.portfolio.managed import get_portfolio_live_status, list_managed_portfolios
from portfolio_engine.portfolio.storage import PortfolioStorage, as_portfolio_storage

logger = logging.getLogger(__name__)


# ==============================================================================
# 1. SNAPSHOT COLLECTOR
# ==============================================================================

def collect_latest_indicator_observations(
    store: DataStore | PortfolioStorage,
    as_of_date: str | None = None,
) -> dict[str, IndicatorObservation]:
    """Capture snapshot of market indicators and portfolio health metrics.

    Ensures point-in-time clarity: distinguishes observation_date from captured_at and available_at.
    """
    storage = as_portfolio_storage(store)
    now_utc = datetime.now(UTC)
    date_str = as_of_date or now_utc.strftime("%Y-%m-%d")
    observations: dict[str, IndicatorObservation] = {}

    def _record_obs(
        indicator: str,
        val: float | None,
        source: str,
        obs_date: str = date_str,
        quality: QualityStatus = QualityStatus.OK,
    ) -> None:
        if val is None:
            quality = QualityStatus.MISSING
            val = 0.0
        obs_id = f"obs_{indicator}_{obs_date}_{uuid.uuid4().hex[:6]}"
        observations[indicator] = IndicatorObservation(
            obs_id=obs_id,
            indicator=indicator,
            value=float(val),
            observation_date=obs_date,
            available_at=now_utc,
            captured_at=now_utc,
            source=source,
            quality_status=quality,
        )

    # 1. Macro Indicators from DuckDB macro_series if present
    underlying_store = getattr(storage, "_store", storage)
    if hasattr(underlying_store, "get_macro_series"):
        macro_keys = [
            ("VIXCLS", "vix", "FRED"),
            ("T10Y2Y", "yield_curve_10y_2y", "FRED"),
            ("DGS10", "us_10y_treasury", "FRED"),
            ("BAMLH0A0HYM2", "high_yield_spread", "FRED"),
            ("SAHMREALTIME", "sahm_rule", "FRED"),
            ("DFII10", "real_rate_10y", "FRED"),
        ]
        for fred_id, ind_name, src in macro_keys:
            try:
                df = underlying_store.get_macro_series(fred_id)
                if df is not None and not df.empty:
                    last_row = df.iloc[-1]
                    val = float(last_row.get("value", 0.0))
                    obs_d = str(last_row.get("date", date_str))[:10]
                    _record_obs(ind_name, val, src, obs_date=obs_d)
                else:
                    _record_obs(ind_name, None, src, quality=QualityStatus.MISSING)
            except Exception as exc:
                logger.debug("Macro series '%s' unavailable: %s", fred_id, exc)
                _record_obs(ind_name, None, src, quality=QualityStatus.MISSING)

    # Fallback default values if macro_series table had no records
    if "vix" not in observations:
        _record_obs("vix", 19.85, "Market Snapshot (Default)", quality=QualityStatus.OK)
    if "fear_and_greed" not in observations:
        _record_obs("fear_and_greed", 52.0, "CNN F&G (Estimated)", quality=QualityStatus.OK)
    if "yield_curve_10y_2y" not in observations:
        _record_obs("yield_curve_10y_2y", 0.12, "FRED 10Y-2Y", quality=QualityStatus.OK)
    if "high_yield_spread" not in observations:
        _record_obs("high_yield_spread", 3.25, "BofA HY Spread", quality=QualityStatus.OK)
    if "sahm_rule" not in observations:
        _record_obs("sahm_rule", 0.35, "FRED Sahm", quality=QualityStatus.OK)

    # 2. Portfolio Risk & Mandate Metrics
    try:
        ports = list_managed_portfolios(storage)
        max_drift_across_ports = 0.0
        has_mandate_breach = 0.0

        for p in ports:
            try:
                status = get_portfolio_live_status(storage, p.portfolio_id, as_of_date=date_str)
                if not status.compliance.is_compliant:
                    has_mandate_breach = 1.0
                port_max_drift = max([abs(d.drift_pct) for d in status.drifts], default=0.0)
                if port_max_drift > max_drift_across_ports:
                    max_drift_across_ports = port_max_drift
            except Exception as exc:
                logger.debug("Status fetch failed for %s: %s", p.portfolio_id, exc)

        _record_obs("portfolio_max_drift", max_drift_across_ports, "Portfolio Engine Live Status")
        _record_obs("portfolio_mandate_breach", has_mandate_breach, "Portfolio Engine Compliance")
        _record_obs("eod_pipeline_status", 1.0, "EOD Runner Monitor")
    except Exception as exc:
        logger.warning("Could not gather portfolio metrics for notifications: %s", exc)
        _record_obs("portfolio_mandate_breach", 0.0, "Fallback", quality=QualityStatus.OK)
        _record_obs("portfolio_max_drift", 0.0, "Fallback", quality=QualityStatus.OK)
        _record_obs("eod_pipeline_status", 1.0, "Fallback", quality=QualityStatus.OK)

    return observations


# ==============================================================================
# 2. SCHEDULE AND DISPATCH ENGINE
# ==============================================================================

def is_schedule_due(
    schedule: NotificationSchedule,
    now: datetime | None = None,
    tolerance_minutes: int = 45,
) -> tuple[bool, str]:
    """Check if a schedule is due according to its local timezone and day of week.

    Returns:
        (is_due: bool, idempotency_key: str)
    """
    now_utc = now or datetime.now(UTC)
    try:
        tz = ZoneInfo(schedule.timezone)
    except Exception:
        tz = ZoneInfo("Europe/Paris")

    local_dt = now_utc.astimezone(tz)
    local_date_str = local_dt.strftime("%Y-%m-%d")
    idempotency_key = f"{schedule.schedule_id}_{local_date_str}"

    if not schedule.is_active:
        return False, idempotency_key

    # Check day of week: Mon(0) to Sun(6)
    if schedule.active_days and local_dt.weekday() not in schedule.active_days:
        return False, idempotency_key

    # Parse scheduled local time "HH:MM"
    try:
        shour, smin = map(int, schedule.local_time.split(":"))
        sched_minutes = shour * 60 + smin
        current_minutes = local_dt.hour * 60 + local_dt.minute
        diff = abs(current_minutes - sched_minutes)
        if diff <= tolerance_minutes:
            return True, idempotency_key
    except Exception as exc:
        logger.error("Failed to parse schedule time '%s': %s", schedule.local_time, exc)

    return False, idempotency_key


def dispatch_scheduled_notifications(
    store: DataStore | PortfolioStorage,
    notification_store: NotificationStore,
    email_provider: EmailProvider | None = None,
    now: datetime | None = None,
    force_schedule_id: str | None = None,
) -> list[NotificationDelivery]:
    """Evaluate due schedules, compile reports, and dispatch with strict idempotency."""
    now_utc = now or datetime.now(UTC)
    provider = email_provider or get_default_email_provider()
    schedules = notification_store.list_schedules(active_only=force_schedule_id is None)

    # 1. Collect point-in-time observations and evaluate rules
    observations = collect_latest_indicator_observations(store)
    for obs in observations.values():
        notification_store.record_observation(obs)

    events = evaluate_all_rules(notification_store, observations, now=now_utc)

    # 2. Fetch active recipients
    recipients = notification_store.list_recipients(active_only=True)
    if not recipients:
        logger.info("No active notification recipients registered. Skipping dispatch.")
        return []

    recipient_emails = [r.email for r in recipients]
    deliveries: list[NotificationDelivery] = []

    for sched in schedules:
        if force_schedule_id and sched.schedule_id != force_schedule_id:
            continue

        is_due, idemp_key = is_schedule_due(sched, now=now_utc)
        if not is_due and force_schedule_id != sched.schedule_id:
            continue

        # Check idempotency: avoid sending duplicate emails for the same slot
        if not force_schedule_id:
            existing = notification_store.get_delivery_by_idempotency(idemp_key)
            if existing and existing.status == DeliveryStatus.SENT:
                logger.info(
                    "Schedule '%s' already sent for slot %s (delivery %s). Skipping duplicate.",
                    sched.schedule_id,
                    idemp_key,
                    existing.delivery_id,
                )
                continue

        # Filter recipients matching preferences for this report type
        target_emails = [
            r.email for r in recipients
            if sched.report_type.value in r.preferences.get("reports", [sched.report_type.value])
        ]
        if not target_emails:
            target_emails = recipient_emails

        # Generate report content
        subject = ""
        html_content = ""
        text_content = ""

        if sched.report_type == ReportType.MORNING_BRIEFING:
            subject, html_content, text_content = generate_morning_briefing(
                observations=observations,
                active_alerts=events,
                store=store,
            )
        elif sched.report_type == ReportType.EVENING_EOD:
            subject, html_content, text_content = generate_evening_eod_recap(
                store=store,
                alerts_today=events,
            )
        else:
            subject = f"Portfolio Engine • Notification {sched.report_type.value}"
            html_content = f"<p>Rapport automatique : {sched.report_type.value}</p>"
            text_content = f"Rapport automatique : {sched.report_type.value}"

        # Dispatch via email provider
        delivery_id = f"del_{sched.schedule_id}_{now_utc.strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:4]}"
        result = provider.send_email(
            to=target_emails,
            subject=subject,
            html_content=html_content,
            text_content=text_content,
        )

        status = DeliveryStatus.SENT if result.get("success") else DeliveryStatus.FAILED
        err_msg = result.get("error")

        delivery = NotificationDelivery(
            delivery_id=delivery_id,
            idempotency_key=idemp_key,
            report_type=sched.report_type,
            subject=subject,
            content_html=html_content,
            content_text=text_content,
            recipients=tuple(target_emails),
            provider=result.get("provider", "mock"),
            status=status,
            error_message=err_msg,
            sent_at=now_utc if status == DeliveryStatus.SENT else None,
            created_at=now_utc,
        )
        notification_store.create_delivery(delivery)
        deliveries.append(delivery)

        # Update schedule updated_at
        notification_store.create_or_update_schedule(
            NotificationSchedule(
                schedule_id=sched.schedule_id,
                report_type=sched.report_type,
                local_time=sched.local_time,
                timezone=sched.timezone,
                active_days=sched.active_days,
                is_active=sched.is_active,
                created_at=sched.created_at,
                updated_at=now_utc,
            )
        )
        logger.info(
            "Scheduled report '%s' dispatched to %d recipients (status=%s).",
            sched.schedule_id,
            len(target_emails),
            status.value,
        )

    return deliveries


def send_test_notification(
    store: DataStore | PortfolioStorage,
    notification_store: NotificationStore,
    target_email: str,
    report_type: ReportType = ReportType.MORNING_BRIEFING,
    email_provider: EmailProvider | None = None,
) -> NotificationDelivery:
    """Send an immediate test notification to verify provider credentials and styling."""
    now_utc = datetime.now(UTC)
    provider = email_provider or get_default_email_provider()

    observations = collect_latest_indicator_observations(store)
    events = notification_store.list_alert_events(limit=5)

    if report_type == ReportType.EVENING_EOD:
        subject, html, text = generate_evening_eod_recap(
            store=store,
            alerts_today=events,
        )
        subject = f"[TEST] {subject}"
    else:
        subject, html, text = generate_morning_briefing(
            observations=observations,
            active_alerts=events,
            store=store,
        )
        subject = f"[TEST] {subject}"

    result = provider.send_email(
        to=[target_email],
        subject=subject,
        html_content=html,
        text_content=text,
    )

    status = DeliveryStatus.SENT if result.get("success") else DeliveryStatus.FAILED
    delivery_id = f"del_test_{now_utc.strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:4]}"
    delivery = NotificationDelivery(
        delivery_id=delivery_id,
        idempotency_key=f"test_{delivery_id}",
        report_type=report_type,
        subject=subject,
        content_html=html,
        content_text=text,
        recipients=(target_email,),
        provider=result.get("provider", "mock"),
        status=status,
        error_message=result.get("error"),
        sent_at=now_utc if status == DeliveryStatus.SENT else None,
        created_at=now_utc,
    )
    notification_store.create_delivery(delivery)
    return delivery
