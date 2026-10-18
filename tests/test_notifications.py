"""Unit and integration tests for Portfolio Engine notification and alerting subsystem.

Validates:
1. Quant correctness: Time-Weighted Return (TWR) neutralises external cash flows.
2. Alert rules surveillance: Hysteresis re-arming and minimal cooldowns.
3. Data quality: Stale or missing data emits DATA_QUALITY warning, never a false financial trigger.
4. Idempotency: Outbox prevents duplicate dispatches on the same scheduled slot.
5. Multi-provider delivery: ConsoleMock records outgoing messages correctly.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from portfolio_engine.data.types import MacroPoint
from portfolio_engine.notifications.dispatcher import (
    collect_latest_indicator_observations,
    dispatch_scheduled_notifications,
    is_schedule_due,
    send_test_notification,
)
from portfolio_engine.notifications.email_provider import ConsoleMockEmailProvider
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
from portfolio_engine.portfolio.mandate import UcitsMode
from portfolio_engine.portfolio.managed import (
    MandateRules,
    adjust_fund_cash,
    create_managed_portfolio,
    record_daily_nav_fixing,
)
from portfolio_engine.portfolio.storage import DuckDBPortfolioStore


@pytest.fixture
def memory_notification_store() -> NotificationStore:
    """Provide an in-memory DuckDB notification store."""
    return NotificationStore(db_path=":memory:")


@pytest.fixture
def memory_portfolio_storage() -> DuckDBPortfolioStore:
    """Provide an in-memory DuckDB portfolio storage."""
    from portfolio_engine.data.store import DataStore

    return DuckDBPortfolioStore(DataStore(":memory:"))


# ==============================================================================
# 1. STORAGE CRUD & PERSISTENCE TESTS
# ==============================================================================

def test_notification_store_crud(memory_notification_store: NotificationStore):
    store = memory_notification_store

    # 1. Recipient CRUD
    rec = NotificationRecipient(
        recipient_id="rec_quant_1",
        email="quant@example.com",
        name="Quant Officer",
        is_active=True,
        preferences={"reports": ["morning_briefing", "evening_eod"]},
    )
    store.create_or_update_recipient(rec)
    fetched_recs = store.list_recipients()
    assert len(fetched_recs) == 1
    assert fetched_recs[0].email == "quant@example.com"
    assert fetched_recs[0].name == "Quant Officer"

    # Delete recipient
    assert store.delete_recipient("rec_quant_1") is True
    assert len(store.list_recipients()) == 0

    # 2. Rule CRUD
    rule = AlertRule(
        rule_id="custom_vix_rule",
        name="Custom VIX Alert",
        indicator="vix",
        operator=AlertOperator.CROSS_ABOVE,
        threshold=25.0,
        rearm_threshold=22.0,
        severity=AlertSeverity.WARNING,
        cooldown_minutes=1440,
    )
    store.create_or_update_rule(rule)
    fetched_rules = store.list_rules()
    assert len(fetched_rules) == 1
    assert fetched_rules[0].rule_id == "custom_vix_rule"
    assert fetched_rules[0].is_armed is True

    # Update rule state
    now_utc = datetime.now(UTC)
    store.update_rule_state("custom_vix_rule", is_armed=False, last_triggered_at=now_utc)
    updated = store.get_rule("custom_vix_rule")
    assert updated is not None
    assert updated.is_armed is False

    # 3. Schedule CRUD
    sched = NotificationSchedule(
        schedule_id="morning_sched",
        report_type=ReportType.MORNING_BRIEFING,
        local_time="06:00",
        timezone="Europe/Paris",
        active_days=(0, 1, 2, 3, 4),
        is_active=True,
    )
    store.create_or_update_schedule(sched)
    fetched_scheds = store.list_schedules()
    assert len(fetched_scheds) == 1
    assert fetched_scheds[0].schedule_id == "morning_sched"


# ==============================================================================
# 2. SURVEILLANCE & HYSTERESIS RULES TESTS
# ==============================================================================

def test_rules_engine_hysteresis_and_cooldown():
    rule = AlertRule(
        rule_id="test_vix_25",
        name="VIX Test 25",
        indicator="vix",
        operator=AlertOperator.CROSS_ABOVE,
        threshold=25.0,
        rearm_threshold=22.0,
        severity=AlertSeverity.WARNING,
        cooldown_minutes=60,
        is_armed=True,
    )
    t0 = datetime(2026, 10, 17, 10, 0, 0, tzinfo=UTC)

    # 1. Observation below threshold: no trigger, remains armed
    obs1 = IndicatorObservation(
        obs_id="obs_1",
        indicator="vix",
        value=21.5,
        observation_date="2026-10-17",
        available_at=t0,
        captured_at=t0,
        source="TEST",
        quality_status=QualityStatus.OK,
    )
    evt1, armed1 = evaluate_single_rule(rule, obs1, now=t0)
    assert evt1 is None
    assert armed1 is True

    # 2. Observation crosses 25.0: triggers event and disarms
    obs2 = IndicatorObservation(
        obs_id="obs_2",
        indicator="vix",
        value=26.2,
        observation_date="2026-10-17",
        available_at=t0,
        captured_at=t0,
        source="TEST",
        quality_status=QualityStatus.OK,
    )
    evt2, armed2 = evaluate_single_rule(rule, obs2, now=t0)
    assert evt2 is not None
    assert evt2.value == 26.2
    assert armed2 is False  # Disarmed

    # 3. Subsequent observation at 24.0 (above rearm 22.0): remains disarmed, no trigger
    rule_disarmed = AlertRule(
        rule_id="test_vix_25",
        name="VIX Test 25",
        indicator="vix",
        operator=AlertOperator.CROSS_ABOVE,
        threshold=25.0,
        rearm_threshold=22.0,
        severity=AlertSeverity.WARNING,
        cooldown_minutes=60,
        is_armed=False,
        last_triggered_at=t0,
    )
    obs3 = IndicatorObservation(
        obs_id="obs_3",
        indicator="vix",
        value=24.0,
        observation_date="2026-10-17",
        available_at=t0 + timedelta(minutes=10),
        captured_at=t0 + timedelta(minutes=10),
        source="TEST",
        quality_status=QualityStatus.OK,
    )
    evt3, armed3 = evaluate_single_rule(rule_disarmed, obs3, now=t0 + timedelta(minutes=10))
    assert evt3 is None
    assert armed3 is False  # Still disarmed

    # 4. Observation falls to 20.5 (below rearm 22.0): re-arms!
    obs4 = IndicatorObservation(
        obs_id="obs_4",
        indicator="vix",
        value=20.5,
        observation_date="2026-10-17",
        available_at=t0 + timedelta(minutes=30),
        captured_at=t0 + timedelta(minutes=30),
        source="TEST",
        quality_status=QualityStatus.OK,
    )
    evt4, armed4 = evaluate_single_rule(rule_disarmed, obs4, now=t0 + timedelta(minutes=30))
    assert evt4 is None
    assert armed4 is True  # Re-armed!


def test_stale_or_missing_data_quality_warning():
    rule = AlertRule(
        rule_id="rule_critical_vix",
        name="VIX Critical",
        indicator="vix",
        operator=AlertOperator.CROSS_ABOVE,
        threshold=30.0,
        rearm_threshold=26.0,
        severity=AlertSeverity.CRITICAL,
        is_armed=True,
    )
    t0 = datetime(2026, 10, 17, 10, 0, 0, tzinfo=UTC)
    # Stale observation
    obs_stale = IndicatorObservation(
        obs_id="obs_stale_1",
        indicator="vix",
        value=35.0,  # Value is high, but observation is STALE
        observation_date="2026-10-10",
        available_at=t0,
        captured_at=t0,
        source="TEST",
        quality_status=QualityStatus.STALE,
    )
    evt, armed = evaluate_single_rule(rule, obs_stale, now=t0)
    assert evt is not None
    assert "[QUALITÉ DONNÉES]" in evt.rule_name
    assert evt.severity == AlertSeverity.WARNING
    # Rule should remain armed because it was NOT a valid financial trigger
    assert armed is True


# ==============================================================================
# 3. QUANT CORRECTNESS: TIME-WEIGHTED RETURN (TWR) FLOW NEUTRALITY
# ==============================================================================

def test_twr_flow_neutrality(memory_portfolio_storage: DuckDBPortfolioStore):
    storage = memory_portfolio_storage

    # Create portfolio with 100,000 EUR
    port = create_managed_portfolio(
        storage,
        name="Mandat TWR Test",
        strategy_type="passive",
        base_currency="EUR",
        initial_cash=100000.0,
        target_weights={"SPY": 0.6, "AGG": 0.4},
        benchmark="SPY",
        mandate_rules=MandateRules(ucits_mode=UcitsMode.DISABLED, min_cash_pct=0.0, max_cash_pct=1.0),
        execute_initial_allocation=False,
    )
    p_id = port.portfolio_id

    # Record baseline fixing yesterday
    now = datetime.now(UTC)
    t_base = now - timedelta(days=1)
    storage.record_nav(p_id, t_base, nav=100000.0, cash=100000.0, invested_value=0.0, daily_return=0.0)

    # Today, an external cash deposit of 50,000 EUR is made
    # (Portfolio NAV becomes 150,000, but pure asset returns were 0.0%)
    adjust_fund_cash(
        storage,
        portfolio_id=p_id,
        amount=50000.0,
        rationale="Apport de capital externe par le client investisseur",
    )

    # Compute TWR as of now
    metrics = compute_portfolio_twr_performance(storage, p_id)
    assert metrics.current_nav == 150000.0
    # Day TWR must be exactly 0.0%, NOT +50.0% !
    assert abs(metrics.day_twr) < 1e-4, f"Expected 0.0% TWR, got {metrics.day_twr * 100:.2f}%"


# ==============================================================================
# 4. REPORT GENERATION & DISPATCH IDEMPOTENCY
# ==============================================================================

def test_morning_and_evening_report_generators(memory_portfolio_storage: DuckDBPortfolioStore):
    storage = memory_portfolio_storage
    create_managed_portfolio(
        storage,
        name="Fonds Actions Alpha",
        strategy_type="passive",
        base_currency="EUR",
        initial_cash=250000.0,
        target_weights={"SPY": 0.5, "QQQ": 0.5},
        benchmark="SPY",
        mandate_rules=MandateRules(ucits_mode=UcitsMode.DISABLED, min_cash_pct=0.0, max_cash_pct=1.0),
        execute_initial_allocation=False,
    )

    t0 = datetime.now(UTC)
    obs = {
        "vix": IndicatorObservation("obs_vix", "vix", 20.5, "2026-10-17", t0, t0, "FRED", QualityStatus.OK),
        "fear_and_greed": IndicatorObservation("obs_fg", "fear_and_greed", 60.0, "2026-10-17", t0, t0, "CNN", QualityStatus.OK),
    }

    # Morning briefing
    m_subj, m_html, m_text = generate_morning_briefing(obs, store=storage)
    assert "Briefing Matin" in m_subj
    assert "20.50" in m_html
    assert "Time-Weighted Return" in m_html
    assert "VIX: 20.50" in m_text
    assert "Clôtures Mondiales &amp; Benchmarks Clés" in m_html or "Clôtures Mondiales & Benchmarks Clés" in m_html
    assert "Publications Économiques" in m_html
    assert "BENCHMARKS MONDIAUX" in m_text
    assert "CALENDRIER ÉCONOMIQUE" in m_text

    # Evening EOD recap
    e_subj, e_html, e_text = generate_evening_eod_recap(storage)
    assert "Rapport de Clôture EOD" in e_subj
    assert "Fonds Actions Alpha" in e_html
    assert "Encours Total (AUM)" in e_html
    assert "AUM GLOBAL:" in e_text
    assert "PERFORMANCES DES PORTEFEUILLES" in e_text


def test_missing_market_observations_are_not_fabricated(
    memory_portfolio_storage: DuckDBPortfolioStore,
):
    observations = collect_latest_indicator_observations(memory_portfolio_storage)

    for indicator in (
        "vix",
        "fear_and_greed",
        "yield_curve_10y2y",
        "hy_spread",
        "sahm_rule",
    ):
        assert observations[indicator].quality_status == QualityStatus.MISSING

    _, html, text = generate_morning_briefing(
        observations, store=memory_portfolio_storage
    )
    assert "Données indisponibles" in html
    assert "VIX: N/A" in text


def test_collected_macro_keys_match_default_alert_rules(
    memory_portfolio_storage: DuckDBPortfolioStore,
):
    memory_portfolio_storage._store.insert_macro_series(
        [
            MacroPoint(
                series_id="T10Y2Y",
                observation_date=date(2026, 10, 16),
                publication_date=datetime(2026, 10, 16, tzinfo=UTC),
                value=-0.25,
            ),
            MacroPoint(
                series_id="BAMLH0A0HYM2",
                observation_date=date(2026, 10, 16),
                publication_date=datetime(2026, 10, 16, tzinfo=UTC),
                value=5.5,
            ),
        ]
    )

    observations = collect_latest_indicator_observations(memory_portfolio_storage)

    assert observations["yield_curve_10y2y"].value == pytest.approx(-0.25)
    assert observations["hy_spread"].value == pytest.approx(5.5)
    rule_indicators = {item["indicator"] for item in DEFAULT_ALERT_RULES}
    assert {"yield_curve_10y2y", "hy_spread"} <= rule_indicators


def test_dispatcher_schedule_idempotency(
    memory_portfolio_storage: DuckDBPortfolioStore,
    memory_notification_store: NotificationStore,
):
    storage = memory_portfolio_storage
    n_store = memory_notification_store
    mock_email = ConsoleMockEmailProvider()

    # Seed recipient
    n_store.create_or_update_recipient(
        NotificationRecipient(
            recipient_id="rec_mgr_1",
            email="manager@portfolio.io",
            name="Portfolio Manager",
            is_active=True,
            preferences={"reports": ["morning_briefing", "evening_eod"]},
        )
    )

    # Seed schedule
    n_store.create_or_update_schedule(
        NotificationSchedule(
            schedule_id="sched_eod_recap",
            report_type=ReportType.EVENING_EOD,
            local_time="22:15",
            timezone="Europe/Paris",
            active_days=(0, 1, 2, 3, 4, 5, 6),
            is_active=True,
        )
    )

    now_dispatch = datetime(2026, 10, 17, 20, 15, 0, tzinfo=UTC)  # 22:15 Paris (UTC+2)

    # 1. First dispatch run: succeeds and creates 1 delivery record
    deliveries_1 = dispatch_scheduled_notifications(
        store=storage,
        notification_store=n_store,
        email_provider=mock_email,
        now=now_dispatch,
        force_schedule_id="sched_eod_recap",
    )
    assert len(deliveries_1) == 1
    assert deliveries_1[0].status == DeliveryStatus.SENT
    assert len(mock_email.sent_emails) == 1

    # 2. Second dispatch run for the same slot (simulate cron retry): must skip due to idempotency!
    deliveries_2 = dispatch_scheduled_notifications(
        store=storage,
        notification_store=n_store,
        email_provider=mock_email,
        now=now_dispatch,
        force_schedule_id=None,  # Standard cron invocation
    )
    assert len(deliveries_2) == 0
    # No new email sent
    assert len(mock_email.sent_emails) == 1


def test_send_test_notification(
    memory_portfolio_storage: DuckDBPortfolioStore,
    memory_notification_store: NotificationStore,
):
    mock_email = ConsoleMockEmailProvider()
    deliv = send_test_notification(
        store=memory_portfolio_storage,
        notification_store=memory_notification_store,
        target_email="test@domain.com",
        report_type=ReportType.MORNING_BRIEFING,
        email_provider=mock_email,
    )
    assert deliv.status == DeliveryStatus.SENT
    assert len(mock_email.sent_emails) == 1
    assert "[TEST]" in deliv.subject


# ==============================================================================
# 6. RESEND EMAIL PROVIDER UNIT TESTS
# ==============================================================================

def test_resend_email_provider_success():
    from unittest.mock import MagicMock, patch
    from portfolio_engine.notifications.email_provider import ResendEmailProvider

    provider = ResendEmailProvider(api_key="re_test_key_123", from_email="Acme <onboarding@resend.dev>")
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"id": "resend_msg_abc123"}

    with patch("httpx.Client.post", return_value=mock_resp) as mock_post:
        result = provider.send_email(
            to=["investor@fonds.fr"],
            subject="Test Subject",
            html_content="<p>Test</p>",
            text_content="Test",
        )
        assert result["success"] is True
        assert result["provider"] == "resend"
        assert result["provider_message_id"] == "resend_msg_abc123"
        assert result["error"] is None

        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        assert kwargs["json"]["from"] == "Acme <onboarding@resend.dev>"
        assert kwargs["json"]["to"] == ["investor@fonds.fr"]
        assert kwargs["headers"]["Authorization"] == "Bearer re_test_key_123"


def test_resend_email_provider_api_error():
    from unittest.mock import MagicMock, patch
    from portfolio_engine.notifications.email_provider import ResendEmailProvider

    provider = ResendEmailProvider(api_key="re_invalid_key")
    mock_resp = MagicMock()
    mock_resp.status_code = 403
    mock_resp.text = '{"name": "validation_error", "message": "Domain not verified"}'

    with patch("httpx.Client.post", return_value=mock_resp):
        result = provider.send_email(
            to=["investor@fonds.fr"],
            subject="Test Subject",
            html_content="<p>Test</p>",
        )
        assert result["success"] is False
        assert result["provider"] == "resend"
        assert "HTTP 403" in result["error"]


def test_resend_email_provider_network_error():
    from unittest.mock import patch
    import httpx
    from portfolio_engine.notifications.email_provider import ResendEmailProvider

    provider = ResendEmailProvider(api_key="re_valid_key")
    with patch("httpx.Client.post", side_effect=httpx.ConnectError("Connection refused")):
        result = provider.send_email(
            to=["investor@fonds.fr"],
            subject="Test",
            html_content="<p>Test</p>",
        )
        assert result["success"] is False
        assert "Network error" in result["error"]


def test_resend_email_provider_missing_key():
    from portfolio_engine.notifications.email_provider import ResendEmailProvider

    provider = ResendEmailProvider(api_key="")
    result = provider.send_email(
        to=["investor@fonds.fr"],
        subject="Test",
        html_content="<p>Test</p>",
    )
    assert result["success"] is False
    assert "RESEND_API_KEY is not configured" in result["error"]


def test_get_default_email_provider_selection(monkeypatch):
    from portfolio_engine.notifications.email_provider import (
        ConsoleMockEmailProvider,
        ResendEmailProvider,
        get_default_email_provider,
    )

    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    p_mock = get_default_email_provider()
    assert isinstance(p_mock, ConsoleMockEmailProvider)

    monkeypatch.setenv("RESEND_API_KEY", "re_12345")
    p_resend = get_default_email_provider()
    assert isinstance(p_resend, ResendEmailProvider)
    assert p_resend.api_key == "re_12345"
