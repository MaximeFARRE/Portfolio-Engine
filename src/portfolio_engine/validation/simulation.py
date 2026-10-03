"""Monte Carlo multivariate simulation and stationary block bootstrap."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd

from portfolio_engine.analytics.returns import (
    annualized_volatility,
    cagr,
    maximum_drawdown,
    sharpe_ratio,
)


def block_bootstrap_returns(
    returns: pd.Series[float] | pd.DataFrame,
    *,
    num_simulations: int = 1_000,
    block_size: int = 20,
    seed: int | None = None,
) -> np.ndarray:
    """Generate bootstrap return paths using circular block bootstrap.

    Preserves serial autocorrelation, volatility clustering, and correlation.

    Args:
        returns: Historical return series (T,) or DataFrame (T, N).
        num_simulations: Number of synthetic paths to generate.
        block_size: Length of contiguous blocks (e.g. 20 trading days).
        seed: Optional random seed for deterministic reproducibility.

    Returns:
        np.ndarray of shape (num_simulations, T, N) or (num_simulations, T).
    """
    _validate_simulation_inputs(num_simulations, block_size)
    rng = np.random.default_rng(seed)

    is_series = isinstance(returns, pd.Series)
    raw_arr = returns.to_numpy(dtype=float)
    arr_2d = raw_arr.reshape(-1, 1) if (is_series or raw_arr.ndim == 1) else raw_arr

    t_obs = int(arr_2d.shape[0])
    num_assets = int(arr_2d.shape[1]) if len(arr_2d.shape) > 1 else 1
    if t_obs < block_size:
        raise ValueError("returns length must be greater than or equal to block_size")

    num_blocks = int(np.ceil(t_obs / block_size))

    # Circular indexing: duplicate array to handle wrap-around easily
    circular_arr = np.vstack([arr_2d, arr_2d[:block_size]])

    simulated_paths = np.zeros((num_simulations, t_obs, num_assets), dtype=float)

    for i in range(num_simulations):
        start_indices = rng.integers(0, t_obs, size=num_blocks)
        blocks = [circular_arr[idx : idx + block_size] for idx in start_indices]
        sampled = np.vstack(blocks)[:t_obs]
        simulated_paths[i] = sampled

    if is_series:
        return simulated_paths[:, :, 0]
    return simulated_paths


def bootstrap_portfolio_metrics(
    returns: pd.Series[float],
    *,
    num_simulations: int = 1_000,
    block_size: int = 20,
    periods_per_year: float = 252.0,
    seed: int | None = None,
) -> pd.DataFrame:
    """Calculate empirical bootstrap confidence distributions for portfolio metrics.

    Args:
        returns: Portfolio simple return Series with DatetimeIndex.
        num_simulations: Number of bootstrap paths.
        block_size: Block length in trading periods.
        periods_per_year: Annualization factor.
        seed: Random seed.

    Returns:
        pd.DataFrame containing summary statistics and percentiles
        for CAGR, Max Drawdown, Volatility, and Sharpe Ratio.
    """
    if not isinstance(returns, pd.Series):
        raise TypeError("returns must be a pandas Series")
    if returns.empty or len(returns) < block_size:
        raise ValueError("returns must be at least as long as block_size")

    simulated_returns = block_bootstrap_returns(
        returns,
        num_simulations=num_simulations,
        block_size=block_size,
        seed=seed,
    )

    t_obs = len(returns)
    cagrs = np.zeros(num_simulations, dtype=float)
    max_dds = np.zeros(num_simulations, dtype=float)
    vols = np.zeros(num_simulations, dtype=float)
    sharpes = np.zeros(num_simulations, dtype=float)

    # Use a dummy DatetimeIndex for calculation
    dummy_idx = pd.date_range("2000-01-01", periods=t_obs, freq="B")

    for i in range(num_simulations):
        ret_series = pd.Series(simulated_returns[i], index=dummy_idx, dtype=float)
        wealth_series = (1.0 + ret_series).cumprod()
        cagrs[i] = float(cagr(wealth_series, days_per_year=365.25))
        max_dds[i] = float(maximum_drawdown(ret_series))
        vols[i] = float(
            annualized_volatility(ret_series, periods_per_year=periods_per_year)
        )
        sharpes[i] = float(sharpe_ratio(ret_series, periods_per_year=periods_per_year))

    quantiles = [0.01, 0.05, 0.25, 0.50, 0.75, 0.95, 0.99]
    metrics_data = {
        "CAGR": _summarize_distribution(cagrs, quantiles),
        "Max Drawdown": _summarize_distribution(max_dds, quantiles),
        "Annualized Volatility": _summarize_distribution(vols, quantiles),
        "Sharpe Ratio": _summarize_distribution(sharpes, quantiles),
    }

    return pd.DataFrame(metrics_data).T


def monte_carlo_multivariate_returns(
    mean_returns: pd.Series[float] | np.ndarray,
    covariance: pd.DataFrame | np.ndarray,
    *,
    num_periods: int = 252,
    num_simulations: int = 1_000,
    degrees_of_freedom: float | None = None,
    seed: int | None = None,
) -> np.ndarray:
    """Simulate correlated multivariate asset returns using Gaussian or Student-t.

    Args:
        mean_returns: Vector of expected period returns (N,).
        covariance: Period covariance matrix (N, N).
        num_periods: Number of time steps to project forward (e.g. 252 days).
        num_simulations: Number of synthetic scenarios.
        degrees_of_freedom: If None, simulates multivariate Gaussian.
            If float > 2.0, simulates multivariate Student-t (fat tails).
        seed: Optional random seed.

    Returns:
        np.ndarray of shape (num_simulations, num_periods, num_assets).
    """
    _validate_simulation_inputs(num_simulations, 1)
    if num_periods <= 0:
        raise ValueError("num_periods must be positive")

    mu = (
        mean_returns.to_numpy(dtype=float)
        if isinstance(mean_returns, pd.Series)
        else np.asarray(mean_returns, dtype=float)
    )
    cov = (
        covariance.to_numpy(dtype=float)
        if isinstance(covariance, pd.DataFrame)
        else np.asarray(covariance, dtype=float)
    )

    if (
        mu.ndim != 1
        or cov.ndim != 2
        or cov.shape[0] != cov.shape[1]
        or len(mu) != cov.shape[0]
    ):
        raise ValueError("mean_returns and covariance dimensions must match")

    num_assets = len(mu)
    rng = np.random.default_rng(seed)

    # Cholesky decomposition L such that L @ L.T = Sigma
    try:
        chol_l = np.linalg.cholesky(cov)
    except np.linalg.LinAlgError:
        # If slightly non-positive definite, use eigendecomposition clip
        eigvals, eigvecs = np.linalg.eigh(cov)
        eigvals = np.clip(eigvals, 1e-12, None)
        chol_l = eigvecs @ np.diag(np.sqrt(eigvals))

    # Standard normal draws of shape (num_simulations, num_periods, num_assets)
    z = rng.standard_normal(size=(num_simulations, num_periods, num_assets))

    if degrees_of_freedom is not None:
        if degrees_of_freedom <= 2.0:
            raise ValueError("degrees_of_freedom for Student-t must be > 2.0")
        df = float(degrees_of_freedom)
        # Scale Gaussian draws by sqrt(df / chi^2(df)) to produce Student-t
        chi2_draws = rng.chisquare(df=df, size=(num_simulations, num_periods, 1))
        scale_factor = np.sqrt((df - 2.0) / df) * np.sqrt(df / chi2_draws)
        z = z * scale_factor

    # Correlate draws: z @ chol_l.T + mu
    correlated = np.einsum("ijk,lk->ijl", z, chol_l) + mu

    return np.asarray(correlated, dtype=float)


def monte_carlo_portfolio_trajectories(
    weights: pd.Series[float] | np.ndarray,
    mean_returns: pd.Series[float] | np.ndarray,
    covariance: pd.DataFrame | np.ndarray,
    *,
    num_periods: int = 252,
    num_simulations: int = 1_000,
    initial_value: float = 10_000.0,
    degrees_of_freedom: float | None = None,
    seed: int | None = None,
) -> pd.DataFrame:
    """Simulate portfolio wealth trajectories and return confidence percentiles.

    Args:
        weights: Asset allocation weights summing to 1.
        mean_returns: Expected period returns per asset.
        covariance: Period covariance matrix.
        num_periods: Forward time horizon.
        num_simulations: Number of simulation paths.
        initial_value: Starting portfolio wealth.
        degrees_of_freedom: Optional Student-t degrees of freedom.
        seed: Random seed.

    Returns:
        pd.DataFrame of portfolio wealth percentile paths indexed by period.
    """
    w = (
        weights.to_numpy(dtype=float)
        if isinstance(weights, pd.Series)
        else np.asarray(weights, dtype=float)
    )
    if initial_value <= 0.0:
        raise ValueError("initial_value must be positive")

    sim_returns = monte_carlo_multivariate_returns(
        mean_returns,
        covariance,
        num_periods=num_periods,
        num_simulations=num_simulations,
        degrees_of_freedom=degrees_of_freedom,
        seed=seed,
    )

    # Portfolio period return: (num_simulations, num_periods)
    port_returns = np.einsum("ijk,k->ij", sim_returns, w)

    # Wealth paths: (num_simulations, num_periods + 1)
    wealth = np.zeros((num_simulations, num_periods + 1), dtype=float)
    wealth[:, 0] = initial_value
    for t in range(num_periods):
        wealth[:, t + 1] = wealth[:, t] * (1.0 + port_returns[:, t])

    percentiles = [1, 5, 25, 50, 75, 95, 99]
    res_dict: dict[str, np.ndarray] = {
        "mean": np.mean(wealth, axis=0),
        "std": np.std(wealth, axis=0),
    }
    for p in percentiles:
        res_dict[f"p{p}"] = np.percentile(wealth, p, axis=0)

    res_df = pd.DataFrame(
        res_dict, index=pd.RangeIndex(0, num_periods + 1, name="period")
    )
    return res_df


def _summarize_distribution(
    values: np.ndarray, quantiles: Sequence[float]
) -> dict[str, float]:
    res: dict[str, float] = {
        "mean": float(np.mean(values)),
        "std": float(np.std(values)),
        "min": float(np.min(values)),
    }
    for q in quantiles:
        p_label = f"p{int(q * 100)}"
        res[p_label] = float(np.quantile(values, q))
    res["max"] = float(np.max(values))
    return res


def _validate_simulation_inputs(num_simulations: int, block_size: int) -> None:
    if num_simulations <= 0:
        raise ValueError("num_simulations must be positive")
    if block_size <= 0:
        raise ValueError("block_size must be positive")
