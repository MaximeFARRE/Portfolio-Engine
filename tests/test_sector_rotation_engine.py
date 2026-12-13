"""Independent tests for Lot 12: Production GICS Sector Rotation Engine, Terminal View, API, CLI & Live Rules."""

from __future__ import annotations

import json
import math
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import numpy as np
import pytest

from portfolio_engine.api import create_app
from portfolio_engine.cli import main as cli_main
from portfolio_engine.live import (
    CreatePortfolioRequest,
    LiveStore,
    get_portfolio_signals,
    list_signal_rules,
)
from portfolio_engine.live.contracts import HoldingTarget
from portfolio_engine.terminal import get_view
from portfolio_engine.terminal.contracts import SectorRotationResponse
from portfolio_engine.terminal.sector_rotation import (
    DANGER_THRESHOLD,
    _apply_unbounded_weighting,
    compute_sector_rotation,
)


def test_unbounded_weighting_allows_100pct_concentration_and_handles_fallback() -> None:
    """Verify zero artificial caps/floors: 1 survivor -> 100% weight; 0 survivors -> clean fallback to base."""
    base = np.array([0.30, 0.20, 0.50], dtype=float)

    # Only index 2 survives -> must receive 100% (no artificial concentration cap!)
    danger_one = np.array([-1.2, -0.8, 0.4], dtype=float)
    attract = np.array([0.0, 0.0, 1.5], dtype=float)
    w_dual, fb_dual = _apply_unbounded_weighting(base, danger_one, attract, "dual")
    assert fb_dual is False
    assert math.isclose(float(w_dual[2]), 1.0, abs_tol=1e-12)
    assert math.isclose(float(w_dual[0]), 0.0, abs_tol=1e-12)
    assert math.isclose(float(w_dual[1]), 0.0, abs_tol=1e-12)

    # All excluded -> graceful fallback to base weights
    danger_all = np.array([-1.5, -1.0, -0.6], dtype=float)
    for method in ("dual", "conditional"):
        w_fb, fb = _apply_unbounded_weighting(base, danger_all, attract, method)  # type: ignore[arg-type]
        assert fb is True
        assert np.allclose(w_fb, base)


@pytest.mark.parametrize("region", ["US", "EU"])
@pytest.mark.parametrize("method", ["dual", "conditional", "bottom3"])
@pytest.mark.parametrize("base", ["capw", "ew"])
def test_compute_sector_rotation_simplex_and_invariants(region: str, method: str, base: str) -> None:
    """All validated combinations respect w >= 0, sum(w) == 100%, 11 GICS sectors, and deterministic hash."""
    res = compute_sector_rotation(region, method=method, base=base)  # type: ignore[arg-type]
    assert isinstance(res, SectorRotationResponse)
    assert len(res.rows) == 11
    assert res.summary.n_sectors == 11
    assert res.summary.n_held + res.summary.n_excluded == 11

    total_target = round(sum(r.target_weight_pct for r in res.rows), 2)
    total_base = round(sum(r.base_weight_pct for r in res.rows), 2)
    assert total_target == 100.0
    assert total_base == 100.0
    assert all(r.target_weight_pct >= 0.0 for r in res.rows)
    assert all(-100.0 <= r.danger_score <= 100.0 for r in res.rows)
    assert all(-100.0 <= r.attractiveness_score <= 100.0 for r in res.rows)

    if method == "bottom3":
        assert res.summary.n_excluded == 3
    else:
        expected_excl = sum(1 for r in res.rows if r.danger_z <= DANGER_THRESHOLD)
        if expected_excl < 11:
            assert res.summary.n_excluded == expected_excl
        else:
            assert res.summary.fallback_triggered is True

    # Deterministic SHA-256 fingerprint
    res_again = compute_sector_rotation(region, method=method, base=base)  # type: ignore[arg-type]
    assert res.summary.data_hash == res_again.summary.data_hash
    assert len(res.summary.data_hash) == 64


def test_transatlantic_symmetry_and_strict_as_of_causality() -> None:
    """On a fixed historical cutoff, US mom == EU intl, EU mom == US intl, and cutoff <= as_of."""
    us = compute_sector_rotation("US", method="dual", base="ew", as_of="2025-12-31")
    eu = compute_sector_rotation("EU", method="dual", base="ew", as_of="2025-12-31")

    assert us.summary.as_of_cutoff <= "2025-12-31"
    assert eu.summary.as_of_cutoff <= "2025-12-31"
    assert us.summary.prev_cutoff is not None
    assert us.summary.prev_cutoff < "2025-12-01"

    us_by_key = {r.sector_key: r for r in us.rows}
    eu_by_key = {r.sector_key: r for r in eu.rows}
    # On common trading cutoff dates, US local residual momentum equals EU international pillar
    if us.summary.as_of_cutoff == eu.summary.as_of_cutoff:
        for key in us_by_key:
            assert math.isclose(us_by_key[key].momentum_score, eu_by_key[key].intl_score, abs_tol=0.15)
            assert math.isclose(eu_by_key[key].momentum_score, us_by_key[key].intl_score, abs_tol=0.15)


