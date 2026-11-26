# Architecture

Le Strategy Lab est un monolithe Python. `portfolio_engine.data` réexporte les lectures de Financial Data Engine et qualifie les champs utilisés. `strategies.generate_targets` calcule les allocations cibles. `backtest.run_backtest` exécute ces cibles avec BT. `analytics` définit les statistiques et `optimization` adapte Skfolio. La recherche et la validation partagent ces fonctions et réutilisent le même panneau de données.

`runs.execute` adapte les configurations JSON aux fonctions métier. `runs.ExperimentStore` conserve configurations, résultats compressés, versions, empreintes et état des tests finaux. `cli.main` assemble les commandes et la sortie. `api` expose ces mêmes opérations via FastAPI sur la boucle locale. `api_models` type les configurations HTTP et borne la charge avant le calcul. Les conventions financières restent dans le moteur.

Pour ajouter une stratégie, compléter sa définition dans `strategies._FAMILIES` et sa règle dans `generate_targets`. Réutiliser les indicateurs de Financial Data Engine. Les cas de provenance particuliers, comme les ETF à levier, sont contrôlés à l’entrée du backtest. Pour une nouvelle méthode d’allocation, partir de `optimization.optimize_returns`.
