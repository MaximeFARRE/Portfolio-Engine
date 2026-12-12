"""Independent tests for the Strategy Lab -> Live promotion bridge and local MCP server."""

import asyncio
from datetime import date

from fastapi.testclient import TestClient
import pandas as pd
import pytest

from portfolio_engine.api import create_app
from portfolio_engine.live import (
    CreatePortfolioRequest,
    LiveStore,
    PromoteExperimentRequest,
    promote_experiment_to_live,
)
from portfolio_engine.live.contracts import HoldingTarget
from portfolio_engine.mcp_server import create_mcp_server
from portfolio_engine.strategy_lab.runs import ExperimentStore


def _dummy_loader(series_id: str, _currency: str) -> tuple[pd.Series, str]:
    ser = pd.Series(
        [100.0, 102.0],
        index=[date(2026, 6, 1), date(2026, 6, 2)],
        dtype=float,
    )
    return ser, f"Label {series_id}"


def _save_optimize_experiment(exp_store: ExperimentStore) -> dict:
    return exp_store.save(
        "optimize",
        {"assets": ["ETF_A", "ETF_B"], "currency": "EUR", "method": "hrp"},
        {
            "weights": {"ETF_A": 0.65, "ETF_B": 0.35},
            "expected_return": 0.08,
            "volatility": 0.12,
        },
        name="HRP Core",
    )


def _save_profiled_validation(exp_store: ExperimentStore) -> dict:
    return exp_store.save(
        "validate",
        {
            "base_config": {"currency": "EUR", "benchmark": "BENCH_EU"},
            "periods": {},
        },
        {
            "study": {
                "periods": {},
                "objectives": ["cagr"],
                "risk_free": 0.0,
                "annualization": 252,
                "selected": 1,
                "selected_profiles": {"prudent": 1, "dynamique": 2},
                "trials": [
                    {
                        "id": 1,
                        "status": "complete",
                        "parameters": {"initial_weights": {"ETF_BOND": 0.7, "ETF_EQ": 0.3}},
                        "research": {},
                        "validation": {},
                    },
                    {
                        "id": 2,
                        "status": "complete",
                        "parameters": {"initial_weights": {"ETF_BOND": 0.2, "ETF_EQ": 0.8}},
                        "research": {},
                        "validation": {},
                    },
                ],
            },
            "final_test": None,
        },
        name="Validation Multi-Profils",
    )


def test_promote_experiment_creates_live_portfolio_and_proposal(tmp_path):
    exp_store = ExperimentStore(tmp_path / "experiments.db")
    live_store = LiveStore(tmp_path / "live.db")

    opt_rec = _save_optimize_experiment(exp_store)
    val_rec = _save_profiled_validation(exp_store)

    # 1. Promote optimize experiment -> new live portfolio
    res_new = promote_experiment_to_live(
        exp_store,
        live_store,
        PromoteExperimentRequest(
            experiment_id=opt_rec["id"],
            name="HRP Live",
            inception_date="2026-06-01",
        ),
        price_loader=_dummy_loader,
    )
    assert res_new.mode == "created_portfolio"
    assert res_new.source_experiment_id == opt_rec["id"]
    assert res_new.proposal is None
    assert len(res_new.holdings) == 2

    created = live_store.get_portfolio(res_new.portfolio_id)
    assert created["source_experiment_id"] == opt_rec["id"]
    assert created["currency"] == "EUR"

    # 2. Promote profiled validation onto existing live portfolio -> pending proposal ONLY
    res_prop = promote_experiment_to_live(
        exp_store,
        live_store,
        PromoteExperimentRequest(
            experiment_id=val_rec["id"],
            target_portfolio_id=res_new.portfolio_id,
            profile="dynamique",
            trade_date="2026-06-15",
            rationale="Passage en profil dynamique après validation",
        ),
        refresh=False,
    )
    assert res_prop.mode == "proposed_rebalance"
    assert res_prop.proposal is not None
    assert res_prop.proposal.status == "proposed"
    assert res_prop.proposal.source_experiment_id == val_rec["id"]
    weights_by_id = {h.id: h.weight for h in res_prop.proposal.holdings}
    assert weights_by_id == {"ETF_BOND": pytest.approx(0.2), "ETF_EQ": pytest.approx(0.8)}

    # Unknown profile must fail cleanly
    with pytest.raises(ValueError, match="not found"):
        promote_experiment_to_live(
            exp_store,
            live_store,
            PromoteExperimentRequest(experiment_id=val_rec["id"], profile="inexistant"),
            refresh=False,
        )


