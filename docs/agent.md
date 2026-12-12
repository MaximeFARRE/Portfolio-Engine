# Utilisation par un agent

Les commandes utilisent Financial Data Engine localement et le registre `PORTFOLIO_ENGINE_EXPERIMENTS_DB` ou `~/.portfolio_engine/experiments.db`. Elles n'actualisent pas les données. La CLI et Python suffisent pour un agent local ; l'API HTTP existante sert les clients distants locaux et l'interface. Aucun serveur MCP supplémentaire n'est requis.

## Découvrir et vérifier

```bash
pe data search "bond" --limit 20             # séries enregistrées
pe data search "bond" --catalog --limit 20   # catalogue, pas nécessairement chargé
pe data inspect SERIE_A SERIE_B --currency USD --allow-index-proxy
pe experiments preflight etude.json
```

`inspect` reprend les règles de qualification utilisées par le moteur et ne lit pas les valeurs. Ses bornes et alertes décrivent **l'historique complet stocké** ; elles ne prouvent ni couverture sur une période précise, ni qualité des ajustements, ni conformité du calendrier. Une série absente ou non qualifiée est signalée individuellement. Les contrôles du moteur restent obligatoires au lancement.

`preflight` lit `periods`, `protocol` et `base_config.warmup_start` dans une configuration de recherche ou validation. Il ne lit aucun prix et ne modifie pas le registre. Il signale notamment les périodes consommées, le développement enregistré et les tests scellés non consommés que le développement rendrait inutilisables. C'est un instantané : les protections sont de nouveau vérifiées à l'exécution et à l'ouverture. Les autres registres et les consultations non enregistrées sont inconnus.

## Calculer et consulter sans relancer

Exemple de configuration d'allocation, avec identifiants fictifs à remplacer par des séries enregistrées :

```json
{
  "base_config": {"initial_weights": {"A": 0.5, "B": 0.5}, "currency": "USD", "rebalance": "quarterly"},
  "periods": {"research": ["2010-01-01", "2014-12-31"], "validation": ["2015-01-01", "2017-12-31"], "test": ["2018-01-01", "2019-12-31"]},
  "allocation": {"step": 0.05},
  "search": {"method": "grid", "objectives": ["cagr", "volatility"]},
  "profiles": {"prudent": {"objective": "cagr", "constraints": [{"metric": "volatility", "op": "<=", "value": 0.1}]}},
  "protocol": "exemple"
}
```

Ce format est celui de `validate` ; voir les [conventions financières](financial-conventions.md) pour les bornes d'actifs et de classes. Construire les benchmarks avec le moteur existant et prévoir leur sélection avant le test final.

```bash
pe validate etude.json --save --name "Étude"
pe experiments list --kind validate --limit 10
pe experiments show ID --summary
pe experiments trials ID --status complete --sort cagr --limit 10
pe experiments trials ID --profile prudent --sort cagr --metrics cagr,volatility,max_drawdown
pe experiments export ID --output resultats.json
```

Les essais sont filtrés à partir du résultat enregistré, sans relancer BT ni Optuna. Le filtre de profil utilise les contraintes déclarées, sur **les deux périodes** ; le tri suit le sens du critère et porte par défaut sur la validation. `versions_match` compare l'environnement actuel à celui de l'expérience. Les résultats complets et les historiques restent disponibles avec `show ID` ou l'export ; l'export refuse d'écraser un fichier existant.

Pour figer des essais d'une validation d'allocations, enregistrer un objet JSON tel que `{"prudent": 12, "dynamique": 24}` dans un fichier, puis :

```bash
pe experiments freeze-profiles ID selections.json
```

La sélection utilise les essais sauvegardés ; le moteur vérifie les contraintes, versions et empreintes puis recalcule les seuls historiques sélectionnés. Tous les profils déclarés doivent être présents. Les validations figées séparément ne peuvent pas être ouvertes séparément sur une même période finale : la première ouverture consomme la période pour le registre entier. Aucun outil présenté ici n'ouvre automatiquement le test final.

En Python, les mêmes opérations sont disponibles avec `portfolio_engine.data.inspect_market` et `ExperimentStore.preflight`, `trials`, `freeze_profiles` et `export`. Les conventions et limites de l'étude restent celles du [contrat de données](data-contract.md) et des [conventions financières](financial-conventions.md).

Les validations figées vérifient l'empreinte de tout le paquet Python et les versions des dépendances. Après une modification du code, les consulter reste possible, mais leur ouverture exige l'environnement d'origine. Une copie de code ne suffit pas si les dépendances ou données ont changé ; ne pas désactiver ces vérifications.

## Portefeuilles Live (CLI)

Les portefeuilles live utilisent `PORTFOLIO_ENGINE_LIVE_DB` ou `~/.portfolio_engine/live_portfolios.db` :

```bash
pe live list [--type classic|benchmarked|profiled] [--lineup NOM] [--status active|archived]
pe live show ID
pe live create config.json
pe live refresh [--as-of YYYY-MM-DD] [--ids ID1 ID2]
pe live rebalance ID arbitrage.json
pe live delete ID
```

Un rafraîchissement ciblé sur une poche (`sleeve`) propage automatiquement le recalcul aux portefeuilles parents actifs dans le DAG et convertit les devises via les taux quotidiens BCE documentés. Les arbitrages live refusent les dates rétroactives.

## Serveur MCP local (`pe-mcp`)

Pour connecter directement un agent IA (Antigravity, Claude, Codex…) aux moteurs Data, Terminal, Strategy Lab et Live sans passer par la CLI :

```bash
uv run --locked pe-mcp
```

Le serveur expose les outils en lecture/recherche (`search_series`, `inspect_series`, `get_terminal_view`, `get_terminal_indicator`, `run_lab`, `list_experiments`, `query_experiment_trials`, `list_live_portfolios`, `get_live_portfolio`, `get_live_composition`, `evaluate_live_signals`) et deux actions de proposition (`propose_live_rebalance`, `promote_experiment`). Par invariant de sécurité, **aucun outil MCP n'exécute directement un arbitrage Live ni n'ouvre un test final scellé** : l'humain reste seul décisionnaire dans l'interface locale.