def test_terminal_sectors_view_includes_rotation_panels() -> None:
    """Markets -> Sectors displays validated rotation KPIs & 11-sector table for US and EU, keeps WORLD intact."""
    for reg in ("US", "EU"):
        view = get_view("markets", subtab="sectors", regions=[reg])
        panel_ids = [p.id for p in view.panels]
        assert "sec_rotation_kpis" in panel_ids
        assert "sec_rotation_table" in panel_ids
        table = next(p for p in view.panels if p.id == "sec_rotation_table")
        assert len(table.table_rows) == 11
        assert len(table.table_columns) >= 10

    world_view = get_view("markets", subtab="sectors", regions=["WORLD"])
    assert world_view.implemented is True
    assert "sec_rotation_table" not in [p.id for p in world_view.panels]


def test_api_sector_rotation_endpoint() -> None:
    """GET /api/v1/terminal/sectors/rotation returns validated schema and rejects invalid region."""
    with TestClient(create_app(), base_url="http://localhost") as client:
        resp = client.get("/api/v1/terminal/sectors/rotation?region=EU&method=conditional&base=ew&as_of=2025-12-31")
        assert resp.status_code == 200
        parsed = SectorRotationResponse.model_validate(resp.json())
        assert parsed.summary.region == "EU"
        assert parsed.summary.method == "conditional"
        assert parsed.summary.base == "ew"
        assert parsed.summary.as_of_cutoff <= "2025-12-31"
        assert round(sum(r.target_weight_pct for r in parsed.rows), 2) == 100.0

        bad = client.get("/api/v1/terminal/sectors/rotation?region=WORLD")
        assert bad.status_code == 422


def test_cli_sectors_rotation_outputs_valid_json(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """CLI `pe sectors-rotation` delegates to the exact same backend function."""
    monkeypatch.setattr(
        sys,
        "argv",
        ["pe", "sectors-rotation", "--region", "US", "--method", "bottom3", "--base", "ew", "--as-of", "2025-12-31"],
    )
    cli_main()
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    parsed = SectorRotationResponse.model_validate(payload)
    assert parsed.summary.region == "US"
    assert parsed.summary.method == "bottom3"
    assert parsed.summary.n_excluded == 3


def test_live_sector_rotation_signal_rules(tmp_path: Path) -> None:
    """Live signal rules `sector_rotation_us` and `sector_rotation_eu` are registered and emit simplex allocations."""
    rule_ids = {r.id for r in list_signal_rules()}
    assert "sector_rotation_us" in rule_ids
    assert "sector_rotation_eu" in rule_ids

    store = LiveStore(tmp_path / "live_test.db")
    for rule_id, ccy, bench in (
        ("sector_rotation_us", "USD", "MSCI_USA_NET_USD"),
        ("sector_rotation_eu", "EUR", "MSCI_EUROPE_NET_EUR"),
    ):
        created = store.create_portfolio(
            CreatePortfolioRequest(
                name=f"Paper {rule_id}",
                management_type="benchmarked",
                currency=ccy,
                inception_date="2026-12-01",
                benchmark_id=bench,
                signal_rule_id=rule_id,
                initial_holdings=[HoldingTarget(id=bench, kind="fund", weight=1.0)],
            )
        )
        sig = get_portfolio_signals(store, created["id"])
        assert sig.evaluation is not None
        assert sig.evaluation.rule_id == rule_id
        assert sig.evaluation.needs_rebalance is True
        assert len(sig.evaluation.proposed_holdings) >= 1
        total_w = sum(h.weight for h in sig.evaluation.proposed_holdings)
        assert math.isclose(total_w, 1.0, abs_tol=1e-5)
        assert all(h.weight > 0.0 for h in sig.evaluation.proposed_holdings)
        assert any(p.id == "sec_rotation_table" for p in sig.panels)

        # Create an already-aligned portfolio -> needs_rebalance must be False
        aligned = store.create_portfolio(
            CreatePortfolioRequest(
                name=f"Aligned {rule_id}",
                management_type="benchmarked",
                currency=ccy,
                inception_date="2026-12-01",
                benchmark_id=bench,
                signal_rule_id=rule_id,
                initial_holdings=sig.evaluation.proposed_holdings,
            )
        )
        sig_aligned = get_portfolio_signals(store, aligned["id"])
        assert sig_aligned.evaluation is not None
        assert sig_aligned.evaluation.needs_rebalance is False
