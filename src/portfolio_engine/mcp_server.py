"""Local MCP server exposing Portfolio Engine's Data, Terminal, Strategy Lab and Live engines.

Safety invariant: agents can inspect data/macro, run backtests, optimize, validate (development
only), evaluate live signals and create *proposed* rebalances, but can never directly execute a
live rebalance or open a sealed final test without explicit human action.
"""

from __future__ import annotations

from datetime import date
import json
from pathlib import Path
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP

from portfolio_engine import data
from portfolio_engine.live import (
    LiveStore,
    PromoteExperimentRequest,
    build_portfolio_composition,
    build_portfolio_detail,
    build_portfolio_summary,
    evaluate_and_propose,
    promote_experiment_to_live,
)
from portfolio_engine.live.contracts import HoldingTarget
from portfolio_engine.strategy_lab.optimization import METHODS as OPTIMIZER_METHODS
from portfolio_engine.strategy_lab.runs import (
    KINDS as RUN_KINDS,
    ExperimentStore,
    execute,
    json_ready,
    summarize,
)
from portfolio_engine.strategy_lab.strategies import STRATEGIES, describe_strategy
from portfolio_engine.terminal import get_catalog, get_indicator_detail, get_view
from portfolio_engine.terminal.contracts import GeoMode, Period

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _read_doc(relative_path: str) -> str:
    path = _REPO_ROOT / relative_path
    if not path.exists():
        return f"Document {relative_path!r} is unavailable in this installation."
    return path.read_text(encoding="utf-8")


