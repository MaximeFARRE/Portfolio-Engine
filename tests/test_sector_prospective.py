"""Self-contained tests for the GICS prospective decision ledger, SHA-256 chain, and live paper portfolios."""

from __future__ import annotations

import json
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest

from portfolio_engine.api import create_app
from portfolio_engine.cli import main as cli_main
from portfolio_engine.live import LiveStore, get_portfolio_signals
from portfolio_engine.terminal import prospective as pros_mod
from portfolio_engine.terminal.contracts import ProspectiveLedgerResponse
from portfolio_engine.terminal.prospective import (
    PAPER_PORTFOLIO_SPECS,
    evaluate_prospective_ledger,
    record_prospective_decision,
    sync_sector_paper_portfolios,
    verify_prospective_ledger,
)


def test_prospective_record_idempotency_and_tamper_detection(tmp_path: Path) -> None:
    """Duplicate cutoff records are idempotent; modifying any field breaks SHA-256 chain verification."""
    ledger = tmp_path / "decisions.jsonl"
    rec1, created1 = record_prospective_decision("US", method="dual", base="ew", as_of="2025-12-31", ledger_path=ledger)
    assert created1 is True

    rec1_dup, created1_dup = record_prospective_decision(
        "US", method="dual", base="ew", as_of="2025-12-31", ledger_path=ledger
    )
    assert created1_dup is False
    assert rec1_dup.decision_id == rec1.decision_id

    rec2, created2 = record_prospective_decision("EU", method="dual", base="ew", as_of="2025-12-31", ledger_path=ledger)
    assert created2 is True
    assert rec2.prev_record_hash == rec1.record_hash

    ok, errors = verify_prospective_ledger(ledger)
    assert ok is True
    assert errors == []

    # Tamper with record 1 -> verification MUST fail
    lines = ledger.read_text(encoding="utf-8").splitlines()
    tampered = json.loads(lines[0])
    tampered["max_weight_pct"] = round(float(tampered["max_weight_pct"]) + 1.0, 2)
    lines[0] = json.dumps(tampered, sort_keys=True, separators=(",", ":"))
    ledger.write_text("\n".join(lines) + "\n", encoding="utf-8")

    ok_after, errors_after = verify_prospective_ledger(ledger)
    assert ok_after is False
    assert any("altération" in e for e in errors_after)


def test_prospective_forward_evaluation_strictly_post_cutoff(tmp_path: Path) -> None:
    """A decision recorded at 2025-12-31 evaluates strictly post-cutoff realized performance vs benchmark."""
    ledger = tmp_path / "eval.jsonl"
    record_prospective_decision("US", method="dual", base="ew", as_of="2025-12-31", ledger_path=ledger)
    res = evaluate_prospective_ledger(ledger)
    assert res.chain_valid is True
    assert len(res.evaluations) == 1
    ev = res.evaluations[0]
    assert ev.status == "active_tracking"
    assert ev.eval_date is not None and ev.eval_date > "2026-01-01"
    assert ev.trading_days_elapsed > 100
    assert ev.portfolio_return_pct is not None
    assert ev.benchmark_return_pct is not None
    assert ev.active_return_pct == round(ev.portfolio_return_pct - ev.benchmark_return_pct, 2)


def test_sync_sector_paper_portfolios_idempotent_with_indicators(tmp_path: Path) -> None:
    """Provisioning US & EU live portfolios is idempotent, attaches linked indicators, and resolves signal panels."""
    store = LiveStore(tmp_path / "paper_live.db")
    first = sync_sector_paper_portfolios(store, regions=("US", "EU"))
    assert len(first) == 2
    assert all(item["action"] == "created" for item in first)
    assert all(item["refreshed_count"] == 1 for item in first)

    for item in first:
        p = store.get_portfolio(item["portfolio_id"])
        expected_inds = list(PAPER_PORTFOLIO_SPECS[item["region"]]["indicator_ids"])
        assert p["indicator_ids"] == expected_inds
        sig = get_portfolio_signals(store, item["portfolio_id"])
        assert sig.evaluation is not None
        assert sig.evaluation.needs_rebalance is False
        # Must include both sector rotation panels AND all linked Terminal indicator panels
        panel_ids = {panel.id for panel in sig.panels}
        assert "sec_rotation_kpis" in panel_ids
        assert "sec_rotation_table" in panel_ids
        for ind_id in expected_inds:
            assert f"live_ind_{ind_id}" in panel_ids

    second = sync_sector_paper_portfolios(store, regions=("US", "EU"))
    assert len(second) == 2
    assert all(item["action"] == "existing" for item in second)
    assert [i["portfolio_id"] for i in first] == [i["portfolio_id"] for i in second]


def test_api_and_cli_prospective_endpoints(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """GET /api/v1/terminal/sectors/prospective and CLI `pe sectors-prospective verify` match schema."""
    ledger = tmp_path / "api_ledger.jsonl"
    record_prospective_decision("US", method="dual", base="ew", as_of="2025-12-31", ledger_path=ledger)
    monkeypatch.setattr(pros_mod, "DEFAULT_LEDGER_PATH", ledger)

    with TestClient(create_app(), base_url="http://localhost") as client:
        resp = client.get("/api/v1/terminal/sectors/prospective")
        assert resp.status_code == 200
        parsed = ProspectiveLedgerResponse.model_validate(resp.json())
        assert parsed.chain_valid is True
        assert parsed.n_records == 1

    monkeypatch.setattr(sys, "argv", ["pe", "sectors-prospective", "verify", "--ledger", str(ledger)])
    cli_main()
    out = json.loads(capsys.readouterr().out)
    assert out["chain_valid"] is True
    assert out["errors"] == []
