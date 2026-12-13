"""Terminal financial & macro analysis domain (Overview, Markets, Economics)."""

from portfolio_engine.terminal.prospective import (
    evaluate_prospective_ledger,
    record_prospective_decision,
    verify_prospective_ledger,
)
from portfolio_engine.terminal.registry import get_catalog, get_indicator_detail, get_view
from portfolio_engine.terminal.sector_rotation import (
    build_sector_rotation_panels,
    compute_sector_rotation,
)

__all__ = [
    "build_sector_rotation_panels",
    "compute_sector_rotation",
    "evaluate_prospective_ledger",
    "get_catalog",
    "get_indicator_detail",
    "get_view",
    "record_prospective_decision",
    "verify_prospective_ledger",
]
