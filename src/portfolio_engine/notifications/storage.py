"""Unified storage adapter for notification recipients, schedules, alert rules, and audit logs.

Seamlessly supports both local in-memory DuckDB (for tests & development)
and production PostgreSQL / Supabase with Row Level Security (RLS).
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import UTC, date, datetime
from typing import Any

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

logger = logging.getLogger(__name__)


class NotificationStore:
    """Storage manager for the notification and alerting subsystem."""

    def __init__(self, conn_or_store: Any = None, db_path: str | None = None) -> None:
        """Initialize with either a DuckDB connection, db path, psycopg connection, or PortfolioStorage."""
        if db_path is not None:
            import duckdb
            self._conn = duckdb.connect(db_path)
        elif isinstance(conn_or_store, str):
            import duckdb
            self._conn = duckdb.connect(conn_or_store)
        elif conn_or_store is None:
            import duckdb
            self._conn = duckdb.connect(":memory:")
        elif hasattr(conn_or_store, "_conn"):
            self._conn = conn_or_store._conn
        else:
            self._conn = conn_or_store

        self._is_postgres = hasattr(self._conn, "cursor") and not hasattr(self._conn, "register")
        self._schema_initialized = False

    def ensure_schema(self) -> None:
        """Create tables if they do not exist."""
        if self._schema_initialized:
            return

        if self._is_postgres:
            self._ensure_postgres_schema()
        else:
            self._ensure_duckdb_schema()

        self._schema_initialized = True

    def _ensure_duckdb_schema(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS notification_recipients (
                recipient_id VARCHAR PRIMARY KEY,
                email VARCHAR NOT NULL UNIQUE,
                name VARCHAR,
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                preferences VARCHAR NOT NULL DEFAULT '{}',
                created_at TIMESTAMP WITH TIME ZONE NOT NULL,
                verified_at TIMESTAMP WITH TIME ZONE
            );

            CREATE TABLE IF NOT EXISTS notification_schedules (
                schedule_id VARCHAR PRIMARY KEY,
                report_type VARCHAR NOT NULL,
                local_time VARCHAR NOT NULL,
                timezone VARCHAR NOT NULL DEFAULT 'Europe/Paris',
                active_days VARCHAR NOT NULL DEFAULT '[0,1,2,3,4]',
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                created_at TIMESTAMP WITH TIME ZONE NOT NULL,
                updated_at TIMESTAMP WITH TIME ZONE NOT NULL
            );

            CREATE TABLE IF NOT EXISTS alert_rules (
                rule_id VARCHAR PRIMARY KEY,
                name VARCHAR NOT NULL,
                indicator VARCHAR NOT NULL,
                operator VARCHAR NOT NULL,
                threshold DOUBLE NOT NULL,
                rearm_threshold DOUBLE,
                severity VARCHAR NOT NULL DEFAULT 'warning',
                cooldown_minutes INTEGER NOT NULL DEFAULT 1440,
                max_staleness_hours DOUBLE NOT NULL DEFAULT 48.0,
                channel VARCHAR NOT NULL DEFAULT 'both',
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                is_armed BOOLEAN NOT NULL DEFAULT TRUE,
                last_triggered_at TIMESTAMP WITH TIME ZONE,
                last_evaluated_at TIMESTAMP WITH TIME ZONE,
                parameters VARCHAR NOT NULL DEFAULT '{}'
            );

            CREATE TABLE IF NOT EXISTS indicator_observations (
                obs_id VARCHAR PRIMARY KEY,
                indicator VARCHAR NOT NULL,
                value DOUBLE NOT NULL,
                observation_date VARCHAR NOT NULL,
                available_at TIMESTAMP WITH TIME ZONE NOT NULL,
                captured_at TIMESTAMP WITH TIME ZONE NOT NULL,
                source VARCHAR NOT NULL DEFAULT 'engine',
                quality_status VARCHAR NOT NULL DEFAULT 'ok',
                metadata VARCHAR NOT NULL DEFAULT '{}'
            );

            CREATE TABLE IF NOT EXISTS alert_events (
                event_id VARCHAR PRIMARY KEY,
                rule_id VARCHAR NOT NULL,
                rule_name VARCHAR NOT NULL,
                indicator VARCHAR NOT NULL,
                value DOUBLE NOT NULL,
                threshold DOUBLE NOT NULL,
                severity VARCHAR NOT NULL,
                message VARCHAR NOT NULL,
                triggered_at TIMESTAMP WITH TIME ZONE NOT NULL,
                acknowledged_at TIMESTAMP WITH TIME ZONE,
                is_resolved BOOLEAN NOT NULL DEFAULT FALSE,
                context VARCHAR NOT NULL DEFAULT '{}'
            );

            CREATE TABLE IF NOT EXISTS notification_deliveries (
                delivery_id VARCHAR PRIMARY KEY,
                idempotency_key VARCHAR NOT NULL UNIQUE,
                report_type VARCHAR NOT NULL,
                subject VARCHAR NOT NULL,
                content_html VARCHAR NOT NULL,
                content_text VARCHAR NOT NULL,
                recipients VARCHAR NOT NULL,
                provider VARCHAR NOT NULL,
                status VARCHAR NOT NULL,
                error_message VARCHAR,
                sent_at TIMESTAMP WITH TIME ZONE,
                created_at TIMESTAMP WITH TIME ZONE NOT NULL
            );
            """
        )

    def _ensure_postgres_schema(self) -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS public.live_notification_recipients (
                    recipient_id VARCHAR(64) PRIMARY KEY,
                    email VARCHAR(255) NOT NULL UNIQUE,
                    name VARCHAR(255),
                    is_active BOOLEAN NOT NULL DEFAULT TRUE,
                    preferences JSONB NOT NULL DEFAULT '{}'::jsonb,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    verified_at TIMESTAMPTZ
                );

                CREATE TABLE IF NOT EXISTS public.live_notification_schedules (
                    schedule_id VARCHAR(64) PRIMARY KEY,
                    report_type VARCHAR(64) NOT NULL,
                    local_time VARCHAR(16) NOT NULL,
                    timezone VARCHAR(64) NOT NULL DEFAULT 'Europe/Paris',
                    active_days JSONB NOT NULL DEFAULT '[0,1,2,3,4]'::jsonb,
                    is_active BOOLEAN NOT NULL DEFAULT TRUE,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS public.live_alert_rules (
                    rule_id VARCHAR(64) PRIMARY KEY,
                    name VARCHAR(255) NOT NULL,
                    indicator VARCHAR(64) NOT NULL,
                    operator VARCHAR(32) NOT NULL,
                    threshold NUMERIC(18, 6) NOT NULL,
                    rearm_threshold NUMERIC(18, 6),
                    severity VARCHAR(32) NOT NULL DEFAULT 'warning',
                    cooldown_minutes INTEGER NOT NULL DEFAULT 1440,
                    max_staleness_hours NUMERIC(10, 2) NOT NULL DEFAULT 48.0,
                    channel VARCHAR(32) NOT NULL DEFAULT 'both',
                    is_active BOOLEAN NOT NULL DEFAULT TRUE,
                    is_armed BOOLEAN NOT NULL DEFAULT TRUE,
                    last_triggered_at TIMESTAMPTZ,
                    last_evaluated_at TIMESTAMPTZ,
                    parameters JSONB NOT NULL DEFAULT '{}'::jsonb
                );

                CREATE TABLE IF NOT EXISTS public.live_indicator_observations (
                    obs_id VARCHAR(64) PRIMARY KEY,
                    indicator VARCHAR(64) NOT NULL,
                    value NUMERIC(18, 6) NOT NULL,
                    observation_date DATE NOT NULL,
                    available_at TIMESTAMPTZ NOT NULL,
                    captured_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    source VARCHAR(64) NOT NULL DEFAULT 'engine',
                    quality_status VARCHAR(32) NOT NULL DEFAULT 'ok',
                    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
                );

                CREATE TABLE IF NOT EXISTS public.live_alert_events (
                    event_id VARCHAR(64) PRIMARY KEY,
                    rule_id VARCHAR(64) NOT NULL,
                    rule_name VARCHAR(255) NOT NULL,
                    indicator VARCHAR(64) NOT NULL,
                    value NUMERIC(18, 6) NOT NULL,
                    threshold NUMERIC(18, 6) NOT NULL,
                    severity VARCHAR(32) NOT NULL,
                    message TEXT NOT NULL,
                    triggered_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    acknowledged_at TIMESTAMPTZ,
                    is_resolved BOOLEAN NOT NULL DEFAULT FALSE,
                    context JSONB NOT NULL DEFAULT '{}'::jsonb
                );

                CREATE TABLE IF NOT EXISTS public.live_notification_deliveries (
                    delivery_id VARCHAR(64) PRIMARY KEY,
                    idempotency_key VARCHAR(128) NOT NULL UNIQUE,
                    report_type VARCHAR(64) NOT NULL,
                    subject VARCHAR(255) NOT NULL,
                    content_html TEXT NOT NULL,
                    content_text TEXT NOT NULL,
                    recipients JSONB NOT NULL,
                    provider VARCHAR(64) NOT NULL,
                    status VARCHAR(32) NOT NULL,
                    error_message TEXT,
                    sent_at TIMESTAMPTZ,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )
            self._conn.commit()

    # =========================================================================
    # Recipients CRUD
    # =========================================================================

    def create_or_update_recipient(self, recipient: NotificationRecipient) -> None:
        self.ensure_schema()
        prefs_json = json.dumps(recipient.preferences)
        if self._is_postgres:
            with self._conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO public.live_notification_recipients (
                        recipient_id, email, name, is_active, preferences, created_at, verified_at
                    ) VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s)
                    ON CONFLICT (recipient_id) DO UPDATE SET
                        email = EXCLUDED.email,
                        name = EXCLUDED.name,
                        is_active = EXCLUDED.is_active,
                        preferences = EXCLUDED.preferences,
                        verified_at = EXCLUDED.verified_at
                    """,
                    (
                        recipient.recipient_id,
                        recipient.email,
                        recipient.name,
                        recipient.is_active,
                        prefs_json,
                        recipient.created_at,
                        recipient.verified_at,
                    ),
                )
            self._conn.commit()
        else:
            self._conn.execute(
                """
                INSERT INTO notification_recipients (
                    recipient_id, email, name, is_active, preferences, created_at, verified_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (recipient_id) DO UPDATE SET
                    email = excluded.email,
                    name = excluded.name,
                    is_active = excluded.is_active,
                    preferences = excluded.preferences,
                    verified_at = excluded.verified_at
                """,
                [
                    recipient.recipient_id,
                    recipient.email,
                    recipient.name,
                    recipient.is_active,
                    prefs_json,
                    recipient.created_at,
                    recipient.verified_at,
                ],
            )

    def get_recipient(self, recipient_id: str) -> NotificationRecipient | None:
        self.ensure_schema()
        tbl = "public.live_notification_recipients" if self._is_postgres else "notification_recipients"
        query = f"SELECT recipient_id, email, name, is_active, preferences, created_at, verified_at FROM {tbl} WHERE recipient_id = {'%s' if self._is_postgres else '?'}"
        if self._is_postgres:
            with self._conn.cursor() as cur:
                cur.execute(query, (recipient_id,))
                row = cur.fetchone()
        else:
            row = self._conn.execute(query, [recipient_id]).fetchone()

        if not row:
            return None
        prefs = json.loads(row[4]) if isinstance(row[4], str) else (row[4] or {})
        return NotificationRecipient(
            recipient_id=row[0],
            email=row[1],
            name=row[2] or "",
            is_active=bool(row[3]),
            preferences=prefs,
            created_at=row[5] if isinstance(row[5], datetime) else datetime.fromisoformat(str(row[5])),
            verified_at=row[6] if isinstance(row[6], datetime) or row[6] is None else datetime.fromisoformat(str(row[6])),
        )

    def list_recipients(self, active_only: bool = True) -> list[NotificationRecipient]:
        self.ensure_schema()
        tbl = "public.live_notification_recipients" if self._is_postgres else "notification_recipients"
        where_clause = "WHERE is_active = TRUE" if active_only else ""
        query = f"SELECT recipient_id, email, name, is_active, preferences, created_at, verified_at FROM {tbl} {where_clause} ORDER BY email ASC"
        if self._is_postgres:
            with self._conn.cursor() as cur:
                cur.execute(query)
                rows = cur.fetchall()
        else:
            rows = self._conn.execute(query).fetchall()

        recipients: list[NotificationRecipient] = []
        for r in rows:
            prefs = json.loads(r[4]) if isinstance(r[4], str) else (r[4] or {})
            recipients.append(
                NotificationRecipient(
                    recipient_id=r[0],
                    email=r[1],
                    name=r[2] or "",
                    is_active=bool(r[3]),
                    preferences=prefs,
                    created_at=r[5] if isinstance(r[5], datetime) else datetime.fromisoformat(str(r[5])),
                    verified_at=r[6] if isinstance(r[6], datetime) or r[6] is None else datetime.fromisoformat(str(r[6])),
                )
            )
        return recipients

    def delete_recipient(self, recipient_id: str) -> bool:
        self.ensure_schema()
        tbl = "public.live_notification_recipients" if self._is_postgres else "notification_recipients"
        query = f"DELETE FROM {tbl} WHERE recipient_id = {'%s' if self._is_postgres else '?'}"
        if self._is_postgres:
            with self._conn.cursor() as cur:
                cur.execute(query, (recipient_id,))
                deleted = cur.rowcount > 0
            self._conn.commit()
            return deleted
        else:
            res = self._conn.execute(query, [recipient_id])
            return True

    # =========================================================================
    # Schedules CRUD
    # =========================================================================

    def create_or_update_schedule(self, schedule: NotificationSchedule) -> None:
        self.ensure_schema()
        days_json = json.dumps(list(schedule.active_days))
        if self._is_postgres:
            with self._conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO public.live_notification_schedules (
                        schedule_id, report_type, local_time, timezone, active_days, is_active, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s, %s)
                    ON CONFLICT (schedule_id) DO UPDATE SET
                        report_type = EXCLUDED.report_type,
                        local_time = EXCLUDED.local_time,
                        timezone = EXCLUDED.timezone,
                        active_days = EXCLUDED.active_days,
                        is_active = EXCLUDED.is_active,
                        updated_at = EXCLUDED.updated_at
                    """,
                    (
                        schedule.schedule_id,
                        schedule.report_type.value,
                        schedule.local_time,
                        schedule.timezone,
                        days_json,
                        schedule.is_active,
                        schedule.created_at,
                        schedule.updated_at,
                    ),
                )
            self._conn.commit()
        else:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO notification_schedules (
                    schedule_id, report_type, local_time, timezone, active_days, is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    schedule.schedule_id,
                    schedule.report_type.value,
                    schedule.local_time,
                    schedule.timezone,
                    days_json,
                    schedule.is_active,
                    schedule.created_at,
                    schedule.updated_at,
                ],
            )

    def list_schedules(self, active_only: bool = False) -> list[NotificationSchedule]:
        self.ensure_schema()
        tbl = "public.live_notification_schedules" if self._is_postgres else "notification_schedules"
        where_clause = "WHERE is_active = TRUE" if active_only else ""
        query = f"SELECT schedule_id, report_type, local_time, timezone, active_days, is_active, created_at, updated_at FROM {tbl} {where_clause} ORDER BY local_time ASC"
        if self._is_postgres:
            with self._conn.cursor() as cur:
                cur.execute(query)
                rows = cur.fetchall()
        else:
            rows = self._conn.execute(query).fetchall()

        schedules: list[NotificationSchedule] = []
        for r in rows:
            days = json.loads(r[4]) if isinstance(r[4], str) else (r[4] or [0, 1, 2, 3, 4])
            schedules.append(
                NotificationSchedule(
                    schedule_id=r[0],
                    report_type=ReportType(r[1]),
                    local_time=r[2],
                    timezone=r[3],
                    active_days=tuple(days),
                    is_active=bool(r[5]),
                    created_at=r[6] if isinstance(r[6], datetime) else datetime.fromisoformat(str(r[6])),
                    updated_at=r[7] if isinstance(r[7], datetime) else datetime.fromisoformat(str(r[7])),
                )
            )
        return schedules

    # =========================================================================
    # Alert Rules CRUD
    # =========================================================================

    def create_or_update_rule(self, rule: AlertRule) -> None:
        self.ensure_schema()
        params_json = json.dumps(rule.parameters)
        if self._is_postgres:
            with self._conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO public.live_alert_rules (
                        rule_id, name, indicator, operator, threshold, rearm_threshold,
                        severity, cooldown_minutes, max_staleness_hours, channel, is_active,
                        is_armed, last_triggered_at, last_evaluated_at, parameters
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                    ON CONFLICT (rule_id) DO UPDATE SET
                        name = EXCLUDED.name,
                        indicator = EXCLUDED.indicator,
                        operator = EXCLUDED.operator,
                        threshold = EXCLUDED.threshold,
                        rearm_threshold = EXCLUDED.rearm_threshold,
                        severity = EXCLUDED.severity,
                        cooldown_minutes = EXCLUDED.cooldown_minutes,
                        max_staleness_hours = EXCLUDED.max_staleness_hours,
                        channel = EXCLUDED.channel,
                        is_active = EXCLUDED.is_active,
                        is_armed = EXCLUDED.is_armed,
                        last_triggered_at = EXCLUDED.last_triggered_at,
                        last_evaluated_at = EXCLUDED.last_evaluated_at,
                        parameters = EXCLUDED.parameters
                    """,
                    (
                        rule.rule_id,
                        rule.name,
                        rule.indicator,
                        rule.operator.value,
                        rule.threshold,
                        rule.rearm_threshold,
                        rule.severity.value,
                        rule.cooldown_minutes,
                        rule.max_staleness_hours,
                        rule.channel.value,
                        rule.is_active,
                        rule.is_armed,
                        rule.last_triggered_at,
                        rule.last_evaluated_at,
                        params_json,
                    ),
                )
            self._conn.commit()
        else:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO alert_rules (
                    rule_id, name, indicator, operator, threshold, rearm_threshold,
                    severity, cooldown_minutes, max_staleness_hours, channel, is_active,
                    is_armed, last_triggered_at, last_evaluated_at, parameters
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    rule.rule_id,
                    rule.name,
                    rule.indicator,
                    rule.operator.value,
                    rule.threshold,
                    rule.rearm_threshold,
                    rule.severity.value,
                    rule.cooldown_minutes,
                    rule.max_staleness_hours,
                    rule.channel.value,
                    rule.is_active,
                    rule.is_armed,
                    rule.last_triggered_at,
                    rule.last_evaluated_at,
                    params_json,
                ],
            )

    def get_rule(self, rule_id: str) -> AlertRule | None:
        self.ensure_schema()
        tbl = "public.live_alert_rules" if self._is_postgres else "alert_rules"
        query = (
            f"SELECT rule_id, name, indicator, operator, threshold, rearm_threshold, "
            f"severity, cooldown_minutes, max_staleness_hours, channel, is_active, is_armed, "
            f"last_triggered_at, last_evaluated_at, parameters FROM {tbl} WHERE rule_id = {'%s' if self._is_postgres else '?'}"
        )
        if self._is_postgres:
            with self._conn.cursor() as cur:
                cur.execute(query, (rule_id,))
                r = cur.fetchone()
        else:
            r = self._conn.execute(query, [rule_id]).fetchone()

        if not r:
            return None

        params = json.loads(r[14]) if isinstance(r[14], str) else (r[14] or {})
        return AlertRule(
            rule_id=r[0],
            name=r[1],
            indicator=r[2],
            operator=AlertOperator(r[3]),
            threshold=float(r[4]),
            rearm_threshold=float(r[5]) if r[5] is not None else None,
            severity=AlertSeverity(r[6]),
            cooldown_minutes=int(r[7]),
            max_staleness_hours=float(r[8]),
            channel=AlertChannel(r[9]),
            is_active=bool(r[10]),
            is_armed=bool(r[11]),
            last_triggered_at=r[12] if isinstance(r[12], datetime) or r[12] is None else datetime.fromisoformat(str(r[12])),
            last_evaluated_at=r[13] if isinstance(r[13], datetime) or r[13] is None else datetime.fromisoformat(str(r[13])),
            parameters=params,
        )

    def list_rules(self, active_only: bool = False) -> list[AlertRule]:
        self.ensure_schema()
        tbl = "public.live_alert_rules" if self._is_postgres else "alert_rules"
        where_clause = "WHERE is_active = TRUE" if active_only else ""
        query = (
            f"SELECT rule_id, name, indicator, operator, threshold, rearm_threshold, "
            f"severity, cooldown_minutes, max_staleness_hours, channel, is_active, is_armed, "
            f"last_triggered_at, last_evaluated_at, parameters FROM {tbl} {where_clause} ORDER BY indicator ASC, name ASC"
        )
        if self._is_postgres:
            with self._conn.cursor() as cur:
                cur.execute(query)
                rows = cur.fetchall()
        else:
            rows = self._conn.execute(query).fetchall()

        rules: list[AlertRule] = []
        for r in rows:
            params = json.loads(r[14]) if isinstance(r[14], str) else (r[14] or {})
            rules.append(
                AlertRule(
                    rule_id=r[0],
                    name=r[1],
                    indicator=r[2],
                    operator=AlertOperator(r[3]),
                    threshold=float(r[4]),
                    rearm_threshold=float(r[5]) if r[5] is not None else None,
                    severity=AlertSeverity(r[6]),
                    cooldown_minutes=int(r[7]),
                    max_staleness_hours=float(r[8]),
                    channel=AlertChannel(r[9]),
                    is_active=bool(r[10]),
                    is_armed=bool(r[11]),
                    last_triggered_at=r[12] if isinstance(r[12], datetime) or r[12] is None else datetime.fromisoformat(str(r[12])),
                    last_evaluated_at=r[13] if isinstance(r[13], datetime) or r[13] is None else datetime.fromisoformat(str(r[13])),
                    parameters=params,
                )
            )
        return rules

    def delete_rule(self, rule_id: str) -> bool:
        self.ensure_schema()
        tbl = "public.live_alert_rules" if self._is_postgres else "alert_rules"
        query = f"DELETE FROM {tbl} WHERE rule_id = {'%s' if self._is_postgres else '?'}"
        if self._is_postgres:
            with self._conn.cursor() as cur:
                cur.execute(query, (rule_id,))
                deleted = cur.rowcount > 0
            self._conn.commit()
            return deleted
        else:
            self._conn.execute(query, [rule_id])
            return True

    def update_rule_state(
        self,
        rule_id: str,
        is_armed: bool,
        last_triggered_at: datetime | None = None,
        last_evaluated_at: datetime | None = None,
    ) -> None:
        self.ensure_schema()
        eval_dt = last_evaluated_at or datetime.now(UTC)
        tbl = "public.live_alert_rules" if self._is_postgres else "alert_rules"
        if self._is_postgres:
            with self._conn.cursor() as cur:
                cur.execute(
                    f"UPDATE {tbl} SET is_armed = %s, last_triggered_at = %s, last_evaluated_at = %s WHERE rule_id = %s",
                    (is_armed, last_triggered_at, eval_dt, rule_id),
                )
            self._conn.commit()
        else:
            self._conn.execute(
                f"UPDATE {tbl} SET is_armed = ?, last_triggered_at = ?, last_evaluated_at = ? WHERE rule_id = ?",
                [is_armed, last_triggered_at, eval_dt, rule_id],
            )

    # =========================================================================
    # Indicator Observations
    # =========================================================================

    def record_observation(self, obs: IndicatorObservation) -> None:
        self.ensure_schema()
        meta_json = json.dumps(obs.metadata)
        if self._is_postgres:
            with self._conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO public.live_indicator_observations (
                        obs_id, indicator, value, observation_date, available_at, captured_at, source, quality_status, metadata
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                    ON CONFLICT (obs_id) DO NOTHING
                    """,
                    (
                        obs.obs_id,
                        obs.indicator,
                        obs.value,
                        obs.observation_date,
                        obs.available_at,
                        obs.captured_at,
                        obs.source,
                        obs.quality_status.value,
                        meta_json,
                    ),
                )
            self._conn.commit()
        else:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO indicator_observations (
                    obs_id, indicator, value, observation_date, available_at, captured_at, source, quality_status, metadata
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    obs.obs_id,
                    obs.indicator,
                    obs.value,
                    obs.observation_date,
                    obs.available_at,
                    obs.captured_at,
                    obs.source,
                    obs.quality_status.value,
                    meta_json,
                ],
            )

    def get_latest_observation(
        self, indicator: str, as_of: str | date | datetime | None = None
    ) -> IndicatorObservation | None:
        self.ensure_schema()
        tbl = "public.live_indicator_observations" if self._is_postgres else "indicator_observations"
        as_of_str = None
        if as_of:
            as_of_str = as_of.strftime("%Y-%m-%d") if isinstance(as_of, (date, datetime)) else str(as_of)[:10]

        if as_of_str:
            query = f"SELECT obs_id, indicator, value, observation_date, available_at, captured_at, source, quality_status, metadata FROM {tbl} WHERE indicator = {'%s' if self._is_postgres else '?'} AND observation_date <= {'%s' if self._is_postgres else '?'} ORDER BY observation_date DESC LIMIT 1"
            params: list[Any] = [indicator, as_of_str]
        else:
            query = f"SELECT obs_id, indicator, value, observation_date, available_at, captured_at, source, quality_status, metadata FROM {tbl} WHERE indicator = {'%s' if self._is_postgres else '?'} ORDER BY observation_date DESC LIMIT 1"
            params = [indicator]

        if self._is_postgres:
            with self._conn.cursor() as cur:
                cur.execute(query, tuple(params))
                r = cur.fetchone()
        else:
            r = self._conn.execute(query, params).fetchone()

        if not r:
            return None

        meta = json.loads(r[8]) if isinstance(r[8], str) else (r[8] or {})
        obs_d = r[3].strftime("%Y-%m-%d") if hasattr(r[3], "strftime") else str(r[3])[:10]
        return IndicatorObservation(
            obs_id=r[0],
            indicator=r[1],
            value=float(r[2]),
            observation_date=obs_d,
            available_at=r[4] if isinstance(r[4], datetime) else datetime.fromisoformat(str(r[4])),
            captured_at=r[5] if isinstance(r[5], datetime) else datetime.fromisoformat(str(r[5])),
            source=r[6],
            quality_status=QualityStatus(r[7]),
            metadata=meta,
        )

    # =========================================================================
    # Alert Events
    # =========================================================================

    def record_alert_event(self, event: AlertEvent) -> None:
        self.ensure_schema()
        ctx_json = json.dumps(event.context)
        if self._is_postgres:
            with self._conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO public.live_alert_events (
                        event_id, rule_id, rule_name, indicator, value, threshold, severity,
                        message, triggered_at, acknowledged_at, is_resolved, context
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                    ON CONFLICT (event_id) DO NOTHING
                    """,
                    (
                        event.event_id,
                        event.rule_id,
                        event.rule_name,
                        event.indicator,
                        event.value,
                        event.threshold,
                        event.severity.value,
                        event.message,
                        event.triggered_at,
                        event.acknowledged_at,
                        event.is_resolved,
                        ctx_json,
                    ),
                )
            self._conn.commit()
        else:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO alert_events (
                    event_id, rule_id, rule_name, indicator, value, threshold, severity,
                    message, triggered_at, acknowledged_at, is_resolved, context
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    event.event_id,
                    event.rule_id,
                    event.rule_name,
                    event.indicator,
                    event.value,
                    event.threshold,
                    event.severity.value,
                    event.message,
                    event.triggered_at,
                    event.acknowledged_at,
                    event.is_resolved,
                    ctx_json,
                ],
            )

    def list_alert_events(
        self, limit: int = 50, unresolved_only: bool = False
    ) -> list[AlertEvent]:
        self.ensure_schema()
        tbl = "public.live_alert_events" if self._is_postgres else "alert_events"
        where_clause = "WHERE is_resolved = FALSE" if unresolved_only else ""
        query = (
            f"SELECT event_id, rule_id, rule_name, indicator, value, threshold, severity, "
            f"message, triggered_at, acknowledged_at, is_resolved, context "
            f"FROM {tbl} {where_clause} ORDER BY triggered_at DESC LIMIT {'%s' if self._is_postgres else '?'}"
        )
        if self._is_postgres:
            with self._conn.cursor() as cur:
                cur.execute(query, (limit,))
                rows = cur.fetchall()
        else:
            rows = self._conn.execute(query, [limit]).fetchall()

        events: list[AlertEvent] = []
        for r in rows:
            ctx = json.loads(r[11]) if isinstance(r[11], str) else (r[11] or {})
            events.append(
                AlertEvent(
                    event_id=r[0],
                    rule_id=r[1],
                    rule_name=r[2],
                    indicator=r[3],
                    value=float(r[4]),
                    threshold=float(r[5]),
                    severity=AlertSeverity(r[6]),
                    message=r[7],
                    triggered_at=r[8] if isinstance(r[8], datetime) else datetime.fromisoformat(str(r[8])),
                    acknowledged_at=r[9] if isinstance(r[9], datetime) or r[9] is None else datetime.fromisoformat(str(r[9])),
                    is_resolved=bool(r[10]),
                    context=ctx,
                )
            )
        return events

    # =========================================================================
    # Notification Deliveries (Outbox & Idempotency)
    # =========================================================================

    def get_delivery_by_idempotency_key(
        self, idempotency_key: str
    ) -> NotificationDelivery | None:
        self.ensure_schema()
        tbl = "public.live_notification_deliveries" if self._is_postgres else "notification_deliveries"
        query = (
            f"SELECT delivery_id, idempotency_key, report_type, subject, content_html, "
            f"content_text, recipients, provider, status, error_message, sent_at, created_at "
            f"FROM {tbl} WHERE idempotency_key = {'%s' if self._is_postgres else '?'}"
        )
        if self._is_postgres:
            with self._conn.cursor() as cur:
                cur.execute(query, (idempotency_key,))
                r = cur.fetchone()
        else:
            r = self._conn.execute(query, [idempotency_key]).fetchone()

        if not r:
            return None

        recips = json.loads(r[6]) if isinstance(r[6], str) else (r[6] or [])
        return NotificationDelivery(
            delivery_id=r[0],
            idempotency_key=r[1],
            report_type=ReportType(r[2]),
            subject=r[3],
            content_html=r[4],
            content_text=r[5],
            recipients=tuple(recips),
            provider=r[7],
            status=DeliveryStatus(r[8]),
            error_message=r[9],
            sent_at=r[10] if isinstance(r[10], datetime) or r[10] is None else datetime.fromisoformat(str(r[10])),
            created_at=r[11] if isinstance(r[11], datetime) else datetime.fromisoformat(str(r[11])),
        )

    get_delivery_by_idempotency = get_delivery_by_idempotency_key

    def create_delivery(self, delivery: NotificationDelivery) -> None:
        self.ensure_schema()
        recips_json = json.dumps(list(delivery.recipients))
        if self._is_postgres:
            with self._conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO public.live_notification_deliveries (
                        delivery_id, idempotency_key, report_type, subject, content_html,
                        content_text, recipients, provider, status, error_message, sent_at, created_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s)
                    ON CONFLICT (idempotency_key) DO NOTHING
                    """,
                    (
                        delivery.delivery_id,
                        delivery.idempotency_key,
                        delivery.report_type.value,
                        delivery.subject,
                        delivery.content_html,
                        delivery.content_text,
                        recips_json,
                        delivery.provider,
                        delivery.status.value,
                        delivery.error_message,
                        delivery.sent_at,
                        delivery.created_at,
                    ),
                )
            self._conn.commit()
        else:
            self._conn.execute(
                """
                INSERT INTO notification_deliveries (
                    delivery_id, idempotency_key, report_type, subject, content_html,
                    content_text, recipients, provider, status, error_message, sent_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (idempotency_key) DO NOTHING
                """,
                [
                    delivery.delivery_id,
                    delivery.idempotency_key,
                    delivery.report_type.value,
                    delivery.subject,
                    delivery.content_html,
                    delivery.content_text,
                    recips_json,
                    delivery.provider,
                    delivery.status.value,
                    delivery.error_message,
                    delivery.sent_at,
                    delivery.created_at,
                ],
            )

    record_delivery = create_delivery

    def update_delivery_status(
        self,
        delivery_id: str,
        status: DeliveryStatus,
        error_message: str | None = None,
        sent_at: datetime | None = None,
    ) -> None:
        self.ensure_schema()
        tbl = "public.live_notification_deliveries" if self._is_postgres else "notification_deliveries"
        if self._is_postgres:
            with self._conn.cursor() as cur:
                cur.execute(
                    f"UPDATE {tbl} SET status = %s, error_message = %s, sent_at = %s WHERE delivery_id = %s",
                    (status.value, error_message, sent_at, delivery_id),
                )
            self._conn.commit()
        else:
            self._conn.execute(
                f"UPDATE {tbl} SET status = ?, error_message = ?, sent_at = ? WHERE delivery_id = ?",
                [status.value, error_message, sent_at, delivery_id],
            )

    def list_deliveries(self, limit: int = 50) -> list[NotificationDelivery]:
        self.ensure_schema()
        tbl = "public.live_notification_deliveries" if self._is_postgres else "notification_deliveries"
        query = (
            f"SELECT delivery_id, idempotency_key, report_type, subject, content_html, "
            f"content_text, recipients, provider, status, error_message, sent_at, created_at "
            f"FROM {tbl} ORDER BY created_at DESC LIMIT {'%s' if self._is_postgres else '?'}"
        )
        if self._is_postgres:
            with self._conn.cursor() as cur:
                cur.execute(query, (limit,))
                rows = cur.fetchall()
        else:
            rows = self._conn.execute(query, [limit]).fetchall()

        deliveries: list[NotificationDelivery] = []
        for r in rows:
            recips = json.loads(r[6]) if isinstance(r[6], str) else (r[6] or [])
            deliveries.append(
                NotificationDelivery(
                    delivery_id=r[0],
                    idempotency_key=r[1],
                    report_type=ReportType(r[2]),
                    subject=r[3],
                    content_html=r[4],
                    content_text=r[5],
                    recipients=tuple(recips),
                    provider=r[7],
                    status=DeliveryStatus(r[8]),
                    error_message=r[9],
                    sent_at=r[10] if isinstance(r[10], datetime) or r[10] is None else datetime.fromisoformat(str(r[10])),
                    created_at=r[11] if isinstance(r[11], datetime) else datetime.fromisoformat(str(r[11])),
                )
            )
        return deliveries
