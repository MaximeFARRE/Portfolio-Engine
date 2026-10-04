"""Multi-objective Pareto dominance and non-dominated sorting."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True)
class ParetoObjective:
    """Definition of an evaluation metric to optimize."""

    name: str
    maximize: bool = True


def non_dominated_sort(
    scores: np.ndarray,
    maximize: Sequence[bool] | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Perform non-dominated sorting across multiple evaluation objectives.

    Parameters
    ----------
    scores : np.ndarray
        Array of shape (N, M) containing score values for N candidates across M metrics.
    maximize : Sequence[bool] | None
        Whether each objective should be maximized (True) or minimized (False).
        If None, all objectives are assumed to be maximized.

    Returns
    -------
    tuple[np.ndarray, np.ndarray]
        - is_pareto : boolean array of shape (N,) indicating whether each candidate
          is on the first Pareto frontier (rank 1).
        - ranks : integer array of shape (N,) where 1 is the non-dominated front,
          2 is the second front, etc.
    """
    scores = np.asarray(scores, dtype=float)
    if scores.ndim != 2:
        raise ValueError(
            "scores must be a 2D array of shape (n_candidates, n_objectives)"
        )

    n_candidates, n_objectives = scores.shape
    if n_candidates == 0:
        return np.array([], dtype=bool), np.array([], dtype=int)

    # Standardize so all objectives are to be maximized
    std_scores = scores.copy()
    if maximize is not None:
        if len(maximize) != n_objectives:
            raise ValueError(
                "maximize flags count must match number of columns in scores"
            )
        for j, max_flag in enumerate(maximize):
            if not max_flag:
                std_scores[:, j] = -std_scores[:, j]

    ranks = np.zeros(n_candidates, dtype=int)
    current_rank = 1
    remaining_indices = list(range(n_candidates))

    while remaining_indices:
        front: list[int] = []
        for i in remaining_indices:
            candidate_i = std_scores[i]
            is_dominated = False
            for j in remaining_indices:
                if i == j:
                    continue
                candidate_j = std_scores[j]
                # j dominates i if j >= i on all objectives and j > i on at least one
                if np.all(candidate_j >= candidate_i) and np.any(
                    candidate_j > candidate_i
                ):
                    is_dominated = True
                    break
            if not is_dominated:
                front.append(i)

        for idx in front:
            ranks[idx] = current_rank
            remaining_indices.remove(idx)

        current_rank += 1

    is_pareto = ranks == 1
    return is_pareto, ranks
