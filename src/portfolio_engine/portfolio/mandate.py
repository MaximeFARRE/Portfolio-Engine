"""Institutional Mandate, UCITS (OPCVM) Compliance and Drift Analytics.

Implements European regulatory UCITS investment rules (Directive 2009/65/EC),
mandate allocation boundaries, cash buffers, and portfolio drift tracking.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
from math import isclose, isfinite
from typing import Literal


class UcitsMode(str, Enum):
    """UCITS regulatory regime mode."""

    DISABLED = "disabled"
    ETF_CIS = "etf_cis"  # Fund-of-Funds / ETF regime (max 20% per collective investment scheme)
    STANDARD_5_10_40 = "standard_5_10_40"  # Transferable securities rule (max 10% per issuer, sum > 5% <= 40%)


class ComplianceSeverity(str, Enum):
    """Severity of a compliance evaluation."""

    INFO = "info"
    WARNING = "warning"
    BREACH = "breach"


@dataclass(frozen=True, slots=True)
class ComplianceRuleResult:
    """Individual rule evaluation outcome."""

    rule_name: str
    passed: bool
    severity: ComplianceSeverity
    current_value: float
    threshold_value: float
    message: str
    affected_symbols: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ComplianceReport:
    """Consolidated compliance status for a portfolio allocation."""

    is_compliant: bool
    has_warnings: bool
    rules_checked: int
    breaches: tuple[ComplianceRuleResult, ...]
    warnings: tuple[ComplianceRuleResult, ...]
    info: tuple[ComplianceRuleResult, ...]
    summary: str


@dataclass(frozen=True, slots=True)
class MandateRules:
    """Investment Policy Statement (IPS) and regulatory compliance rules."""

    ucits_mode: UcitsMode = UcitsMode.ETF_CIS
    max_single_weight: float = 0.20  # 20% for ETF funds, 10% for direct equities
    min_cash_pct: float = 0.02  # 2% minimum cash buffer
    max_cash_pct: float = 0.25  # 25% maximum cash buffer
    max_equity_pct: float | None = None
    min_equity_pct: float | None = None
    max_fixed_income_pct: float | None = None
    min_fixed_income_pct: float | None = None
    target_volatility: float | None = None
    max_volatility: float | None = None
    max_drawdown_limit: float | None = None
    drift_tolerance_pct: float = 0.03  # 3% absolute tolerance before rebalance trigger


@dataclass(frozen=True, slots=True)
class MandateDrift:
    """Drift calculation for an individual asset relative to target allocation."""

    symbol: str
    target_weight: float
    current_weight: float
    drift_pct: float
    is_exceeded: bool
    rebalance_direction: Literal["BUY", "SELL", "HOLD"]


def check_ucits_compliance(
    weights: Mapping[str, float],
    mode: UcitsMode = UcitsMode.ETF_CIS,
) -> list[ComplianceRuleResult]:
    """Verify UCITS diversification constraints on a normalized weight distribution.

    Parameters:
        weights: Dictionary of asset tickers to portfolio weights (must sum to ~1.0).
                 'CASH' or cash equivalents are excluded from single-issuer risk limits.
        mode: UcitsMode.ETF_CIS (20% cap) or UcitsMode.STANDARD_5_10_40 (5/10/40 rule).

    Returns:
        List of ComplianceRuleResult detailing any violations.
    """
    if mode == UcitsMode.DISABLED:
        return []

    results: list[ComplianceRuleResult] = []

    # Filter out cash for single-issuer exposure limits
    risky_weights = {
        s: float(w) for s, w in weights.items() if s.upper() not in {"CASH", "USD", "EUR"}
    }

    if mode == UcitsMode.ETF_CIS:
        # UCITS Collective Investment Schemes (ETF): max 20% per ETF/fund
        max_limit = 0.20
        over_etf = [
            (s, w) for s, w in risky_weights.items() if w > max_limit + 1e-5
        ]
        if over_etf:
            highest_sym, highest_w = max(over_etf, key=lambda x: x[1])
            results.append(
                ComplianceRuleResult(
                    rule_name="UCITS_ETF_20_PERCENT_CAP",
                    passed=False,
                    severity=ComplianceSeverity.BREACH,
                    current_value=highest_w,
                    threshold_value=max_limit,
                    message=(
                        f"Dépassement du plafond UCITS ETF de 20% : "
                        f"{', '.join(f'{s} ({w:.1%})' for s, w in over_etf)}"
                    ),
                    affected_symbols=tuple(s for s, _ in over_etf),
                )
            )
        else:
            results.append(
                ComplianceRuleResult(
                    rule_name="UCITS_ETF_20_PERCENT_CAP",
                    passed=True,
                    severity=ComplianceSeverity.INFO,
                    current_value=max(risky_weights.values()) if risky_weights else 0.0,
                    threshold_value=max_limit,
                    message="Toutes les lignes respectent le plafond UCITS ETF de 20%.",
                )
            )

    elif mode == UcitsMode.STANDARD_5_10_40:
        # 1. 10% single issuer hard ceiling
        max_limit = 0.10
        over_10 = [
            (s, w) for s, w in risky_weights.items() if w > max_limit + 1e-5
        ]
        if over_10:
            highest_sym, highest_w = max(over_10, key=lambda x: x[1])
            results.append(
                ComplianceRuleResult(
                    rule_name="UCITS_5_10_40_SINGLE_ISSUER_10PCT",
                    passed=False,
                    severity=ComplianceSeverity.BREACH,
                    current_value=highest_w,
                    threshold_value=max_limit,
                    message=(
                        f"Dépassement du plafond UCITS 10% par émetteur : "
                        f"{', '.join(f'{s} ({w:.1%})' for s, w in over_10)}"
                    ),
                    affected_symbols=tuple(s for s, _ in over_10),
                )
            )
        else:
            results.append(
                ComplianceRuleResult(
                    rule_name="UCITS_5_10_40_SINGLE_ISSUER_10PCT",
                    passed=True,
                    severity=ComplianceSeverity.INFO,
                    current_value=max(risky_weights.values()) if risky_weights else 0.0,
                    threshold_value=max_limit,
                    message="Aucun émetteur ne dépasse le plafond de 10%.",
                )
            )

        # 2. 40% aggregate cap for holdings between 5% and 10%
        between_5_and_10 = [
            (s, w) for s, w in risky_weights.items() if w > 0.05 + 1e-5
        ]
        sum_between_5_and_10 = sum(w for _, w in between_5_and_10)
        max_aggregate = 0.40
        if sum_between_5_and_10 > max_aggregate + 1e-5:
            results.append(
                ComplianceRuleResult(
                    rule_name="UCITS_5_10_40_AGGREGATE_40PCT",
                    passed=False,
                    severity=ComplianceSeverity.BREACH,
                    current_value=sum_between_5_and_10,
                    threshold_value=max_aggregate,
                    message=(
                        f"Violation de la règle UCITS 40% : la somme des positions > 5% "
                        f"atteint {sum_between_5_and_10:.1%} (max 40.0%). "
                        f"Lignes concernées : {', '.join(f'{s} ({w:.1%})' for s, w in between_5_and_10)}"
                    ),
                    affected_symbols=tuple(s for s, _ in between_5_and_10),
                )
            )
        else:
            results.append(
                ComplianceRuleResult(
                    rule_name="UCITS_5_10_40_AGGREGATE_40PCT",
                    passed=True,
                    severity=ComplianceSeverity.INFO,
                    current_value=sum_between_5_and_10,
                    threshold_value=max_aggregate,
                    message=(
                        f"Règle UCITS 40% respectée : somme des positions > 5% = {sum_between_5_and_10:.1%} <= 40.0%."
                    ),
                )
            )

    return results


def check_mandate_compliance(
    weights: Mapping[str, float],
    rules: MandateRules,
    asset_classes: Mapping[str, str] | None = None,
) -> ComplianceReport:
    """Evaluate full mandate and regulatory compliance on target or live portfolio weights.

    Parameters:
        weights: Mapping of symbols to weights. Must sum to approximately 1.0.
        rules: MandateRules specification.
        asset_classes: Optional mapping of symbol to asset class ('equity', 'fixed_income', 'commodity', 'cash').

    Returns:
        Consolidated ComplianceReport.
    """
    all_results: list[ComplianceRuleResult] = []

    # 1. Long-only & Sum to 1 check
    tot_weight = sum(weights.values())
    if not isclose(tot_weight, 1.0, abs_tol=1e-4):
        all_results.append(
            ComplianceRuleResult(
                rule_name="WEIGHTS_SUM_TO_ONE",
                passed=False,
                severity=ComplianceSeverity.BREACH,
                current_value=tot_weight,
                threshold_value=1.0,
                message=f"La somme des pondérations ({tot_weight:.4f}) diffère de 100.0%.",
            )
        )

    negative_weights = [(s, w) for s, w in weights.items() if w < -1e-5]
    if negative_weights:
        all_results.append(
            ComplianceRuleResult(
                rule_name="LONG_ONLY_NO_SHORTING",
                passed=False,
                severity=ComplianceSeverity.BREACH,
                current_value=min(w for _, w in negative_weights),
                threshold_value=0.0,
                message=(
                    f"Positions courtes non autorisées : "
                    f"{', '.join(f'{s} ({w:.1%})' for s, w in negative_weights)}"
                ),
                affected_symbols=tuple(s for s, _ in negative_weights),
            )
        )

    # 2. Cash buffer checks
    cash_weight = float(weights.get("CASH", 0.0) or weights.get("EUR", 0.0) or weights.get("USD", 0.0))
    if cash_weight < rules.min_cash_pct - 1e-5:
        all_results.append(
            ComplianceRuleResult(
                rule_name="MINIMUM_CASH_BUFFER",
                passed=False,
                severity=ComplianceSeverity.WARNING,
                current_value=cash_weight,
                threshold_value=rules.min_cash_pct,
                message=(
                    f"Poche de liquidité insuffisante : {cash_weight:.1%} "
                    f"(minimum requis : {rules.min_cash_pct:.1%})."
                ),
                affected_symbols=("CASH",),
            )
        )
    if cash_weight > rules.max_cash_pct + 1e-5:
        all_results.append(
            ComplianceRuleResult(
                rule_name="MAXIMUM_CASH_BUFFER",
                passed=False,
                severity=ComplianceSeverity.WARNING,
                current_value=cash_weight,
                threshold_value=rules.max_cash_pct,
                message=(
                    f"Sous-investissement / excès de cash : {cash_weight:.1%} "
                    f"(maximum autorisé : {rules.max_cash_pct:.1%})."
                ),
                affected_symbols=("CASH",),
            )
        )

    # 3. UCITS checks
    ucits_results = check_ucits_compliance(weights, mode=rules.ucits_mode)
    all_results.extend(ucits_results)

    # 4. Asset class limits (if mapping provided)
    if asset_classes:
        class_weights: dict[str, float] = {}
        for sym, w in weights.items():
            cls = asset_classes.get(sym, "other").lower()
            class_weights[cls] = class_weights.get(cls, 0.0) + float(w)

        # Equity checks
        eq_w = class_weights.get("equity", 0.0)
        if rules.max_equity_pct is not None and eq_w > rules.max_equity_pct + 1e-5:
            all_results.append(
                ComplianceRuleResult(
                    rule_name="MAX_EQUITY_EXPOSURE",
                    passed=False,
                    severity=ComplianceSeverity.BREACH,
                    current_value=eq_w,
                    threshold_value=rules.max_equity_pct,
                    message=f"Plafond d'exposition Actions dépassé : {eq_w:.1%} (max {rules.max_equity_pct:.1%}).",
                )
            )
        if rules.min_equity_pct is not None and eq_w < rules.min_equity_pct - 1e-5:
            all_results.append(
                ComplianceRuleResult(
                    rule_name="MIN_EQUITY_EXPOSURE",
                    passed=False,
                    severity=ComplianceSeverity.WARNING,
                    current_value=eq_w,
                    threshold_value=rules.min_equity_pct,
                    message=f"Exposition Actions sous le seuil du mandat : {eq_w:.1%} (min {rules.min_equity_pct:.1%}).",
                )
            )

        # Fixed income checks
        fi_w = class_weights.get("fixed_income", 0.0)
        if rules.max_fixed_income_pct is not None and fi_w > rules.max_fixed_income_pct + 1e-5:
            all_results.append(
                ComplianceRuleResult(
                    rule_name="MAX_FIXED_INCOME_EXPOSURE",
                    passed=False,
                    severity=ComplianceSeverity.BREACH,
                    current_value=fi_w,
                    threshold_value=rules.max_fixed_income_pct,
                    message=f"Plafond Obligations dépassé : {fi_w:.1%} (max {rules.max_fixed_income_pct:.1%}).",
                )
            )
        if rules.min_fixed_income_pct is not None and fi_w < rules.min_fixed_income_pct - 1e-5:
            all_results.append(
                ComplianceRuleResult(
                    rule_name="MIN_FIXED_INCOME_EXPOSURE",
                    passed=False,
                    severity=ComplianceSeverity.WARNING,
                    current_value=fi_w,
                    threshold_value=rules.min_fixed_income_pct,
                    message=f"Exposition Obligations sous le seuil du mandat : {fi_w:.1%} (min {rules.min_fixed_income_pct:.1%}).",
                )
            )

    breaches = tuple(r for r in all_results if not r.passed and r.severity == ComplianceSeverity.BREACH)
    warnings = tuple(r for r in all_results if not r.passed and r.severity == ComplianceSeverity.WARNING)
    info = tuple(r for r in all_results if r.passed)

    is_compliant = len(breaches) == 0
    has_warnings = len(warnings) > 0

    if not is_compliant:
        summary = f"NON CONFORME : {len(breaches)} violation(s) de mandat/UCITS détectée(s)."
    elif has_warnings:
        summary = f"CONFORME AVEC ALERTES : {len(warnings)} avertissement(s) de dérive ou liquidité."
    else:
        summary = "CONFORME : Toutes les règles de mandat et contraintes UCITS sont respectées."

    return ComplianceReport(
        is_compliant=is_compliant,
        has_warnings=has_warnings,
        rules_checked=len(all_results),
        breaches=breaches,
        warnings=warnings,
        info=info,
        summary=summary,
    )


def compute_portfolio_drift(
    current_weights: Mapping[str, float],
    target_weights: Mapping[str, float],
    tolerance_pct: float = 0.03,
) -> list[MandateDrift]:
    """Calculate asset-by-asset allocation drift against target mandate weights.

    Parameters:
        current_weights: Live observed portfolio weights.
        target_weights: Mandate strategic target weights.
        tolerance_pct: Maximum allowed absolute difference before triggering a rebalance alert.

    Returns:
        List of MandateDrift per asset, sorted by absolute drift descending.
    """
    all_symbols = set(current_weights.keys()).union(target_weights.keys())
    drifts: list[MandateDrift] = []

    for sym in sorted(all_symbols):
        cur_w = float(current_weights.get(sym, 0.0))
        tgt_w = float(target_weights.get(sym, 0.0))
        diff = cur_w - tgt_w
        is_exceeded = abs(diff) > tolerance_pct + 1e-5

        if diff > tolerance_pct + 1e-5:
            rebal_dir: Literal["BUY", "SELL", "HOLD"] = "SELL"
        elif diff < -tolerance_pct - 1e-5:
            rebal_dir = "BUY"
        else:
            rebal_dir = "HOLD"

        drifts.append(
            MandateDrift(
                symbol=sym,
                target_weight=tgt_w,
                current_weight=cur_w,
                drift_pct=diff,
                is_exceeded=is_exceeded,
                rebalance_direction=rebal_dir,
            )
        )

    return sorted(drifts, key=lambda d: abs(d.drift_pct), reverse=True)
