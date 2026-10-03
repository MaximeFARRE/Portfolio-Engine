"""Black-Litterman return estimation from explicit priors and investor views."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True, slots=True)
class BlackLittermanResult:
    """Inputs and posterior estimates from one Black-Litterman update."""

    prior_returns: pd.Series[float]
    prior_covariance: pd.DataFrame
    view_matrix: pd.DataFrame
    view_returns: pd.Series[float]
    view_uncertainty: pd.DataFrame
    tau: float
    posterior_returns: pd.Series[float]
    posterior_mean_covariance: pd.DataFrame
    posterior_return_covariance: pd.DataFrame


def equilibrium_returns(
    covariance: pd.DataFrame,
    market_weights: pd.Series[float],
    risk_aversion: float,
) -> pd.Series[float]:
    """Return reverse-optimized equilibrium excess returns ``delta * Sigma * w``.

    Covariance and the resulting excess returns use the same periodicity.
    ``market_weights`` must be non-negative and sum to one.
    """
    matrix = _validate_covariance(covariance)
    weights = _validate_market_weights(market_weights, covariance.index)
    if not np.isfinite(risk_aversion) or risk_aversion <= 0.0:
        raise ValueError("risk_aversion must be finite and positive")
    return pd.Series(
        risk_aversion * matrix @ weights, index=covariance.index, dtype=float
    )


def view_uncertainty_from_confidences(
    view_matrix: pd.DataFrame,
    covariance: pd.DataFrame,
    confidences: pd.Series[float],
    tau: float,
) -> pd.DataFrame:
    """Convert scalar view confidences into diagonal Black-Litterman uncertainty.

    This uses the diagonal Idzorek-style approximation
    ``omega_i = ((1 - c_i) / c_i) * p_i' (tau * Sigma) p_i``. Confidences must
    lie strictly between zero and one, and covariance must use the same period
    as the prior and views.
    """
    matrix = _validate_covariance(covariance)
    exposures = _validate_view_matrix(view_matrix, covariance.index)
    confidence_values = _validate_view_values(
        confidences, view_matrix.index, "confidences"
    )
    if (confidence_values <= 0.0).any() or (confidence_values >= 1.0).any():
        raise ValueError("confidences must be strictly between zero and one")
    _validate_tau(tau)
    view_variance = np.diag(exposures @ (tau * matrix) @ exposures.T)
    if (view_variance <= 0.0).any():
        raise ValueError("each view must have positive prior uncertainty")
    uncertainty = (1.0 - confidence_values) / confidence_values * view_variance
    return pd.DataFrame(
        np.diag(uncertainty),
        index=view_matrix.index,
        columns=view_matrix.index,
        dtype=float,
    )


def black_litterman_posterior(
    prior_returns: pd.Series[float],
    prior_covariance: pd.DataFrame,
    view_matrix: pd.DataFrame,
    view_returns: pd.Series[float],
    view_uncertainty: pd.DataFrame | pd.Series[float],
    tau: float,
) -> BlackLittermanResult:
    """Combine return prior and views into Black-Litterman posterior estimates.

    ``view_matrix`` is P, each row defining one absolute or relative view, and
    ``view_returns`` is Q with the same row labels. ``view_uncertainty`` is the
    view-error covariance Omega (or a Series interpreted as its diagonal).
    Prior returns and Q must use the same periodicity and return convention
    (normally excess returns). No risk-free-rate conversion is inferred.
    ``posterior_return_covariance`` is the predictive return covariance and is
    appropriate for downstream optimizers alongside ``posterior_returns``.
    """
    covariance = _validate_covariance(prior_covariance)
    prior = _validate_prior_returns(prior_returns, prior_covariance.index)
    exposures = _validate_view_matrix(view_matrix, prior_covariance.index)
    views = _validate_view_values(view_returns, view_matrix.index, "view_returns")
    uncertainty = _validate_view_uncertainty(view_uncertainty, view_matrix.index)
    _validate_tau(tau)

    tau_covariance = tau * covariance
    system = exposures @ tau_covariance @ exposures.T + uncertainty
    innovation = views - exposures @ prior
    posterior = prior + tau_covariance @ exposures.T @ np.linalg.solve(
        system, innovation
    )
    posterior_mean_covariance = tau_covariance - (
        tau_covariance
        @ exposures.T
        @ np.linalg.solve(system, exposures @ tau_covariance)
    )
    posterior_mean_covariance = _symmetrize(posterior_mean_covariance)
    posterior_return_covariance = _symmetrize(covariance + posterior_mean_covariance)
    assets = prior_covariance.index
    return BlackLittermanResult(
        prior_returns=prior_returns.astype(float).copy(),
        prior_covariance=prior_covariance.astype(float).copy(),
        view_matrix=view_matrix.astype(float).copy(),
        view_returns=view_returns.astype(float).copy(),
        view_uncertainty=pd.DataFrame(
            uncertainty,
            index=view_matrix.index,
            columns=view_matrix.index,
            dtype=float,
        ),
        tau=tau,
        posterior_returns=pd.Series(posterior, index=assets, dtype=float),
        posterior_mean_covariance=pd.DataFrame(
            posterior_mean_covariance, index=assets, columns=assets, dtype=float
        ),
        posterior_return_covariance=pd.DataFrame(
            posterior_return_covariance, index=assets, columns=assets, dtype=float
        ),
    )


def _validate_covariance(covariance: pd.DataFrame) -> np.ndarray:
    if not isinstance(covariance, pd.DataFrame):
        raise TypeError("covariance must be a pandas DataFrame")
    if covariance.empty or not covariance.index.equals(covariance.columns):
        raise ValueError("covariance must be non-empty with matching labels")
    if covariance.index.has_duplicates:
        raise ValueError("covariance asset labels must be unique")
    matrix = covariance.to_numpy(dtype=float)
    if not np.isfinite(matrix).all() or not np.allclose(matrix, matrix.T, atol=1e-12):
        raise ValueError("covariance must be finite and symmetric")
    eigenvalues = np.linalg.eigvalsh(matrix)
    scale = max(float(np.max(np.abs(eigenvalues))), np.finfo(float).eps)
    if float(eigenvalues.min()) < -1e-10 * scale:
        raise ValueError("covariance must be positive semidefinite")
    return matrix


def _validate_market_weights(weights: pd.Series[float], assets: pd.Index) -> np.ndarray:
    values = _validate_series(weights, assets, "market_weights")
    if (values < 0.0).any() or not np.isclose(values.sum(), 1.0, atol=1e-10):
        raise ValueError("market_weights must be non-negative and sum to one")
    return values


def _validate_prior_returns(
    prior_returns: pd.Series[float], assets: pd.Index
) -> np.ndarray:
    return _validate_series(prior_returns, assets, "prior_returns")


def _validate_view_values(
    values: pd.Series[float], views: pd.Index, name: str
) -> np.ndarray:
    return _validate_series(values, views, name)


def _validate_series(
    values: pd.Series[float], labels: pd.Index, name: str
) -> np.ndarray:
    if not isinstance(values, pd.Series):
        raise TypeError(f"{name} must be a pandas Series")
    if values.index.has_duplicates or not values.index.equals(labels):
        raise ValueError(f"{name} labels must match exactly")
    result = values.to_numpy(dtype=float)
    if not np.isfinite(result).all():
        raise ValueError(f"{name} must be finite")
    return result


def _validate_view_matrix(view_matrix: pd.DataFrame, assets: pd.Index) -> np.ndarray:
    if not isinstance(view_matrix, pd.DataFrame):
        raise TypeError("view_matrix must be a pandas DataFrame")
    if view_matrix.empty or view_matrix.index.has_duplicates:
        raise ValueError("view_matrix must be non-empty with unique view labels")
    if not view_matrix.columns.equals(assets):
        raise ValueError("view_matrix columns must match covariance labels exactly")
    exposures = view_matrix.to_numpy(dtype=float)
    if not np.isfinite(exposures).all() or np.any(np.all(exposures == 0.0, axis=1)):
        raise ValueError("view_matrix must be finite and each view must have exposure")
    return exposures


def _validate_view_uncertainty(
    uncertainty: pd.DataFrame | pd.Series[float], views: pd.Index
) -> np.ndarray:
    if isinstance(uncertainty, pd.Series):
        diagonal = _validate_view_values(uncertainty, views, "view_uncertainty")
        if (diagonal <= 0.0).any():
            raise ValueError("view_uncertainty must be positive")
        return np.diag(diagonal)
    if not isinstance(uncertainty, pd.DataFrame):
        raise TypeError("view_uncertainty must be a pandas DataFrame or Series")
    if not uncertainty.index.equals(views) or not uncertainty.columns.equals(views):
        raise ValueError("view_uncertainty labels must match view labels exactly")
    matrix = uncertainty.to_numpy(dtype=float)
    if not np.isfinite(matrix).all() or not np.allclose(matrix, matrix.T, atol=1e-12):
        raise ValueError("view_uncertainty must be finite and symmetric")
    if np.linalg.eigvalsh(matrix).min() <= 0.0:
        raise ValueError("view_uncertainty must be positive definite")
    return matrix


def _validate_tau(tau: float) -> None:
    if not np.isfinite(tau) or tau <= 0.0:
        raise ValueError("tau must be finite and positive")


def _symmetrize(matrix: np.ndarray) -> np.ndarray:
    return np.asarray((matrix + matrix.T) / 2.0, dtype=float)
