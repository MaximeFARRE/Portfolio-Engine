# Declarative Strategy Specification Schema

This document specifies the declarative JSON schema for configuring portfolio strategies in **Portfolio Engine** via the MCP tools `create_strategy`, `validate_strategy`, and `clone_strategy`.

---

## 1. Top-Level Strategy Specification

```json
{
  "name": "Global Multi-Asset Risk Parity",
  "universe": ["SPY", "TLT", "GLD", "EEM"],
  "allocation": {
    "type": "equal_risk_contribution",
    "covariance_estimator": "ledoit_wolf",
    "lookback_periods": 252,
    "parameters": {}
  },
  "constraints": {
    "lower_bounds": 0.05,
    "upper_bounds": 0.50,
    "target_return": null
  },
  "rebalance": "monthly",
  "metadata": {
    "author": "Autonomous Quant Agent",
    "mandate": "Long-only all-weather balance"
  }
}
```

### Schema Fields:

| Field | Type | Required | Default | Description |
| :--- | :---: | :---: | :---: | :--- |
| `name` | string | **Yes** | - | Human-readable name. Must be unique. |
| `universe` | list[string] | **Yes** | - | List of ticker symbols (min 1 for fixed, min 2 for optimizers). |
| `allocation` | object | **Yes** | `equal_weight` | Allocation model specifications. |
| `constraints`| object | No | `lb=0.0, ub=1.0` | Lower/upper bounds per asset and linear targets. |
| `rebalance` | string | No | `"monthly"` | Frequency: `"daily"`, `"weekly"`, `"monthly"`, `"quarterly"`, `"annual"`. |
| `metadata` | object | No | `{}` | Arbitrary dictionary for tags, notes, or author info. |

---

## 2. Allocation Types & Parameters

The engine supports 8 mathematical optimization algorithms via standard aliases:

### 1. Equal Weight (`"equal_weight"` or `"1/n"`)
- **Description**: $w_i = \frac{1}{N}$. Classic naive diversification benchmark.
- **Parameters**: None.

### 2. Equal Risk Contribution (`"erc"` or `"equal_risk_contribution"`)
- **Description**: Solves $\min \sum_i \sum_j (w_i (\Sigma w)_i - w_j (\Sigma w)_j)^2$ so each asset contributes identically to total portfolio volatility.
- **Parameters**:
  - `covariance_estimator`: `"ledoit_wolf"`, `"sample"`, or `"ewma"` (default: `"ledoit_wolf"`).
  - `lookback_periods`: Observation days (default: 252).

### 3. Hierarchical Risk Parity (`"hrp"` or `"hierarchical_risk_parity"`)
- **Description**: Machine-learning quasi-diagonalization and tree clustering on return correlations (Marcos Lopez de Prado). Avoids covariance matrix inversion.
- **Parameters**:
  - `covariance_estimator`: `"ledoit_wolf"` or `"sample"`.
  - `lookback_periods`: Lookback window in trading days.

### 4. Minimum Variance (`"min_var"` or `"minimum_variance"`)
- **Description**: Solves $\min w^T \Sigma w$ subject to linear bounds and budget $\sum w_i = 1$.
- **Parameters**:
  - `covariance_estimator`: `"ledoit_wolf"` (recommended), `"sample"`, or `"ewma"`.
  - `lookback_periods`: Days of history (e.g. 252).

### 5. Maximum Sharpe Ratio (`"max_sharpe"` or `"maximum_sharpe"`)
- **Description**: Maximizes $\frac{w^T \mu - r_f}{\sqrt{w^T \Sigma w}}$.
- **Parameters**:
  - `parameters.risk_free_rate`: Annualized risk-free rate (e.g. `0.02` for 2%).

### 6. Maximum Diversification (`"max_div"` or `"maximum_diversification"`)
- **Description**: Maximizes the Diversification Ratio $DR(w) = \frac{w^T \sigma}{\sqrt{w^T \Sigma w}}$ (Choueifaty & Coignard).
- **Parameters**:
  - `covariance_estimator`: `"ledoit_wolf"` or `"sample"`.

### 7. Minimum CVaR (`"min_cvar"` or `"minimum_cvar"`)
- **Description**: Convex optimization minimizing Expected Shortfall / Conditional Value at Risk at a given confidence level.
- **Parameters**:
  - `parameters.confidence`: Tail confidence level (default: `0.95`).

### 8. Fixed Allocation (`"fixed"` or `"fixed_allocation"`)
- **Description**: Static predefined weights rebalanced periodically.
- **Parameters**:
  - `parameters.weights`: Dictionary mapping symbol to weight, summing to 1.0 (e.g., `{"SPY": 0.60, "TLT": 0.40}`).

---

## 3. Mathematical Feasibility Constraints

Before registering or compiling a strategy, the engine enforces strict linear algebra checks:

1. **Bounds Feasibility**:
   $$\sum_{i=1}^N \text{lower\_bounds}_i \le 1.0 \le \sum_{i=1}^N \text{upper\_bounds}_i$$
   If this condition is violated (e.g. $\text{lower\_bounds} = 0.40$ across 3 assets, $\sum lb = 1.20$), the engine rejects the strategy immediately with `CONSTRAINTS_INFEASIBLE`.

2. **Fixed Allocation Weights Sum**:
   $$\left|\sum_{i=1}^N w_i - 1.0\right| \le 10^{-4}$$

3. **Universe Consistency**:
   All symbols in `universe` must exist or be registered before compilation.

---

## 4. Prompt Engineering Templates for Agents

### Creating a Risk Parity Strategy
```json
{
  "name": "Defensive All-Weather ERC",
  "universe": ["SPY", "TLT", "GLD", "VNQ"],
  "allocation": {
    "type": "erc",
    "covariance_estimator": "ledoit_wolf",
    "lookback_periods": 252
  },
  "constraints": {
    "lower_bounds": 0.05,
    "upper_bounds": 0.45
  },
  "rebalance": "monthly"
}
```

### Creating a Classic 60/40 Fixed Allocation
```json
{
  "name": "Classic 60-40 Benchmark",
  "universe": ["SPY", "TLT"],
  "allocation": {
    "type": "fixed",
    "parameters": {
      "weights": {
        "SPY": 0.60,
        "TLT": 0.40
      }
    }
  },
  "rebalance": "quarterly"
}
```