def test_api_promote_endpoint(tmp_path):
    exp_store = ExperimentStore(tmp_path / "experiments.db")
    live_store = LiveStore(tmp_path / "live.db")
    opt_rec = _save_optimize_experiment(exp_store)

    existing = live_store.create_portfolio(
        CreatePortfolioRequest(
            name="Portefeuille Cible",
            management_type="classic",
            inception_date="2026-06-01",
            initial_holdings=[HoldingTarget(id="ETF_A", kind="fund", weight=1.0)],
        )
    )

    client = TestClient(
        create_app(store=exp_store, live_store=live_store),
        base_url="http://127.0.0.1",
    )
    resp = client.post(
        "/api/v1/live/promote",
        json={
            "experiment_id": opt_rec["id"],
            "target_portfolio_id": existing["id"],
            "trade_date": "2026-06-20",
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["mode"] == "proposed_rebalance"
    assert body["proposal"]["status"] == "proposed"
    assert body["proposal"]["source_experiment_id"] == opt_rec["id"]


def test_mcp_server_tools_and_human_in_the_loop_invariant(tmp_path):
    exp_store = ExperimentStore(tmp_path / "experiments.db")
    live_store = LiveStore(tmp_path / "live.db")
    opt_rec = _save_optimize_experiment(exp_store)
    p = live_store.create_portfolio(
        CreatePortfolioRequest(
            name="Mandat MCP",
            management_type="classic",
            inception_date="2026-06-01",
            initial_holdings=[HoldingTarget(id="ETF_A", kind="fund", weight=1.0)],
        )
    )

    mcp = create_mcp_server(experiment_store=exp_store, live_store=live_store)

    async def _run():
        tools = await mcp.list_tools()
        tool_names = {t.name for t in tools}
        # Safety invariant: agents can propose, never execute live rebalances or open final tests.
        assert "propose_live_rebalance" in tool_names
        assert "promote_experiment" in tool_names
        assert "get_terminal_view" in tool_names
        assert "run_lab" in tool_names
        for forbidden in ("decide_proposal", "record_rebalance", "open_final", "delete_live_portfolio"):
            assert forbidden not in tool_names

        resources = await mcp.list_resources()
        uris = {str(r.uri) for r in resources}
        assert "pe://docs/financial-conventions" in uris
        assert "pe://docs/data-contract" in uris

        opt_out = await mcp.call_tool("list_optimizers", {})
        assert "hrp" in str(opt_out)

        prop_out = await mcp.call_tool(
            "propose_live_rebalance",
            {
                "portfolio_id": p["id"],
                "holdings": [
                    {"id": "ETF_A", "kind": "fund", "weight": 0.5},
                    {"id": "ETF_B", "kind": "fund", "weight": 0.5},
                ],
                "rationale": "Proposition agent IA",
                "trade_date": "2026-06-25",
                "source_experiment_id": opt_rec["id"],
            },
        )
        assert "proposed" in str(prop_out)

    asyncio.run(_run())
    # Verify proposal is persisted as 'proposed', never executed.
    rebalances = live_store.list_rebalances(p["id"])
    assert len(rebalances) == 2
    assert rebalances[-1]["status"] == "proposed"
    assert rebalances[-1]["source_experiment_id"] == opt_rec["id"]
