"""Lot 13: Prospective out-of-sample decision ledger & paper portfolio tracker.

Implements Section 11.3 of the GICS Sector Rotation Research Plan:
  - Frozen protocol & parameters (from Lot 11 `final_model_manifest.json`)
  - Tamper-evident append-only JSONL ledger chaining SHA-256 `record_hash` links
  - Strict pre-outcome recording (`data_hash` captured before forward returns exist)
  - Realized post-decision out-of-sample performance tracking vs regional benchmark
  - Idempotent paper-portfolio provisioning in `LiveStore` (`sector_rotation_us` / `sector_rotation_eu`)
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pandas as pd

from portfolio_engine.terminal import store as terminal_store

if TYPE_CHECKING:
    from portfolio_engine.live.store import LiveStore
from portfolio_engine.terminal.contracts import (
    ProspectiveAllocationItem,
    ProspectiveDecisionRecord,
    ProspectiveEvaluationItem,
    ProspectiveLedgerResponse,
    SectorRotationBase,
    SectorRotationMethod,
    SectorRotationRegion,
)
from portfolio_engine.terminal.sector_rotation import (
    BOTTOM_K,
    DANGER_THRESHOLD,
    DUAL_LAMBDA,
    MODEL_VERSION,
    compute_sector_rotation,
)

PROTOCOL_VERSION = "lot13_prospective_v1"
GENESIS_HASH = "0" * 64
DEFAULT_LEDGER_PATH = Path.home() / ".portfolio_engine" / "sector_prospective.jsonl"

PAPER_PORTFOLIO_SPECS: dict[SectorRotationRegion, dict[str, Any]] = {
    "US": {
        "name": "Rotation Sectorielle GICS USA (M3 Dual)",
        "lineup": "GICS Sector Rotation",
        "currency": "USD",
        "benchmark_id": "MSCI_USA_NET_USD",
        "signal_rule_id": "sector_rotation_us",
        "indicator_ids": [
            "us_baa10y_spread",
            "us_10y",
            "us_10y_2y",
            "vix",
            "ratio_copper_gold_daily",
            "brent_usd",
            "equity_cyclicals_defensives",
        ],
    },
    "EU": {
        "name": "Rotation Sectorielle GICS Europe (M3 Dual)",
        "lineup": "GICS Sector Rotation",
        "currency": "EUR",
        "benchmark_id": "MSCI_EUROPE_NET_EUR",
        "signal_rule_id": "sector_rotation_eu",
        "indicator_ids": [
            "us_baa10y_spread",
            "bund_10y",
            "ea_10y_2y",
            "vstoxx",
            "ratio_copper_gold_daily",
            "brent_usd",
            "eurusd",
        ],
    },
}


def frozen_protocol_manifest() -> dict[str, Any]:
    """Return the exact frozen prospective validation protocol specification (Section 11.3)."""
    return {
        "protocol_version": PROTOCOL_VERSION,
        "model_version": MODEL_VERSION,
        "universes": {
            "US": {"benchmark": "MSCI_USA_NET_USD", "currency": "USD", "n_sectors": 11},
            "EU": {"benchmark": "MSCI_EUROPE_NET_EUR", "currency": "EUR", "n_sectors": 11},
        },
        "scores": {
            "danger": "M3_Rmom_Intl_Macro (0.35*rmom_mkt_12_1m + 0.30*intl_other_rmom_12_1m + 0.20*macro_beta_credit_baa + 0.15*macro_fixed_6m)",
            "attractiveness": "Score_Attractiveness (0.30*rmom_mkt_12_1m + 0.20*rmom_mkt_style_6m + 0.25*intl_other_rmom_12_1m + 0.15*macro_beta_credit_baa + 0.10*macro_fixed_6m)",
        },
        "weighting": {
            "primary_method": "dual",
            "secondary_methods": ["conditional", "bottom3"],
            "danger_threshold": DANGER_THRESHOLD,
            "dual_lambda": DUAL_LAMBDA,
            "bottom_k": BOTTOM_K,
            "constraints": "Long-only fully invested simplex (w_i >= 0, sum(w_i) = 1); zero artificial weight caps/floors",
            "base_weights": {"capw": "Causal RBSA 126d (Quality C)", "ew": "Exact 1/N (Quality A)"},
        },
        "execution": {
            "rebalancing_cadence": "Quarterly (monthly snapshots also logged for monitoring)",
            "execution_lag": "T+1 closing session strictly after decision cutoff",
            "central_transaction_fee_bps": 10.0,
        },
    }


def _canonical_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _compute_decision_id(
    *,
    region: SectorRotationRegion,
    method: SectorRotationMethod,
    base: SectorRotationBase,
    as_of_cutoff: str,
    data_hash: str,
) -> str:
    raw = f"{PROTOCOL_VERSION}|{MODEL_VERSION}|{region}|{method}|{base}|{as_of_cutoff}|{data_hash}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _compute_record_hash(record_dict: dict[str, Any]) -> str:
    body = {k: v for k, v in record_dict.items() if k != "record_hash"}
    return hashlib.sha256(_canonical_json(body).encode("utf-8")).hexdigest()


def load_prospective_ledger(ledger_path: Path | None = None) -> list[ProspectiveDecisionRecord]:
    """Load all recorded prospective decisions from the append-only JSONL ledger."""
    path = ledger_path or DEFAULT_LEDGER_PATH
    if not path.exists():
        return []
    records: list[ProspectiveDecisionRecord] = []
    for line_no, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        try:
            data_obj = json.loads(stripped)
            records.append(ProspectiveDecisionRecord.model_validate(data_obj))
        except Exception as exc:
            raise ValueError(f"Ligne invalide {line_no} dans {path}: {exc}") from exc
    return records


def verify_prospective_ledger(ledger_path: Path | None = None) -> tuple[bool, list[str]]:
    """Verify hash-chain tamper resistance and simplex invariants across the entire ledger."""
    path = ledger_path or DEFAULT_LEDGER_PATH
    errors: list[str] = []
    try:
        records = load_prospective_ledger(path)
    except ValueError as exc:
        return False, [str(exc)]

    expected_prev = GENESIS_HASH
    seen_ids: set[str] = set()
    for idx, rec in enumerate(records):
        if rec.decision_id in seen_ids:
            errors.append(f"Enregistrement #{idx}: decision_id dupliqué ({rec.decision_id}).")
        seen_ids.add(rec.decision_id)

        if rec.prev_record_hash != expected_prev:
            errors.append(
                f"Enregistrement #{idx} ({rec.decision_id}): rupture de chaîne prev_record_hash."
            )

        recomputed = _compute_record_hash(rec.model_dump())
        if rec.record_hash != recomputed:
            errors.append(
                f"Enregistrement #{idx} ({rec.decision_id}): record_hash invalide (altération détectée)."
            )

        total_w = round(sum(a.target_weight_pct for a in rec.allocations), 2)
        if abs(total_w - 100.0) > 0.02:
            errors.append(
                f"Enregistrement #{idx} ({rec.decision_id}): somme des poids {total_w}% != 100%."
            )
        if any(a.target_weight_pct < 0.0 for a in rec.allocations):
            errors.append(f"Enregistrement #{idx} ({rec.decision_id}): poids négatif détecté.")

        expected_prev = rec.record_hash

    return len(errors) == 0, errors


def record_prospective_decision(
    region: SectorRotationRegion = "US",
    *,
    method: SectorRotationMethod = "dual",
    base: SectorRotationBase = "capw",
    as_of: str | None = None,
    ledger_path: Path | None = None,
) -> tuple[ProspectiveDecisionRecord, bool]:
    """Compute and append a tamper-evident prospective decision record (idempotent per decision_id)."""
    path = ledger_path or DEFAULT_LEDGER_PATH
    existing = load_prospective_ledger(path)

    rot = compute_sector_rotation(region=region, method=method, base=base, as_of=as_of)
    s = rot.summary
    decision_id = _compute_decision_id(
        region=region,
        method=method,
        base=base,
        as_of_cutoff=s.as_of_cutoff,
        data_hash=s.data_hash,
    )

    for rec in existing:
        if rec.decision_id == decision_id:
            return rec, False

    prev_hash = existing[-1].record_hash if existing else GENESIS_HASH
    allocs = [
        ProspectiveAllocationItem(
            sector_key=r.sector_key,
            sector_label=r.sector_label,
            series_id=r.series_id,
            danger_score=r.danger_score,
            attractiveness_score=r.attractiveness_score,
            base_weight_pct=r.base_weight_pct,
            target_weight_pct=r.target_weight_pct,
            active_weight_pts=r.active_weight_pts,
            decision=r.decision,
        )
        for r in rot.rows
    ]

    draft: dict[str, Any] = {
        "decision_id": decision_id,
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "protocol_version": PROTOCOL_VERSION,
        "model_version": s.model_version,
        "region": s.region,
        "currency": s.currency,
        "benchmark_id": s.benchmark_id,
        "method": s.method,
        "base": s.base,
        "as_of_cutoff": s.as_of_cutoff,
        "prev_cutoff": s.prev_cutoff,
        "data_hash": s.data_hash,
        "prev_record_hash": prev_hash,
        "n_held": s.n_held,
        "n_excluded": s.n_excluded,
        "excluded_sectors": s.excluded_sectors,
        "max_weight_pct": s.max_weight_pct,
        "active_share_pct": s.active_share_pct,
        "effective_n": s.effective_n,
        "hhi": s.hhi,
        "fallback_triggered": s.fallback_triggered,
        "changes_summary": s.changes_summary,
        "allocations": [a.model_dump() for a in allocs],
    }
    draft["record_hash"] = _compute_record_hash(draft)
    record = ProspectiveDecisionRecord.model_validate(draft)

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(_canonical_json(record.model_dump()) + "\n")
    return record, True


def _evaluate_record_forward(rec: ProspectiveDecisionRecord) -> ProspectiveEvaluationItem:
    """Evaluate strictly post-cutoff realized return (`eval_date > entry_date >= next session after cutoff`)."""
    bench_loaded = terminal_store.load_series(rec.benchmark_id)
    if bench_loaded is None or bench_loaded.values.empty:
        return ProspectiveEvaluationItem(
            decision_id=rec.decision_id,
            region=rec.region,
            method=rec.method,
            base=rec.base,
            as_of_cutoff=rec.as_of_cutoff,
            status="pending_forward_data",
        )

    cutoff_ts = pd.Timestamp(rec.as_of_cutoff)
    post_bench = bench_loaded.values.loc[bench_loaded.values.index > cutoff_ts]
    # Need at least 2 sessions strictly after cutoff: T+1 execution entry and >= T+2 mark-to-market
    if len(post_bench) < 2:
        return ProspectiveEvaluationItem(
            decision_id=rec.decision_id,
            region=rec.region,
            method=rec.method,
            base=rec.base,
            as_of_cutoff=rec.as_of_cutoff,
            eval_date=post_bench.index[-1].date().isoformat() if len(post_bench) == 1 else None,
            trading_days_elapsed=max(0, len(post_bench) - 1),
            status="pending_forward_data",
        )

    entry_ts = post_bench.index[0]
    eval_ts = post_bench.index[-1]
    bench_ret = float(post_bench.loc[eval_ts] / post_bench.loc[entry_ts] - 1.0)

    port_ret = 0.0
    excl_rets: list[float] = []
    for alloc in rec.allocations:
        sec_loaded = terminal_store.load_series(alloc.series_id)
        if sec_loaded is None:
            return ProspectiveEvaluationItem(
                decision_id=rec.decision_id,
                region=rec.region,
                method=rec.method,
                base=rec.base,
                as_of_cutoff=rec.as_of_cutoff,
                status="pending_forward_data",
            )
        sec_post = sec_loaded.values.loc[sec_loaded.values.index >= entry_ts]
        if len(sec_post) < 2:
            return ProspectiveEvaluationItem(
                decision_id=rec.decision_id,
                region=rec.region,
                method=rec.method,
                base=rec.base,
                as_of_cutoff=rec.as_of_cutoff,
                status="pending_forward_data",
            )
        r_i = float(sec_post.iloc[-1] / sec_post.iloc[0] - 1.0)
        port_ret += (alloc.target_weight_pct / 100.0) * r_i
        if alloc.decision == "exclude":
            excl_rets.append(r_i)

    excl_avg = round((sum(excl_rets) / len(excl_rets)) * 100.0, 2) if excl_rets else None
    port_pct = round(port_ret * 100.0, 2)
    bench_pct = round(bench_ret * 100.0, 2)
    return ProspectiveEvaluationItem(
        decision_id=rec.decision_id,
        region=rec.region,
        method=rec.method,
        base=rec.base,
        as_of_cutoff=rec.as_of_cutoff,
        eval_date=eval_ts.date().isoformat(),
        trading_days_elapsed=len(post_bench) - 1,
        status="active_tracking",
        portfolio_return_pct=port_pct,
        benchmark_return_pct=bench_pct,
        active_return_pct=round(port_pct - bench_pct, 2),
        excluded_return_pct=excl_avg,
    )


def evaluate_prospective_ledger(ledger_path: Path | None = None) -> ProspectiveLedgerResponse:
    """Verify integrity and evaluate strictly post-decision realized tracking across the ledger."""
    path = ledger_path or DEFAULT_LEDGER_PATH
    chain_valid, chain_errors = verify_prospective_ledger(path)
    records = load_prospective_ledger(path) if path.exists() else []
    evaluations = [_evaluate_record_forward(r) for r in records]
    return ProspectiveLedgerResponse(
        ledger_path=str(path),
        protocol_version=PROTOCOL_VERSION,
        model_version=MODEL_VERSION,
        chain_valid=chain_valid,
        chain_errors=chain_errors,
        n_records=len(records),
        records=records,
        evaluations=evaluations,
    )


def sync_sector_paper_portfolios(
    store: LiveStore,
    *,
    regions: tuple[SectorRotationRegion, ...] = ("US", "EU"),
    method: SectorRotationMethod = "dual",
    base: SectorRotationBase = "capw",
    transaction_fee_bps: float = 10.0,
    drift_threshold_bps: float = 200.0,
    propose_rebalance: bool = False,
) -> list[dict[str, Any]]:
    """Idempotently provision and refresh US & EU paper portfolios in `LiveStore`."""
    from portfolio_engine.live.contracts import CreatePortfolioRequest, HoldingTarget, UpdatePortfolioRequest
    from portfolio_engine.live.signals import evaluate_and_propose
    from portfolio_engine.live.valuation import refresh_portfolios

    existing_by_rule = {
        str(p.get("signal_rule_id")): p
        for p in store.list_portfolios(status="active")
        if p.get("signal_rule_id")
    }
    results: list[dict[str, Any]] = []

    for region in regions:
        spec = PAPER_PORTFOLIO_SPECS[region]
        rule_id = str(spec["signal_rule_id"])
        indicator_ids = list(spec["indicator_ids"])
        rot = compute_sector_rotation(region=region, method=method, base=base)
        s = rot.summary

        if rule_id in existing_by_rule:
            portfolio = existing_by_rule[rule_id]
            if not (portfolio.get("indicator_ids") or []):
                portfolio = store.update_portfolio(
                    portfolio["id"],
                    UpdatePortfolioRequest(indicator_ids=indicator_ids),
                )
            action = "existing"
        else:
            held = [r for r in rot.rows if r.target_weight_pct > 0.0]
            raw_w = [r.target_weight_pct / 100.0 for r in held]
            tot = sum(raw_w)
            weights = [round(w / tot, 6) for w in raw_w]
            resid = round(1.0 - sum(weights), 6)
            if weights and abs(resid) > 0.0:
                idx_max = max(range(len(weights)), key=lambda i: weights[i])
                weights[idx_max] = round(weights[idx_max] + resid, 6)
            holdings = [
                HoldingTarget(id=r.series_id, kind="fund", weight=w)
                for r, w in zip(held, weights)
            ]
            portfolio = store.create_portfolio(
                CreatePortfolioRequest(
                    name=str(spec["name"]),
                    management_type="benchmarked",
                    lineup=str(spec["lineup"]),
                    currency=str(spec["currency"]),
                    inception_date=s.as_of_cutoff,
                    initial_nav=100.0,
                    management_fee_bps=0.0,
                    transaction_fee_bps=transaction_fee_bps,
                    benchmark_id=str(spec["benchmark_id"]),
                    signal_rule_id=rule_id,
                    indicator_ids=indicator_ids,
                    drift_threshold_bps=drift_threshold_bps,
                    notes=(
                        f"Stratégie live Rotation Sectorielle GICS ({s.model_version}, sans bornage w ≥ 0, ∑w = 1). "
                        f"Cutoff initial {s.as_of_cutoff}, empreinte {s.data_hash[:12]}."
                    ),
                    initial_holdings=holdings,
                )
            )
            action = "created"

        refresh_res = refresh_portfolios(store, portfolio_ids=[portfolio["id"]])
        first_res = refresh_res.results[0] if refresh_res.results else None
        pending_count = 0
        if propose_rebalance:
            sig_res = evaluate_and_propose(store, portfolio["id"], create_proposal=True)
            pending_count = len(sig_res.pending_proposals)

        results.append(
            {
                "region": region,
                "portfolio_id": portfolio["id"],
                "name": portfolio["name"],
                "signal_rule_id": rule_id,
                "action": action,
                "as_of_cutoff": s.as_of_cutoff,
                "data_hash": s.data_hash,
                "refreshed_count": len(refresh_res.results),
                "last_val_date": first_res.last_val_date if first_res else None,
                "nav_net": first_res.nav_net if first_res else None,
                "pending_proposals": pending_count,
            }
        )
    return results
