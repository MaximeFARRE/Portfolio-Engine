-- Migration: Notifications, Scheduled Briefings, and Market Alerting Engine
-- Implements audit-grade recipients, schedules, alert rules, indicator snapshots,
-- alert event histories, and delivery outbox with strict privacy RLS.

-- 1. Recipients (Private emails - No public read access)
CREATE TABLE IF NOT EXISTS public.live_notification_recipients (
    recipient_id VARCHAR(64) PRIMARY KEY,
    email VARCHAR(255) NOT NULL UNIQUE,
    name VARCHAR(255),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    preferences JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    verified_at TIMESTAMPTZ
);

ALTER TABLE public.live_notification_recipients ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Authenticated read notification_recipients"
ON public.live_notification_recipients FOR SELECT TO authenticated USING (true);

CREATE POLICY "Authenticated write notification_recipients"
ON public.live_notification_recipients FOR ALL TO authenticated USING (true) WITH CHECK (true);

-- 2. Notification Schedules (06:00 Morning Briefing, 22:15 EOD Recap)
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

ALTER TABLE public.live_notification_schedules ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Public read notification_schedules"
ON public.live_notification_schedules FOR SELECT USING (true);

CREATE POLICY "Authenticated write notification_schedules"
ON public.live_notification_schedules FOR ALL TO authenticated USING (true) WITH CHECK (true);

-- 3. Alert Rules Catalogue & Configurations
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

ALTER TABLE public.live_alert_rules ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Public read alert_rules"
ON public.live_alert_rules FOR SELECT USING (true);

CREATE POLICY "Authenticated write alert_rules"
ON public.live_alert_rules FOR ALL TO authenticated USING (true) WITH CHECK (true);

-- 4. Indicator Observations (Point-in-Time snapshots)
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

CREATE INDEX IF NOT EXISTS idx_live_indicator_obs_lookup 
ON public.live_indicator_observations(indicator, observation_date DESC);

ALTER TABLE public.live_indicator_observations ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Public read indicator_observations"
ON public.live_indicator_observations FOR SELECT USING (true);

CREATE POLICY "Authenticated write indicator_observations"
ON public.live_indicator_observations FOR ALL TO authenticated USING (true) WITH CHECK (true);

-- 5. Alert Events History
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

CREATE INDEX IF NOT EXISTS idx_live_alert_events_time 
ON public.live_alert_events(triggered_at DESC);

ALTER TABLE public.live_alert_events ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Public read alert_events"
ON public.live_alert_events FOR SELECT USING (true);

CREATE POLICY "Authenticated write alert_events"
ON public.live_alert_events FOR ALL TO authenticated USING (true) WITH CHECK (true);

-- 6. Notification Deliveries Outbox & Idempotency Audit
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

ALTER TABLE public.live_notification_deliveries ENABLE ROW LEVEL SECURITY;

-- Deliveries are private (contain user emails) - only authenticated access
CREATE POLICY "Authenticated read notification_deliveries"
ON public.live_notification_deliveries FOR SELECT TO authenticated USING (true);

CREATE POLICY "Authenticated write notification_deliveries"
ON public.live_notification_deliveries FOR ALL TO authenticated USING (true) WITH CHECK (true);
