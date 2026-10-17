"""Notification, alerting, surveillance, and automated dispatch system.

Provides:
- Alert rules engine with hysteresis re-arming, cooldowns, and staleness handling.
- Time-Weighted Return (TWR) flow-neutralized daily, MTD, and YTD performance calculations.
- Automated morning briefings (06:00 Europe/Paris) and evening EOD recaps (22:15 Europe/Paris).
- Multi-provider email dispatch (Resend API via httpx, ConsoleMock for tests).
- Delivery outbox with strict slot-based idempotency and audit logs.
- MCP server tools and REST endpoints for configuration.
"""

from portfolio_engine.notifications.dispatcher import (
    collect_latest_indicator_observations,
    dispatch_scheduled_notifications,
    is_schedule_due,
    send_test_notification,
)
from portfolio_engine.notifications.email_provider import (
    ConsoleMockEmailProvider,
    EmailProvider,
    ResendEmailProvider,
    get_default_email_provider,
)
from portfolio_engine.notifications.models import (
    AlertChannel,
    AlertEvent,
    AlertOperator,
    AlertRule,
    AlertSeverity,
    DeliveryStatus,
    IndicatorObservation,
    NotificationDelivery,
    NotificationRecipient,
    NotificationSchedule,
    QualityStatus,
    ReportType,
)
from portfolio_engine.notifications.reports import (
    PortfolioPerformanceMetrics,
    compute_portfolio_twr_performance,
    generate_evening_eod_recap,
    generate_morning_briefing,
)
from portfolio_engine.notifications.rules_engine import (
    DEFAULT_ALERT_RULES,
    evaluate_all_rules,
    evaluate_single_rule,
    seed_default_alert_rules,
)
from portfolio_engine.notifications.storage import NotificationStore

__all__ = [
    "AlertChannel",
    "AlertEvent",
    "AlertOperator",
    "AlertRule",
    "AlertSeverity",
    "ConsoleMockEmailProvider",
    "DEFAULT_ALERT_RULES",
    "DeliveryStatus",
    "EmailProvider",
    "IndicatorObservation",
    "NotificationDelivery",
    "NotificationRecipient",
    "NotificationSchedule",
    "NotificationStore",
    "PortfolioPerformanceMetrics",
    "QualityStatus",
    "ReportType",
    "ResendEmailProvider",
    "collect_latest_indicator_observations",
    "compute_portfolio_twr_performance",
    "dispatch_scheduled_notifications",
    "evaluate_all_rules",
    "evaluate_single_rule",
    "generate_evening_eod_recap",
    "generate_morning_briefing",
    "get_default_email_provider",
    "is_schedule_due",
    "seed_default_alert_rules",
    "send_test_notification",
]
