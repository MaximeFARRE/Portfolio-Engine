"""Tests for MCP notification, surveillance, and alerting tools.

Validates that all alert rules, thresholds, hysteresis boundaries, recipients, schedules,
and test notifications are fully configurable and executable via MCP tools.
"""

from __future__ import annotations

import pytest
from mcp.types import CallToolResult

from portfolio_engine.data.store import DataStore
from portfolio_engine.mcp.permissions import McpRole
from portfolio_engine.mcp.server import create_mcp_server


@pytest.mark.anyio
async def test_mcp_notification_tools_lifecycle():
    store = DataStore(":memory:")
    server = create_mcp_server(role=McpRole.ADMIN, store=store)

    # 1. Verify tools are discoverable
    tools = await server.list_tools()
    tool_names = {t.name for t in tools}
    assert "list_alert_rules" in tool_names
    assert "create_or_update_alert_rule" in tool_names
    assert "delete_alert_rule" in tool_names
    assert "seed_default_alert_rules" in tool_names
    assert "list_notification_recipients" in tool_names
    assert "add_or_update_recipient" in tool_names
    assert "delete_notification_recipient" in tool_names
    assert "list_notification_schedules" in tool_names
    assert "configure_notification_schedule" in tool_names
    assert "evaluate_alert_rules" in tool_names
    assert "dispatch_scheduled_notifications" in tool_names
    assert "send_test_notification" in tool_names
    assert "list_alert_events" in tool_names
    assert "list_notification_deliveries" in tool_names

    # 2. Seed default institutional rules
    res_seed = await server.call_tool("seed_default_alert_rules", {})
    assert isinstance(res_seed, CallToolResult)
    content = res_seed.structured_content
    assert content["status"] == "SUCCESS"
    assert len(content["rules"]) >= 8

    # 3. List rules
    res_list = await server.call_tool("list_alert_rules", {"active_only": False})
    rules_data = res_list.structured_content
    assert rules_data["status"] == "SUCCESS"
    assert rules_data["count"] >= 8

    # 4. Create custom rule with hysteresis
    res_create = await server.call_tool(
        "create_or_update_alert_rule",
        {
            "rule_id": "rule_vix_extreme_40",
            "name": "VIX Krach Boursier (> 40)",
            "indicator": "vix",
            "operator": "cross_above",
            "threshold": 40.0,
            "rearm_threshold": 32.0,
            "severity": "critical",
            "cooldown_minutes": 360,
            "max_staleness_hours": 24.0,
            "channel": "both",
            "is_active": True,
        },
    )
    assert res_create.structured_content["status"] == "SUCCESS"
    assert res_create.structured_content["rule"]["threshold"] == 40.0
    assert res_create.structured_content["rule"]["rearm_threshold"] == 32.0

    # 5. Delete custom rule
    res_del = await server.call_tool("delete_alert_rule", {"rule_id": "rule_vix_extreme_40"})
    assert res_del.structured_content["status"] == "SUCCESS"
    assert res_del.structured_content["deleted"] is True

    # 6. Add notification recipient
    res_rec = await server.call_tool(
        "add_or_update_recipient",
        {
            "recipient_id": "rec_admin_1",
            "email": "chief-risk-officer@fund.com",
            "name": "Chief Risk Officer",
            "is_active": True,
            "preferences": {"reports": ["morning_briefing", "evening_eod"]},
        },
    )
    assert res_rec.structured_content["status"] == "SUCCESS"
    assert res_rec.structured_content["recipient"]["email"] == "chief-risk-officer@fund.com"

    # 7. List recipients
    res_recs = await server.call_tool("list_notification_recipients", {"active_only": True})
    assert res_recs.structured_content["count"] == 1

    # 8. Configure schedule
    res_sched = await server.call_tool(
        "configure_notification_schedule",
        {
            "schedule_id": "sched_eod_paris",
            "report_type": "evening_eod",
            "local_time": "22:15",
            "timezone": "Europe/Paris",
            "active_days": [0, 1, 2, 3, 4],
            "is_active": True,
        },
    )
    assert res_sched.structured_content["status"] == "SUCCESS"
    assert res_sched.structured_content["schedule"]["local_time"] == "22:15"

    # 9. Evaluate rules
    res_eval = await server.call_tool("evaluate_alert_rules", {})
    assert res_eval.structured_content["status"] == "SUCCESS"

    # 10. Send test notification email (uses mock provider)
    res_test = await server.call_tool(
        "send_test_notification",
        {
            "target_email": "chief-risk-officer@fund.com",
            "report_type": "morning_briefing",
        },
    )
    assert res_test.structured_content["status"] == "SUCCESS"
    assert "delivery" in res_test.structured_content

    # 11. List deliveries audit outbox
    res_delivs = await server.call_tool("list_notification_deliveries", {"limit": 10})
    assert res_delivs.structured_content["status"] == "SUCCESS"
    assert res_delivs.structured_content["count"] >= 1
