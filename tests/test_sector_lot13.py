"""Independent tests for Lot 13: Prospective decision ledger, tamper-evident hash chain, forward evaluation & paper portfolios."""

from __future__ import annotations

import json
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest

from portfolio_engine.api import create_app
from portfolio_engine.cli import main as cli_main
from portfolio_engine.live import LiveStore
from portfolio_engine.terminal.contracts import ProspectiveLedgerResponse
from portfolio_engine.terminal.prospective import (
    DEFAULT_LEDGER_PATH,
    evaluate_prospective_ledger,
    record_prospective_decision,
    sync_sector_paper_portfolios,
    verify_prospective_ledger,
)


def test_committed_genesis_ledger_integrity() -> None:
    """Committed Lot 13 genesis ledger exists, passes SHA-256 chain check, and has 4 baseline decisions."""
    assert DEFAULT_LEDGER_PATH.exists()
    ok, errors = verify_prospective_ledger(DEFAULT_LEDGER_PATH)
    assert ok is True
    assert errors == []

    res = evaluate_prospective_ledger(DEFAULT_LEDGER_PATH)
    assert res.chain_valid is True
    assert res.n_records >= 4
    pairs = {(r.region, r.method, r.base) for r in res.records}
    assert ("US", "dual", "capw") in pairs
    assert ("EU", "dual", "capw") in pairs
    assert ("US", "dual", "ew") in pairs
    assert ("EU", "dual", "ew") in pairs


def test_prospective_record_idempotency_and_tamper_detection(tmp_path: Path) -> None:
    """Duplicate cutoff records are idempotent; modifying any byte breaks SHA-256 chain verification."""
    ledger = tmp_path / "decisions.jsonl"
    rec1, created1 = record_prospective_decision("US", method="dual", base="ew", as_of="2025-12-31", ledger_path=ledger)
    assert created1 is True

    rec1_dup, created1_dup = record_prospective_decision("US", method="dual", base="ew", as_of="2025-12-31", ledger_path=ledger)
    assert created1_dup is False
    assert rec1_dup.decision_id == rec1.decision_id

    rec2, created2 = record_prospective_decision("EU", method="dual", base="ew", as_of="2025-12-31", ledger_path=ledger)
    assert created2 is True
    assert rec2.prev_record_hash == rec1.record_hash

    ok, errors = verify_prospective_ledger(ledger)
    assert ok is True
    assert errors == []

    # Tamper with record 1's max_weight_pct -> verification MUST fail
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


def test_sync_sector_paper_portfolios_idempotent(tmp_path: Path) -> None:
    """Provisioning US & EU paper portfolios in LiveStore is idempotent and values both portfolios cleanly."""
    store = LiveStore(tmp_path / "paper_live.db")
    first = sync_sector_paper_portfolios(store, regions=("US", "EU"))
    assert len(first) == 2
    assert all(item["action"] == "created" for item in first)
    assert all(item["refreshed_count"] == 1 for item in first)

    second = sync_sector_paper_portfolios(store, regions=("US", "EU"))
    assert len(second) == 2
    assert all(item["action"] == "existing" for item in second)
    assert [i["portfolio_id"] for i in first] == [i["portfolio_id"] for i in second]


def test_api_and_cli_prospective_endpoints(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """GET /api/v1/terminal/sectors/prospective and CLI `pe sectors-prospective verify` match schema."""
    with TestClient(create_app(), base_url="http://localhost") as client:
        resp = client.get("/api/v1/terminal/sectors/prospective")
        assert resp.status_code == 200
        parsed = ProspectiveLedgerResponse.model_validate(resp.json())
        assert parsed.chain_valid is True
        assert parsed.n_records >= 4

    monkeypatch.setattr(sys, "argv", ["pe", "sectors-prospective", "verify"])
    cli_main()
    out = json.loads(capsys.readouterr().out)
    assert out["chain_valid"] is True
    assert out["errors"] == []
