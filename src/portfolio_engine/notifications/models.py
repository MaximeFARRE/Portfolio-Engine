"""Data models and schemas for the Portfolio Engine notification and alerting subsystem.

Defines alert rules, operators, hysteresis thresholds, indicator observations,
recipient preferences, scheduling configurations, and delivery outbox audits.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any


class AlertSeverity(StrEnum):
    """Severity classification of an alert."""

    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class AlertOperator(StrEnum):
    """Comparison operator for rule evaluation."""

    GREATER_THAN = "gt"
    LESS_THAN = "lt"
    GREATER_EQUAL = "gte"
    LESS_EQUAL = "lte"
    EQUAL = "eq"
    CROSS_ABOVE = "cross_above"
    CROSS_BELOW = "cross_below"


class AlertChannel(StrEnum):
    """Dispatch channel preference."""

    IMMEDIATE = "immediate"
    DIGEST = "digest"
    BOTH = "both"


class ReportType(StrEnum):
    """Type of automated notification report."""

    MORNING_BRIEFING = "morning_briefing"
    EVENING_EOD = "evening_eod"
    INTRADAY_ALERT = "intraday_alert"
    CUSTOM = "custom"


class DeliveryStatus(StrEnum):
    """Status of an email notification dispatch."""

    PENDING = "PENDING"
    SENT = "SENT"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class QualityStatus(StrEnum):
    """Data observation freshness and quality status."""

    OK = "ok"
    STALE = "stale"
    MISSING = "missing"


@dataclass(frozen=True, slots=True)
class NotificationRecipient:
    """An authorized subscriber to notification reports and alerts."""

    recipient_id: str
    email: str
    name: str = ""
    is_active: bool = True
    preferences: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    verified_at: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "recipient_id": self.recipient_id,
            "email": self.email,
            "name": self.name,
            "is_active": self.is_active,
            "preferences": self.preferences,
            "created_at": self.created_at.isoformat(),
            "verified_at": self.verified_at.isoformat() if self.verified_at else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NotificationRecipient:
        created = data.get("created_at")
        if isinstance(created, str):
            created = datetime.fromisoformat(created)
        elif not isinstance(created, datetime):
            created = datetime.now(UTC)

        verified = data.get("verified_at")
        if isinstance(verified, str):
            verified = datetime.fromisoformat(verified)

        return cls(
            recipient_id=str(data["recipient_id"]),
            email=str(data["email"]).strip().lower(),
            name=str(data.get("name", "")),
            is_active=bool(data.get("is_active", True)),
            preferences=data.get("preferences") or {},
            created_at=created,
            verified_at=verified,
        )


@dataclass(frozen=True, slots=True)
class NotificationSchedule:
    """Cron-like dispatch schedule for automated briefings and recaps."""

    schedule_id: str
    report_type: ReportType
    local_time: str  # "HH:MM", e.g. "06:00", "22:15"
    timezone: str = "Europe/Paris"
    active_days: tuple[int, ...] = (0, 1, 2, 3, 4)  # Mon(0) - Fri(4)
    is_active: bool = True
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def to_dict(self) -> dict[str, Any]:
        return {
            "schedule_id": self.schedule_id,
            "report_type": self.report_type.value,
            "local_time": self.local_time,
            "timezone": self.timezone,
            "active_days": list(self.active_days),
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NotificationSchedule:
        created = data.get("created_at")
        created_dt = datetime.fromisoformat(created) if isinstance(created, str) else (created or datetime.now(UTC))
        updated = data.get("updated_at")
        updated_dt = datetime.fromisoformat(updated) if isinstance(updated, str) else (updated or datetime.now(UTC))
        days = tuple(data.get("active_days") or [0, 1, 2, 3, 4])
        return cls(
            schedule_id=str(data["schedule_id"]),
            report_type=ReportType(data["report_type"]),
            local_time=str(data["local_time"]),
            timezone=str(data.get("timezone", "Europe/Paris")),
            active_days=days,
            is_active=bool(data.get("is_active", True)),
            created_at=created_dt,
            updated_at=updated_dt,
        )


@dataclass
class AlertRule:
    """Configurable surveillance rule with threshold, hysteresis, and cooldown."""

    rule_id: str
    name: str
    indicator: str  # e.g. "vix", "fear_and_greed", "yield_curve_10y2y", "sahm_rule", "portfolio_drift", etc.
    operator: AlertOperator
    threshold: float
    rearm_threshold: float | None = None  # Hysteresis re-arm boundary
    severity: AlertSeverity = AlertSeverity.WARNING
    cooldown_minutes: int = 1440  # Default 24h cooldown to avoid duplicate spam
    max_staleness_hours: float = 48.0
    channel: AlertChannel = AlertChannel.BOTH
    is_active: bool = True
    is_armed: bool = True
    last_triggered_at: datetime | None = None
    last_evaluated_at: datetime | None = None
    parameters: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "name": self.name,
            "indicator": self.indicator,
            "operator": self.operator.value,
            "threshold": self.threshold,
            "rearm_threshold": self.rearm_threshold,
            "severity": self.severity.value,
            "cooldown_minutes": self.cooldown_minutes,
            "max_staleness_hours": self.max_staleness_hours,
            "channel": self.channel.value,
            "is_active": self.is_active,
            "is_armed": self.is_armed,
            "last_triggered_at": self.last_triggered_at.isoformat() if self.last_triggered_at else None,
            "last_evaluated_at": self.last_evaluated_at.isoformat() if self.last_evaluated_at else None,
            "parameters": self.parameters,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AlertRule:
        last_trig = data.get("last_triggered_at")
        last_trig_dt = datetime.fromisoformat(last_trig) if isinstance(last_trig, str) else last_trig
        last_eval = data.get("last_evaluated_at")
        last_eval_dt = datetime.fromisoformat(last_eval) if isinstance(last_eval, str) else last_eval

        return cls(
            rule_id=str(data["rule_id"]),
            name=str(data["name"]),
            indicator=str(data["indicator"]),
            operator=AlertOperator(data["operator"]),
            threshold=float(data["threshold"]),
            rearm_threshold=float(data["rearm_threshold"]) if data.get("rearm_threshold") is not None else None,
            severity=AlertSeverity(data.get("severity", "warning")),
            cooldown_minutes=int(data.get("cooldown_minutes", 1440)),
            max_staleness_hours=float(data.get("max_staleness_hours", 48.0)),
            channel=AlertChannel(data.get("channel", "both")),
            is_active=bool(data.get("is_active", True)),
            is_armed=bool(data.get("is_armed", True)),
            last_triggered_at=last_trig_dt,
            last_evaluated_at=last_eval_dt,
            parameters=data.get("parameters") or {},
        )


@dataclass(frozen=True, slots=True)
class IndicatorObservation:
    """Point-in-time capture of an indicator for alerting and macro snapshots."""

    obs_id: str
    indicator: str
    value: float
    observation_date: str  # YYYY-MM-DD
    available_at: datetime
    captured_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    source: str = "engine"
    quality_status: QualityStatus = QualityStatus.OK
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "obs_id": self.obs_id,
            "indicator": self.indicator,
            "value": self.value,
            "observation_date": self.observation_date,
            "available_at": self.available_at.isoformat(),
            "captured_at": self.captured_at.isoformat(),
            "source": self.source,
            "quality_status": self.quality_status.value,
            "metadata": self.metadata,
        }


@dataclass(frozen=True, slots=True)
class AlertEvent:
    """Historical audit log entry of a triggered alert rule."""

    event_id: str
    rule_id: str
    rule_name: str
    indicator: str
    value: float
    threshold: float
    severity: AlertSeverity
    message: str
    triggered_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    acknowledged_at: datetime | None = None
    is_resolved: bool = False
    context: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "rule_id": self.rule_id,
            "rule_name": self.rule_name,
            "indicator": self.indicator,
            "value": self.value,
            "threshold": self.threshold,
            "severity": self.severity.value,
            "message": self.message,
            "triggered_at": self.triggered_at.isoformat(),
            "acknowledged_at": self.acknowledged_at.isoformat() if self.acknowledged_at else None,
            "is_resolved": self.is_resolved,
            "context": self.context,
        }


@dataclass(frozen=True, slots=True)
class NotificationDelivery:
    """Immutable audit record of an email notification dispatch."""

    delivery_id: str
    idempotency_key: str
    report_type: ReportType
    subject: str
    content_html: str
    content_text: str
    recipients: tuple[str, ...]
    provider: str  # "resend", "smtp", "console_mock"
    status: DeliveryStatus
    error_message: str | None = None
    sent_at: datetime | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def to_dict(self) -> dict[str, Any]:
        return {
            "delivery_id": self.delivery_id,
            "idempotency_key": self.idempotency_key,
            "report_type": self.report_type.value,
            "subject": self.subject,
            "content_html": self.content_html,
            "content_text": self.content_text,
            "recipients": list(self.recipients),
            "provider": self.provider,
            "status": self.status.value,
            "error_message": self.error_message,
            "sent_at": self.sent_at.isoformat() if self.sent_at else None,
            "created_at": self.created_at.isoformat(),
        }