def create_mcp_server(
    *,
    experiment_store: ExperimentStore | None = None,
    live_store: LiveStore | None = None,
) -> FastMCP:
    """Build a FastMCP server wired to the local ExperimentStore and LiveStore."""
    exp_store = experiment_store or ExperimentStore()
    live_reg = live_store or LiveStore()
    mcp = FastMCP(
        "portfolio-engine",
        instructions=(
            "Portfolio Engine V2 local quantitative research and live portfolio terminal. "
            "Use Financial Data Engine series via search_series/inspect_series, inspect macro "
            "context via get_terminal_view, run studies via run_lab, and propose (never execute) "
            "live allocations via propose_live_rebalance or promote_experiment_to_live."
        ),
    )

    # ── Resources ──────────────────────────────────────────────────────────

    @mcp.resource("pe://docs/financial-conventions")
    def resource_financial_conventions() -> str:
        """Financial conventions, optimization rules and final-test sealing protocol."""
        return _read_doc("docs/financial-conventions.md")

    @mcp.resource("pe://docs/data-contract")
    def resource_data_contract() -> str:
        """Financial Data Engine qualification rules, calendars and limitations."""
        return _read_doc("docs/data-contract.md")

    # ── Data & Terminal (read-only) ────────────────────────────────────────

    @mcp.tool()
    def search_series(query: str, catalog: bool = False, limit: int = 20) -> dict[str, Any]:
        """Search Financial Data Engine registered series (or bundled catalog)."""
        bounded = max(1, min(int(limit), 100))
        matches = (data.search_catalog if catalog else data.search)(query)
        cols = [
            c
            for c in (
                "series_id",
                "name",
                "provider",
                "provider_code",
                "frequency",
                "currency",
                "value_kind",
                "category",
            )
            if c in matches.columns
        ]
        items = json.loads(matches[cols].head(bounded).to_json(orient="records"))
        return {"total": int(len(matches)), "items": items}

    @mcp.tool()
    def inspect_series(
        series_ids: list[str], currency: str = "EUR", allow_index_proxy: bool = False
    ) -> dict[str, Any]:
        """Check qualification, coverage dates, currency compatibility and warnings for series."""
        return json_ready(
            data.inspect_market(series_ids, currency, allow_index_proxy=allow_index_proxy)
        )

    @mcp.tool()
    def get_terminal_catalog() -> dict[str, Any]:
        """List all Terminal tabs, subtabs, periods and searchable macro/market indicators."""
        return get_catalog().model_dump(mode="json")

    @mcp.tool()
    def get_terminal_view(
        tab: Literal["overview", "markets", "economics"],
        subtab: str | None = None,
        period: Period = "1Y",
        geo_mode: GeoMode = "global",
        region: str | None = None,
    ) -> dict[str, Any]:
        """Compute a Terminal macro/markets dashboard view with KPIs, tables and time series."""
        return get_view(
            tab, subtab=subtab, period=period, geo_mode=geo_mode, region=region
        ).model_dump(mode="json")

    @mcp.tool()
    def get_terminal_indicator(indicator_id: str, period: Period = "5Y") -> dict[str, Any]:
        """Inspect one Terminal indicator with its full series, metadata and statistics."""
        return get_indicator_detail(indicator_id, period=period).model_dump(mode="json")

    # ── Strategy Lab ───────────────────────────────────────────────────────

    @mcp.tool()
    def list_strategy_families() -> list[dict[str, Any]]:
        """List available active/passive strategy families and their parameter schemas."""
        return [describe_strategy(name) for name in STRATEGIES]

    @mcp.tool()
    def list_optimizers() -> list[str]:
        """List supported Skfolio portfolio optimization methods."""
        return list(OPTIMIZER_METHODS)

    @mcp.tool()
    def run_lab(
        kind: Literal["backtest", "analytics", "optimize", "strategy-search", "validate", "strategy"],
        config: dict[str, Any],
        save: bool = True,
        name: str | None = None,
        details: bool = False,
    ) -> dict[str, Any]:
        """Run a Strategy Lab computation (never opens a sealed final test)."""
        if kind not in RUN_KINDS:
            raise ValueError(f"Unsupported kind {kind!r}")
        result = execute(kind, config, store=exp_store)
        payload: dict[str, Any] = {
            "kind": kind,
            "summary": json_ready(summarize(kind, result)),
        }
        if save:
            record = exp_store.save(kind, config, result, name=name)
            payload["id"] = record["id"]
            payload["name"] = record.get("name")
        if details:
            payload["result"] = json_ready(result)
        return payload

    @mcp.tool()
    def list_experiments(
        kind: str | None = None, query: str | None = None, limit: int = 20
    ) -> list[dict[str, Any]]:
        """List saved Strategy Lab experiments from the local SQLite registry."""
        bounded = max(1, min(int(limit), 100))
        return json_ready(exp_store.list(kind=kind, query=query, limit=bounded))

    @mcp.tool()
    def get_experiment(experiment_id: str, details: bool = False) -> dict[str, Any]:
        """Read a saved Strategy Lab experiment without rerunning it."""
        return json_ready(exp_store.get(experiment_id, details=details))

    @mcp.tool()
    def query_experiment_trials(
        experiment_id: str,
        status: Literal["complete", "rejected", "failed"] | None = None,
        profile: str | None = None,
        phase: Literal["research", "validation"] = "validation",
        sort: str | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        """Filter and rank trials of a saved search or validation study without rerunning."""
        bounded = max(1, min(int(limit), 100))
        return json_ready(
            exp_store.trials(
                experiment_id,
                status=status,
                profile=profile,
                phase=phase,
                sort=sort,
                limit=bounded,
            )
        )

    # ── Live Portfolios (human-in-the-loop: propose only) ──────────────────

    @mcp.tool()
    def list_live_portfolios(
        management_type: Literal["classic", "benchmarked", "profiled"] | None = None,
        lineup: str | None = None,
        status: Literal["active", "archived"] | None = None,
    ) -> list[dict[str, Any]]:
        """List live portfolios with their latest net NAV, trailing returns and status badge."""
        items = live_reg.list_portfolios(
            management_type=management_type, lineup=lineup, status=status
        )
        return [build_portfolio_summary(live_reg, p["id"]).model_dump(mode="json") for p in items]

    @mcp.tool()
    def get_live_portfolio(portfolio_id: str) -> dict[str, Any]:
        """Return full factsheet, metrics, current positions and rebalance ledger for one portfolio."""
        return build_portfolio_detail(live_reg, portfolio_id).model_dump(mode="json")

    @mcp.tool()
    def get_live_composition(portfolio_id: str) -> dict[str, Any]:
        """Return recursive look-through holdings and asset-class/region/category breakdowns."""
        return build_portfolio_composition(live_reg, portfolio_id).model_dump(mode="json")

    @mcp.tool()
    def evaluate_live_signals(
        portfolio_id: str,
        create_proposal: bool = False,
        trade_date: str | None = None,
        period: Period = "1Y",
    ) -> dict[str, Any]:
        """Evaluate a live portfolio's signal rule and linked Terminal indicators."""
        return evaluate_and_propose(
            live_reg,
            portfolio_id,
            create_proposal=create_proposal,
            trade_date=trade_date,
            period=period,
        ).model_dump(mode="json")

    @mcp.tool()
    def propose_live_rebalance(
        portfolio_id: str,
        holdings: list[dict[str, Any]],
        rationale: str,
        trade_date: str | None = None,
        source_experiment_id: str | None = None,
    ) -> dict[str, Any]:
        """Create a pending rebalance proposal awaiting human approval (never executes directly)."""
        targets = [HoldingTarget(**h) for h in holdings]
        target_date = trade_date or date.today().isoformat()
        ev = live_reg.create_proposal(
            portfolio_id,
            trade_date=target_date,
            holdings=targets,
            rationale=rationale,
            source="rule_proposal",
            source_experiment_id=source_experiment_id,
        )
        return json_ready(ev)

    @mcp.tool()
    def promote_experiment(
        experiment_id: str,
        target_portfolio_id: str | None = None,
        profile: str | None = None,
        name: str | None = None,
        management_type: Literal["classic", "benchmarked", "profiled"] = "classic",
        lineup: str | None = None,
        currency: str | None = None,
        benchmark_id: str | None = None,
        rationale: str | None = None,
    ) -> dict[str, Any]:
        """Promote a saved Strategy Lab experiment into a new Live portfolio or a pending proposal."""
        req = PromoteExperimentRequest(
            experiment_id=experiment_id,
            target_portfolio_id=target_portfolio_id,
            profile=profile,
            name=name,
            management_type=management_type,
            lineup=lineup,
            currency=currency,
            benchmark_id=benchmark_id,
            rationale=rationale,
        )
        return promote_experiment_to_live(exp_store, live_reg, req).model_dump(mode="json")

    return mcp


def main() -> None:
    """Run the local Portfolio Engine MCP server over stdio."""
    create_mcp_server().run()


if __name__ == "__main__":
    main()
