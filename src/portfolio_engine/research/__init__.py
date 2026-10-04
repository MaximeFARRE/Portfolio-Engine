"""Research Tournament Engine, Pareto dominance, and Experiment Registry."""

from portfolio_engine.research.pareto import ParetoObjective, non_dominated_sort
from portfolio_engine.research.registry import (
    CandidateRecord,
    ExperimentRecord,
    ExperimentRegistry,
)
from portfolio_engine.research.tournament import (
    ResearchTournament,
    TournamentConfig,
    compute_evaluation_metrics,
    get_default_candidate_pool,
)

__all__ = [
    "CandidateRecord",
    "ExperimentRecord",
    "ExperimentRegistry",
    "ParetoObjective",
    "ResearchTournament",
    "TournamentConfig",
    "compute_evaluation_metrics",
    "get_default_candidate_pool",
    "non_dominated_sort",
]
