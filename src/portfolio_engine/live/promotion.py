"""Bridge from saved Strategy Lab experiments into Live portfolios or rebalance proposals."""

from datetime import date
from typing import Any

from portfolio_engine.live.contracts import (
    CreatePortfolioRequest,
    HoldingTarget,
    PromoteExperimentRequest,
    PromoteExperimentResponse,
    RebalanceEventResponse,
)
from portfolio_engine.live.store import LiveStore
from portfolio_engine.live.valuation import PriceLoader, fde_price_loader, refresh_portfolios
from portfolio_engine.strategy_lab.runs import ExperimentStore


def _weights_dict_to_holdings(raw: Any) -> list[HoldingTarget]:
    if not isinstance(raw, dict):
        return []
    pairs: list[tuple[str, float]] = []
    for asset, val in raw.items():
        if isinstance(val, (int, float)) and val > 1e-6:
            pairs.append((str(asset), float(val)))
    if not pairs:
        return []
    total = sum(w for _, w in pairs)
    if total > 1.0 and total <= 1.0005:
        pairs = [(asset, w / total) for asset, w in pairs]
    return [HoldingTarget(id=asset, kind="fund", weight=round(w, 6)) for asset, w in pairs]


def extract_experiment_allocation(
    record: dict[str, Any], *, profile: str | None = None
) -> tuple[list[HoldingTarget], str | None, str | None]:
    """Extract (holdings, currency, benchmark_id) from a saved Strategy Lab experiment."""
    kind = record.get("kind")
    config = record.get("config") if isinstance(record.get("config"), dict) else {}
    result = record.get("result") if isinstance(record.get("result"), dict) else {}

    currency: str | None = None
    benchmark_id: str | None = None
    raw_weights: dict[str, Any] | None = None

    if kind == "optimize":
        currency = config.get("currency")
        if isinstance(result.get("weights"), dict):
            raw_weights = result["weights"]
        elif isinstance(result.get("backtest"), dict) and isinstance(
            result["backtest"].get("weights"), dict
        ):
            series_map = result["backtest"]["weights"]
            raw_weights = {
                asset: float(list(pts.values())[-1])
                for asset, pts in series_map.items()
                if isinstance(pts, dict) and pts
            }
    elif kind == "backtest":
        currency = config.get("currency")
        benchmark_id = config.get("benchmark")
        if isinstance(config.get("initial_weights"), dict):
            raw_weights = config["initial_weights"]
    elif kind == "strategy":
        saved_cfg = (
            result.get("backtest_config") if isinstance(result.get("backtest_config"), dict) else {}
        )
        currency = saved_cfg.get("currency")
        benchmark_id = saved_cfg.get("benchmark")
        if isinstance(saved_cfg.get("initial_weights"), dict):
            raw_weights = saved_cfg["initial_weights"]
    elif kind in ("strategy-search", "validate"):
        base_cfg = (
            config.get("base_config") if isinstance(config.get("base_config"), dict) else {}
        )
        currency = base_cfg.get("currency")
        benchmark_id = base_cfg.get("benchmark")
        study = result.get("study") if kind == "validate" else result
        if isinstance(study, dict):
            trials = study.get("trials") if isinstance(study.get("trials"), list) else []
            by_id = {t["id"]: t for t in trials if isinstance(t, dict) and "id" in t}
            if profile:
                sel_profiles = (
                    study.get("selected_profiles")
                    if isinstance(study.get("selected_profiles"), dict)
                    else {}
                )
                if profile not in sel_profiles:
                    raise ValueError(
                        f"Profile {profile!r} not found in experiment {record.get('id')!r}"
                    )
                trial = by_id.get(sel_profiles[profile])
            else:
                trial = by_id.get(study.get("selected"))
            if isinstance(trial, dict):
                params = trial.get("parameters") if isinstance(trial.get("parameters"), dict) else {}
                if isinstance(params.get("initial_weights"), dict):
                    raw_weights = params["initial_weights"]
                elif isinstance(trial.get("weights"), dict):
                    raw_weights = trial["weights"]
                elif isinstance(base_cfg.get("initial_weights"), dict):
                    raw_weights = base_cfg["initial_weights"]
    else:
        raise ValueError(f"Experiment kind {kind!r} cannot be promoted to Live")

    holdings = _weights_dict_to_holdings(raw_weights)
    if not holdings:
        raise ValueError(
            f"No positive target weights found in experiment {record.get('id')!r} (kind={kind!r})"
        )
    return holdings, currency, benchmark_id


def promote_experiment_to_live(
    experiment_store: ExperimentStore,
    live_store: LiveStore,
    req: PromoteExperimentRequest,
    *,
    today: date | None = None,
    refresh: bool = True,
    price_loader: PriceLoader = fde_price_loader,
) -> PromoteExperimentResponse:
    """Promote a Strategy Lab experiment into a new Live portfolio or a pending rebalance proposal."""
    record = experiment_store.get(req.experiment_id, details=True)
    holdings, exp_currency, exp_benchmark = extract_experiment_allocation(
        record, profile=req.profile
    )
    default_rationale = (
        req.rationale.strip()
        if req.rationale and req.rationale.strip()
        else f"Promu depuis l'expérience Strategy Lab {req.experiment_id} ({record.get('name') or record.get('kind')})"
    )

    if req.target_portfolio_id:
        target = live_store.get_portfolio(req.target_portfolio_id)
        target_date = req.trade_date or (today or date.today()).isoformat()
        ev = live_store.create_proposal(
            req.target_portfolio_id,
            trade_date=target_date,
            holdings=holdings,
            rationale=default_rationale,
            source="rule_proposal",
            source_experiment_id=req.experiment_id,
        )
        return PromoteExperimentResponse(
            mode="proposed_rebalance",
            source_experiment_id=req.experiment_id,
            portfolio_id=target["id"],
            portfolio_name=target["name"],
            holdings=holdings,
            proposal=RebalanceEventResponse(**ev),
        )

    inception = req.inception_date or (today or date.today()).isoformat()
    currency = (req.currency or exp_currency or "EUR").upper()
    benchmark_id = req.benchmark_id if req.benchmark_id is not None else exp_benchmark
    name = (
        req.name.strip()
        if req.name and req.name.strip()
        else f"{record.get('name') or record.get('kind')} (Live)"
    )
    created = live_store.create_portfolio(
        CreatePortfolioRequest(
            name=name,
            management_type=req.management_type,
            lineup=req.lineup,
            profile_label=req.profile_label or req.profile,
            currency=currency,
            inception_date=inception,
            management_fee_bps=req.management_fee_bps,
            transaction_fee_bps=req.transaction_fee_bps,
            benchmark_id=benchmark_id,
            source_experiment_id=req.experiment_id,
            notes=default_rationale,
            initial_holdings=holdings,
        )
    )
    if refresh:
        refresh_portfolios(
            live_store,
            portfolio_ids=[created["id"]],
            price_loader=price_loader,
        )
    return PromoteExperimentResponse(
        mode="created_portfolio",
        source_experiment_id=req.experiment_id,
        portfolio_id=created["id"],
        portfolio_name=created["name"],
        holdings=holdings,
        proposal=None,
    )
