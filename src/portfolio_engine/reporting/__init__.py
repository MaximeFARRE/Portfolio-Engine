"""Reporting, automated tearsheet generation, and portfolio monitoring."""

try:
    from portfolio_engine.reporting.formats import (
        tearsheet_to_html,
        tearsheet_to_json,
        tearsheet_to_markdown,
    )
except (ImportError, ModuleNotFoundError):
    pass

try:
    from portfolio_engine.reporting.monitoring import (
        AlertSeverity,
        AllocationDrift,
        MonitoringAlert,
        RiskLimits,
        check_allocation_drift,
        check_portfolio_health,
    )
except (ImportError, ModuleNotFoundError):
    pass

try:
    from portfolio_engine.reporting.tearsheet import (
        BenchmarkComparisonSummary,
        PerformanceSummary,
        PortfolioTearsheet,
        TailRiskSummary,
        generate_tearsheet,
    )
except (ImportError, ModuleNotFoundError):
    pass

__all__ = [
    "AlertSeverity",
    "AllocationDrift",
    "BenchmarkComparisonSummary",
    "check_allocation_drift",
    "check_portfolio_health",
    "generate_tearsheet",
    "MonitoringAlert",
    "PerformanceSummary",
    "PortfolioTearsheet",
    "RiskLimits",
    "TailRiskSummary",
    "tearsheet_to_html",
    "tearsheet_to_json",
    "tearsheet_to_markdown",
]
