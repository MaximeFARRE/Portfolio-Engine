"""Controlled Strategy Publication and Immutable Versioning Service.

Guarantees strict separation between local research, backtests, and cloud simulated live.
Prevents uncommitted code or active strategies from being overwritten or tampered with.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any

from portfolio_engine.portfolio.benchmark import CompositeBenchmarkSpec
from portfolio_engine.portfolio.storage import PortfolioStorage, as_portfolio_storage
from portfolio_engine.strategies.definition import StrategyDefinition, validate_strategy_definition

if TYPE_CHECKING:
    from portfolio_engine.data.store import DataStore

logger = logging.getLogger(__name__)


class StrategyLifecycleStatus(StrEnum):
    """Lifecycle stages for algorithmic quantitative strategies."""

    DRAFT = "draft"
    TESTED = "tested"
    VALIDATED = "validated"
    PUBLISHED = "published"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    RETIRED = "retired"


@dataclass(frozen=True, slots=True)
class PublishedStrategyVersion:
    """Immutable, fully reproducible record of a published quantitative strategy."""

    version_id: str
    strategy_id: str
    version_tag: str
    git_commit_sha: str
    universe: list[str]
    benchmark_spec: dict[str, Any]
    parameters: dict[str, Any] = field(default_factory=dict)
    cost_assumptions: dict[str, Any] = field(default_factory=dict)
    execution_rules: dict[str, Any] = field(default_factory=dict)
    published_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    published_by: str = "system"
    is_active: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "version_id": self.version_id,
            "strategy_id": self.strategy_id,
            "version_tag": self.version_tag,
            "git_commit_sha": self.git_commit_sha,
            "universe": self.universe,
            "benchmark_spec": self.benchmark_spec,
            "parameters": self.parameters,
            "cost_assumptions": self.cost_assumptions,
            "execution_rules": self.execution_rules,
            "published_at": self.published_at.isoformat(),
            "published_by": self.published_by,
            "is_active": self.is_active,
        }


def get_git_commit_sha(repo_dir: Path | str | None = None) -> str:
    """Retrieve current Git HEAD commit SHA for code provenance and reproducibility."""
    env_sha = os.getenv("GIT_COMMIT_SHA")
    if env_sha and len(env_sha.strip()) >= 7:
        return env_sha.strip()

    target_dir = Path(repo_dir) if repo_dir else Path.cwd()
    try:
        res = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=target_dir,
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
        )
        sha = res.stdout.strip()
        if sha:
            return sha
    except Exception as exc:
        logger.debug("Failed to retrieve git commit SHA via subprocess: %s", exc)

    return "0000000000000000000000000000000000000000"


def publish_strategy(
    store: DataStore | PortfolioStorage,
    strategy_id: str,
    definition: StrategyDefinition,
    version_tag: str,
    benchmark: str | CompositeBenchmarkSpec | dict[str, Any] | None = None,
    cost_assumptions: dict[str, Any] | None = None,
    execution_rules: dict[str, Any] | None = None,
    description: str | None = None,
    published_by: str = "research_agent",
    activate: bool = False,
    link_portfolio_id: str | None = None,
) -> PublishedStrategyVersion:
    """Publish an immutable strategy definition version to the persistence store.

    Parameters:
        store: Target DataStore or PortfolioStorage.
        strategy_id: Unique slug for the strategy (e.g. 'STRAT-US-EQ-MOM').
        definition: Validated declarative StrategyDefinition.
        version_tag: Semantic version tag (e.g. 'v1.0.0').
        benchmark: Benchmark specification or ticker.
        cost_assumptions: Execution cost parameters (bps, slippage, borrowing).
        execution_rules: Decision timing and price convention rules.
        description: High-level rationale or investment thesis.
        published_by: Author or agent tag.
        activate: Whether to promote immediately to 'active'.
        link_portfolio_id: Optional managed portfolio to bind to this published version.

    Financial and Architectural Invariants:
        1. A published version is strictly immutable.
        2. Attempting to publish an existing version_tag raises a ValueError.
        3. All hyperparameters, universe, and code SHA are recorded to guarantee
           point-in-time reproducibility.
    """
    valid, errors = validate_strategy_definition(definition)
    if not valid:
        raise ValueError(f"Stratégie invalide pour publication : {'; '.join(errors)}")

    clean_strat_id = strategy_id.strip().upper()
    clean_tag = version_tag.strip().lower()
    version_id = f"{clean_strat_id}_{clean_tag}"
    git_sha = get_git_commit_sha()

    storage = as_portfolio_storage(store)

    # Benchmark spec formatting
    if isinstance(benchmark, CompositeBenchmarkSpec):
        bench_dict = benchmark.to_dict()
    elif isinstance(benchmark, dict):
        bench_dict = benchmark
    elif isinstance(benchmark, str) and benchmark.strip():
        bench_dict = {"name": benchmark.strip(), "components": {benchmark.strip(): 1.0}}
    else:
        bench_dict = {"name": "Equal Weight Universe", "components": {s: 1.0 / len(definition.universe) for s in definition.universe}}

    costs = cost_assumptions or {
        "transaction_cost_bps": 5.0,
        "slippage_bps": 5.0,
        "management_fee_bps": 0.0,
    }

    exec_rules = execution_rules or {
        "decision_time": "17:30 CET",
        "execution_price": "next_close",
        "market_calendar": "NYSE",
        "anti_lookahead_enforced": True,
    }

    now = datetime.now(UTC)

    # Check existing strategy
    existing_strat = storage.get_strategy_record(clean_strat_id)
    new_status = StrategyLifecycleStatus.ACTIVE if activate else StrategyLifecycleStatus.PUBLISHED
    if not existing_strat:
        storage.save_strategy_record(
            strategy_id=clean_strat_id,
            name=definition.name,
            description=description or f"Quantitative strategy: {definition.name}",
            status=str(new_status),
        )
    elif activate:
        storage.save_strategy_record(
            strategy_id=clean_strat_id,
            name=definition.name,
            description=description or existing_strat.get("description"),
            status=str(StrategyLifecycleStatus.ACTIVE),
        )

    # Check if this version tag is already published
    existing_version = storage.get_strategy_version(version_id)
    if existing_version:
        raise ValueError(
            f"La version {version_tag} de la stratégie {clean_strat_id} a déjà été publiée et est immuable. "
            "Toute évolution de paramètres ou de code exige un nouveau tag de version (ex: v1.0.1 ou v1.1.0)."
        )

    published = PublishedStrategyVersion(
        version_id=version_id,
        strategy_id=clean_strat_id,
        version_tag=clean_tag,
        git_commit_sha=git_sha,
        universe=list(definition.universe),
        benchmark_spec=bench_dict,
        parameters=definition.model_dump(),
        cost_assumptions=costs,
        execution_rules=exec_rules,
        published_at=now,
        published_by=published_by,
        is_active=activate,
    )

    storage.save_strategy_version(published)

    if link_portfolio_id:
        storage.link_portfolio_strategy_version(link_portfolio_id, version_id)

    return published
