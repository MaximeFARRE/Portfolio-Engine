"""Tests for Strategy Publication Service, Immutable Versioning, and Portfolio Binding."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from portfolio_engine.data.store import DataStore
from portfolio_engine.portfolio.benchmark import CompositeBenchmarkSpec
from portfolio_engine.portfolio.managed import (
    ManagedPortfolio,
    MandateRules,
)
from portfolio_engine.portfolio.storage import DuckDBPortfolioStore
from portfolio_engine.strategies.definition import AllocationSpec, StrategyDefinition
from portfolio_engine.strategies.publication import (
    PublishedStrategyVersion,
    StrategyLifecycleStatus,
    get_git_commit_sha,
    publish_strategy,
)


@pytest.fixture
def memory_storage() -> DuckDBPortfolioStore:
    ds = DataStore(":memory:")
    return DuckDBPortfolioStore(ds)


@pytest.fixture
def sample_strategy_definition() -> StrategyDefinition:
    return StrategyDefinition(
        name="Global Balanced 60/40 UCITS",
        universe=["SPY", "EZU", "EWJ", "GLD"],
        allocation=AllocationSpec(
            type="equal_risk_contribution",
            lookback_periods=252,
            covariance_estimator="ledoit_wolf",
        ),
        rebalance="monthly",
    )


def test_git_commit_sha_retrieval() -> None:
    sha = get_git_commit_sha()
    assert isinstance(sha, str)
    assert len(sha) == 40
    # Must be valid hex characters
    int(sha, 16)


def test_publish_strategy_lifecycle(
    memory_storage: DuckDBPortfolioStore, sample_strategy_definition: StrategyDefinition
) -> None:
    storage = memory_storage
    strat_id = "STRAT-BALANCED-UCITS"

    # 1. Publish v1.0.0
    published = publish_strategy(
        store=storage,
        strategy_id=strat_id,
        definition=sample_strategy_definition,
        version_tag="v1.0.0",
        benchmark="SPY",
        cost_assumptions={"transaction_cost_bps": 5.0, "slippage_bps": 5.0},
        execution_rules={"decision_time": "17:30 CET", "execution_price": "next_close"},
        description="Global Balanced strategy with ERC risk parity.",
        published_by="quant_researcher",
        activate=True,
    )

    assert isinstance(published, PublishedStrategyVersion)
    assert published.version_id == "STRAT-BALANCED-UCITS_v1.0.0"
    assert published.strategy_id == "STRAT-BALANCED-UCITS"
    assert published.version_tag == "v1.0.0"
    assert published.universe == ["SPY", "EZU", "EWJ", "GLD"]
    assert published.cost_assumptions["transaction_cost_bps"] == 5.0
    assert published.execution_rules["decision_time"] == "17:30 CET"
    assert published.is_active is True
    assert len(published.git_commit_sha) == 40

    # 2. Check metadata record
    strat_record = storage.get_strategy_record(strat_id)
    assert strat_record is not None
    assert strat_record["strategy_id"] == strat_id
    assert strat_record["lifecycle_status"] == StrategyLifecycleStatus.ACTIVE
    assert strat_record["name"] == "Global Balanced 60/40 UCITS"


def test_published_version_is_strictly_immutable(
    memory_storage: DuckDBPortfolioStore, sample_strategy_definition: StrategyDefinition
) -> None:
    storage = memory_storage
    strat_id = "STRAT-IMMUTABLE"

    # Publish v1.0.0
    publish_strategy(
        store=storage,
        strategy_id=strat_id,
        definition=sample_strategy_definition,
        version_tag="v1.0.0",
    )

    # Attempting to re-publish v1.0.0 MUST raise ValueError
    with pytest.raises(ValueError, match="a déjà été publiée et est immuable"):
        publish_strategy(
            store=storage,
            strategy_id=strat_id,
            definition=sample_strategy_definition,
            version_tag="v1.0.0",
        )


def test_strategy_evolution_creates_new_version(
    memory_storage: DuckDBPortfolioStore, sample_strategy_definition: StrategyDefinition
) -> None:
    storage = memory_storage
    strat_id = "STRAT-EVOLVE"

    # Version 1.0.0
    v1 = publish_strategy(
        store=storage,
        strategy_id=strat_id,
        definition=sample_strategy_definition,
        version_tag="v1.0.0",
    )

    # Version 1.1.0 with updated universe
    updated_def = sample_strategy_definition.model_copy(
        update={"universe": ["SPY", "EZU", "EWJ", "GLD", "QQQ"]}
    )
    v2 = publish_strategy(
        store=storage,
        strategy_id=strat_id,
        definition=updated_def,
        version_tag="v1.1.0",
        activate=True,
    )

    # History preservation: both versions must exist independently
    versions = storage.list_strategy_versions(strat_id)
    assert len(versions) == 2
    version_tags = {v.version_tag for v in versions}
    assert version_tags == {"v1.0.0", "v1.1.0"}

    # Verify v1.0.0 was NOT altered
    retrieved_v1 = storage.get_strategy_version(v1.version_id)
    assert retrieved_v1 is not None
    assert retrieved_v1.universe == ["SPY", "EZU", "EWJ", "GLD"]

    # Verify v1.1.0 has the new universe
    retrieved_v2 = storage.get_strategy_version(v2.version_id)
    assert retrieved_v2 is not None
    assert retrieved_v2.universe == ["SPY", "EZU", "EWJ", "GLD", "QQQ"]


def test_link_managed_portfolio_to_strategy_version(
    memory_storage: DuckDBPortfolioStore, sample_strategy_definition: StrategyDefinition
) -> None:
    storage = memory_storage
    strat_id = "STRAT-LINK"
    pid = "port_model_pilot"

    # Create portfolio
    bench = CompositeBenchmarkSpec(name="SPY", components={"SPY": 1.0})
    port = ManagedPortfolio(
        portfolio_id=pid,
        name="Model Portfolio Pilot",
        strategy_type="semi_active",
        base_currency="EUR",
        initial_cash=100_000.0,
        current_cash=100_000.0,
        benchmark_spec=bench,
        mandate_rules=MandateRules(),
        target_weights={"SPY": 1.0},
        created_at=datetime.now(UTC),
        status="ACTIVE",
    )
    storage.create_portfolio(port)

    # Publish strategy version and link portfolio
    v1 = publish_strategy(
        store=storage,
        strategy_id=strat_id,
        definition=sample_strategy_definition,
        version_tag="v1.0.0",
        link_portfolio_id=pid,
    )

    # Verify link: answering "which version managed this portfolio?"
    row = storage._conn.execute(
        "SELECT strategy_version_id FROM managed_portfolios WHERE portfolio_id = ?",
        [pid],
    ).fetchone()
    assert row is not None
    assert row[0] == v1.version_id


def test_invalid_strategy_rejected_before_publication(
    memory_storage: DuckDBPortfolioStore,
) -> None:
    storage = memory_storage
    # Universe cannot be empty according to validation
    with pytest.raises(Exception):
        invalid_def = StrategyDefinition(name="Empty Strategy", universe=[])
        publish_strategy(
            store=storage,
            strategy_id="STRAT-INVALID",
            definition=invalid_def,
            version_tag="v1.0.0",
        )
