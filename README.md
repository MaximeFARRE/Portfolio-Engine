# Portfolio Engine V2

Moteur local de recherche quantitative. Le Strategy Lab simule des allocations long-only, calcule les performances, optimise les poids et les paramètres, et conserve les expériences dans SQLite. Financial Data Engine fournit les séries et les indicateurs de signal.

## Lancer les tests

Placer le dépôt indépendant `financial-data-engine-starter` à côté de celui-ci. La CI utilise sa révision `4c450be2749113c0c6579c8b809cc64ee33c0e03`.

```bash
uv sync --locked --python 3.12
uv run --locked pytest -q
uv run --locked pe --help
```

Sur GitHub, le workflow utilise `FINANCIAL_DATA_ENGINE_READ_TOKEN` pour accéder au dépôt voisin si celui-ci est privé. La variable `FINANCIAL_DATA_ENGINE_REPOSITORY` permet de désigner un autre dépôt contenant la révision requise.

## Exécuter un backtest

L’exemple suppose que `MSCI_WORLD_NET_USD` est déjà disponible localement.

```bash
cat > /tmp/pe-backtest.json <<'JSON'
{
  "initial_weights": {"MSCI_WORLD_NET_USD": 1},
  "start": "2020-01-01",
  "end": "2024-12-31",
  "currency": "USD",
  "allow_index_proxy": true,
  "availability": "assumed_next_session",
  "strategy": {"name": "sma", "frequency": "monthly", "params": {"window": 50}},
  "fee_rate": 0.001
}
JSON
uv run pe backtest /tmp/pe-backtest.json
uv run pe backtest /tmp/pe-backtest.json --details
uv run pe backtest /tmp/pe-backtest.json --save --name "SMA mensuelle"
uv run pe strategies describe sma
```

```python
import json
from pathlib import Path
from portfolio_engine.strategy_lab.analytics import analyze
from portfolio_engine.strategy_lab.backtest import run_backtest

config = json.loads(Path("/tmp/pe-backtest.json").read_text())
result = run_backtest(**config)
print(analyze(result).metrics)
```

## Points d’entrée

| CLI | Python | Configuration |
|---|---|---|
| `backtest` | `backtest.run_backtest` | Univers, dates, devise, stratégie ou décisions, frais et benchmark |
| `analytics` | `analytics.compare` | `runs` et, en option, `benchmarks`. Chacun est un dictionnaire de configurations de backtest |
| `optimize` | `optimization.optimize`, `historical_backtest` | `mode` valant `single` ou `historical`, actifs, méthode et contraintes |
| `strategy-search` | `strategy_optimization.search_strategies` | `base_config`, `space`, `periods`, objectifs et contraintes |
| `validate` | `validation.validate_strategy` | Même étude, avec options de walk-forward, stress, sensibilité, bootstrap, DSR et PBO |
| `experiments` | `runs.ExperimentStore` | `list`, `show`, `compare`, `export`, `rerun`, `delete` |

Les fonctions métier sont dans `portfolio_engine.strategy_lab`. Les commandes de calcul renvoient un résumé JSON. `--details` renvoie les séries et les essais. `--save` stocke les résultats complets et renvoie un identifiant. Utiliser `pe experiments show ID` pour récupérer les résultats stockés. `pe strategy config.json` enregistre un brouillon.

## Étude chronologique

En Python, à la suite du backtest ci-dessus :

```python
from portfolio_engine.strategy_lab.strategy_optimization import search_strategies

base = {key: value for key, value in config.items() if key not in {"start", "end"}}
periods = {
    "research": ["2020-01-01", "2021-12-31"],
    "validation": ["2022-01-01", "2023-12-31"],
    "test": ["2024-01-01", "2024-12-31"],
}
study = search_strategies(base, {"strategy.params.window": [20, 50, 100]},
                          periods, protocol="world-sma")
print(study["selected"])
```

Utiliser le même nom de `protocol` pendant tous les essais d’une même recherche. Son test final reste fermé par défaut. `evaluate_test=True` pour la recherche ou `evaluate_final=True` pour la validation le consomme avant la première lecture. L’état est partagé entre Python et la CLI, y compris sans `--save`. Le registre utilise `PORTFOLIO_ENGINE_EXPERIMENTS_DB` ou `~/.portfolio_engine/experiments.db`. Voir les [conventions financières](docs/financial-conventions.md) et le [contrat de données](docs/data-contract.md).
