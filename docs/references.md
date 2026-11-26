# Références

- BT exécute et comptabilise les ordres. L’adaptateur Portfolio Engine dimensionne les réallocations nettes des frais, puis exploite les historiques de BT. FFN fournit les primitives de performance et les diagnostics de sélection.
- Skfolio fournit les allocations. CVXPY porte la limite globale de turnover et SciPy résout le budget de réallocation après frais. Optuna échantillonne les variantes des recherches TPE.
- [Deflated Sharpe Ratio, Bailey et López de Prado](https://davidhbailey.com/dhbpapers/deflated-sharpe.pdf)
- [Probability of Backtest Overfitting, Bailey et al.](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf)
