"""Declarative strategy definitions, constraints validation, and compilation."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

try:
    from portfolio_engine.strategies.composite import SystematicStrategy
    from portfolio_engine.strategies.strategy import (
        CovarianceMethod,
        OptimizationStrategy,
        PortfolioStrategy,
        StrategyMethod,
    )
except (ImportError, ModuleNotFoundError):
    SystematicStrategy = Any  # type: ignore[assignment]
    OptimizationStrategy = Any  # type: ignore[assignment]
    PortfolioStrategy = Any  # type: ignore[assignment]
    StrategyMethod = str  # type: ignore[assignment]
    CovarianceMethod = str  # type: ignore[assignment]

METHOD_ALIASES: dict[str, StrategyMethod] = {
    "equal_weight": "equal_weight",
    "1/n": "equal_weight",
    "erc": "equal_risk_contribution",
    "equal_risk_contribution": "equal_risk_contribution",
    "risk_parity": "equal_risk_contribution",
    "hrp": "hierarchical_risk_parity",
    "hierarchical_risk_parity": "hierarchical_risk_parity",
    "min_var": "minimum_variance",
    "min_variance": "minimum_variance",
    "minimum_variance": "minimum_variance",
    "mean_var": "mean_variance",
    "mean_variance": "mean_variance",
    "markowitz": "mean_variance",
    "max_sharpe": "maximum_sharpe",
    "maximum_sharpe": "maximum_sharpe",
    "max_div": "maximum_diversification",
    "maximum_diversification": "maximum_diversification",
    "min_cvar": "minimum_cvar",
    "minimum_cvar": "minimum_cvar",
    "fixed": "fixed_allocation",
    "fixed_allocation": "fixed_allocation",
    "static": "fixed_allocation",
}

RebalanceFrequency = Literal["daily", "weekly", "monthly", "quarterly", "annual", "none", "never"]


class AllocationSpec(BaseModel):
    """Specification of portfolio allocation model and parameters."""

    model_config = ConfigDict(extra="ignore")

    type: str = Field(
        ...,
        description="Model alias, e.g., 'erc', 'hrp', 'min_var', 'equal_weight'.",
    )
    parameters: dict[str, Any] = Field(
        default_factory=dict,
        description="Model hyperparameters (e.g. risk_aversion, cvar_confidence).",
    )
    covariance_estimator: CovarianceMethod = Field(
        default="ledoit_wolf",
        description="Covariance estimator ('ledoit_wolf', 'sample', 'ewma').",
    )
    lookback_periods: int = Field(
        default=252,
        ge=5,
        description="Lookback window in trading days.",
    )

    @field_validator("type")
    @classmethod
    def validate_type(cls, v: str) -> str:
        clean = v.strip().lower()
        if clean not in METHOD_ALIASES:
            supported = list(set(METHOD_ALIASES.values()))
            raise ValueError(
                f"Unsupported allocation type '{v}'. Supported: {supported}"
            )
        return clean


class ConstraintsSpec(BaseModel):
    """Portfolio allocation boundaries and linear constraints."""

    model_config = ConfigDict(extra="ignore")

    lower_bounds: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Minimum weight per asset (e.g. 0.0 for long-only).",
    )
    upper_bounds: float = Field(
        default=1.0,
        gt=0.0,
        le=1.0,
        description="Maximum weight per asset (e.g. 0.40 for 40% max exposure).",
    )
    target_return: float | None = Field(
        default=None,
        description="Optional minimum target annualized return constraint.",
    )


class SignalSpec(BaseModel):
    """Specification for trend following, momentum, or alpha signals."""

    model_config = ConfigDict(extra="ignore")

    type: str = Field(
        default="none",
        description=(
            "Signal type: 'none', 'sma_trend', 'sma_crossover', "
            "'time_series_momentum', 'cross_sectional_momentum'."
        ),
    )
    parameters: dict[str, Any] = Field(
        default_factory=dict,
        description=(
            "Signal parameters (e.g. lookback, fast_lookback, slow_lookback, "
            "threshold, top_k)."
        ),
    )


class VolatilityTargetSpec(BaseModel):
    """Specification for target volatility exposure scaling overlay."""

    model_config = ConfigDict(extra="ignore")

    target_volatility: float = Field(
        ...,
        gt=0.0,
        le=1.0,
        description="Target annualized portfolio volatility (e.g. 0.10 for 10%).",
    )
    lookback_periods: int = Field(
        default=21,
        ge=5,
        description="Rolling window in trading days to estimate realized volatility.",
    )
    max_leverage: float = Field(
        default=1.0,
        gt=0.0,
        le=3.0,
        description="Maximum exposure leverage (default 1.0 for long-only).",
    )
    volatility_estimator: Literal["sample", "ewma", "ledoit_wolf"] = Field(
        default="sample",
        description="Estimator for realized volatility.",
    )


class RegimeSpec(BaseModel):
    """Specification for dynamic market regime risk overlay."""

    model_config = ConfigDict(extra="ignore")

    type: str = Field(
        default="none",
        description="Regime type: 'none', 'drawdown_filter', 'volatility_filter'.",
    )
    parameters: dict[str, Any] = Field(
        default_factory=dict,
        description=(
            "Regime parameters (e.g. drawdown_threshold, annualized_vol_threshold)."
        ),
    )
    deleveraging_factor: float = Field(
        default=0.50,
        ge=0.0,
        le=1.0,
        description="Exposure reduction factor when in defensive regime.",
    )


class StrategyDefinition(BaseModel):
    """Complete, self-contained declarative strategy specification."""

    model_config = ConfigDict(extra="ignore")

    name: str = Field(
        ..., min_length=1, description="Unique human-readable strategy name."
    )
    universe: list[str] = Field(
        ...,
        min_length=1,
        description="List of ticker symbols included in the universe.",
    )
    allocation: AllocationSpec = Field(
        default_factory=lambda: AllocationSpec(type="equal_weight"),
        description="Allocation algorithm specification.",
    )
    rebalance: RebalanceFrequency = Field(
        default="monthly",
        description="Frequency: 'daily', 'weekly', 'monthly', 'quarterly', 'annual'.",
    )
    constraints: ConstraintsSpec = Field(
        default_factory=ConstraintsSpec,
        description="Weight boundary constraints.",
    )
    signals: SignalSpec = Field(
        default_factory=SignalSpec,
        description="Optional alpha or trend signal filter.",
    )
    volatility_target: VolatilityTargetSpec | None = Field(
        default=None,
        description="Optional volatility targeting overlay.",
    )
    regime: RegimeSpec = Field(
        default_factory=RegimeSpec,
        description="Optional regime-switching risk overlay.",
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Optional research notes, author, tags, or hypothesis.",
    )

    @field_validator("universe")
    @classmethod
    def validate_universe(cls, v: list[str]) -> list[str]:
        cleaned = [sym.strip().upper() for sym in v if sym.strip()]
        if not cleaned:
            raise ValueError("Universe cannot be empty.")
        if len(cleaned) != len(set(cleaned)):
            raise ValueError(f"Universe contains duplicate symbols: {cleaned}")
        return cleaned


def normalize_method(alias: str) -> StrategyMethod:
    """Normalize any supported allocation alias into canonical StrategyMethod."""
    clean = alias.strip().lower()
    if clean in METHOD_ALIASES:
        return METHOD_ALIASES[clean]
    raise ValueError(f"Unknown allocation method alias: {alias}")


def validate_strategy_definition(
    definition: StrategyDefinition | dict[str, Any],
) -> tuple[bool, list[str]]:
    """Perform quantitative feasibility checks on a strategy definition.

    Returns:
        tuple (is_valid, error_messages)
    """
    errors: list[str] = []
    strat: StrategyDefinition
    if isinstance(definition, dict):
        try:
            strat = StrategyDefinition.model_validate(definition)
        except Exception as exc:  # noqa: BLE001
            return False, [f"Schema validation error: {exc}"]
    else:
        strat = definition

    n_assets = len(strat.universe)
    lb = strat.constraints.lower_bounds
    ub = strat.constraints.upper_bounds

    if lb * n_assets > 1.0 + 1e-6:
        errors.append(
            f"Infeasible lower bounds: lower_bounds={lb} across {n_assets} assets "
            f"requires minimum weight sum of {lb * n_assets:.2f} > 1.0."
        )

    if ub * n_assets < 1.0 - 1e-6:
        errors.append(
            f"Infeasible upper bounds: upper_bounds={ub} across {n_assets} assets "
            f"allows maximum weight sum of {ub * n_assets:.2f} < 1.0."
        )

    if lb > ub:
        errors.append(f"lower_bounds ({lb}) cannot exceed upper_bounds ({ub}).")

    canon_method = normalize_method(strat.allocation.type)
    if canon_method == "fixed_allocation":
        fw = strat.allocation.parameters.get("fixed_weights") or strat.allocation.parameters.get("weights")
        if not fw or not isinstance(fw, dict):
            errors.append(
                "fixed_allocation requires 'fixed_weights' (or 'weights') dict in parameters."
            )
        else:
            clean_fw = {k.strip().upper(): float(v) for k, v in fw.items()}
            for sym in clean_fw:
                if sym not in strat.universe:
                    errors.append(
                        f"fixed_weights contains symbol '{sym}' missing "
                        f"from universe {strat.universe}."
                    )
            tot_w = sum(clean_fw.values())
            if abs(tot_w - 1.0) > 0.01:
                errors.append(f"fixed_weights must sum to 1.0, got sum {tot_w:.4f}.")

    return len(errors) == 0, errors


def compile_strategy(definition: StrategyDefinition) -> PortfolioStrategy:
    """Compile declarative StrategyDefinition into executable PortfolioStrategy."""
    valid, errors = validate_strategy_definition(definition)
    if not valid:
        raise ValueError(f"Cannot compile invalid strategy: {'; '.join(errors)}")

    canon_method = normalize_method(definition.allocation.type)
    params = definition.allocation.parameters

    fixed_weights = None
    if canon_method == "fixed_allocation":
        raw_fw = params.get("fixed_weights") or params.get("weights") or {}
        fixed_weights = {k.strip().upper(): float(v) for k, v in raw_fw.items()}

    has_signals = bool(definition.signals and definition.signals.type.lower() != "none")
    has_vol_target = definition.volatility_target is not None
    has_regime = bool(definition.regime and definition.regime.type.lower() != "none")

    if has_signals or has_vol_target or has_regime:
        vt_target = (
            definition.volatility_target.target_volatility
            if definition.volatility_target
            else None
        )
        vt_lookback = (
            definition.volatility_target.lookback_periods
            if definition.volatility_target
            else 21
        )
        vt_leverage = (
            definition.volatility_target.max_leverage
            if definition.volatility_target
            else 1.0
        )
        return SystematicStrategy(
            name=definition.name,
            method=canon_method,
            lookback_periods=definition.allocation.lookback_periods,
            lower_bounds=definition.constraints.lower_bounds,
            upper_bounds=definition.constraints.upper_bounds,
            risk_aversion=float(params.get("risk_aversion", 3.0)),
            risk_free_rate=float(params.get("risk_free_rate", 0.0)),
            cvar_confidence=float(params.get("cvar_confidence", 0.95)),
            target_return=(
                float(definition.constraints.target_return)
                if definition.constraints.target_return is not None
                else None
            ),
            fixed_weights=fixed_weights,
            covariance_estimator=definition.allocation.covariance_estimator,
            signal_type=definition.signals.type,
            signal_parameters=definition.signals.parameters,
            target_volatility=vt_target,
            volatility_lookback=vt_lookback,
            max_leverage=vt_leverage,
            regime_type=definition.regime.type,
            regime_parameters=definition.regime.parameters,
            regime_deleveraging=definition.regime.deleveraging_factor,
        )

    return OptimizationStrategy(
        name=definition.name,
        method=canon_method,
        lookback_periods=definition.allocation.lookback_periods,
        lower_bounds=definition.constraints.lower_bounds,
        upper_bounds=definition.constraints.upper_bounds,
        risk_aversion=float(params.get("risk_aversion", 3.0)),
        risk_free_rate=float(params.get("risk_free_rate", 0.0)),
        cvar_confidence=float(params.get("cvar_confidence", 0.95)),
        target_return=(
            float(definition.constraints.target_return)
            if definition.constraints.target_return is not None
            else None
        ),
        fixed_weights=fixed_weights,
        covariance_estimator=definition.allocation.covariance_estimator,
    )
