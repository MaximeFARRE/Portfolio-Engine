# Architecture

Le Strategy Lab est un monolithe Python. `portfolio_engine.data` réexporte les lectures de Financial Data Engine et qualifie les champs utilisés. `strategies.generate_targets` calcule les allocations cibles. `backtest.run_backtest` exécute ces cibles avec BT. `analytics` définit les statistiques et `optimization` adapte Skfolio. La recherche et la validation partagent ces fonctions et réutilisent le même panneau de données.

`runs.execute` adapte les configurations JSON aux fonctions métier. `runs.ExperimentStore` conserve configurations, résultats compressés, versions, empreintes et état des tests finaux. `cli.main` assemble les commandes et la sortie. `api` expose ces mêmes opérations via FastAPI sur la boucle locale. `api_models` type les configurations HTTP et borne la charge avant le calcul. Les conventions financières restent dans le moteur.

Pour ajouter une stratégie, compléter sa définition dans `strategies._FAMILIES` et sa règle dans `generate_targets`. Réutiliser les indicateurs de Financial Data Engine. Les cas de provenance particuliers, comme les ETF à levier, sont contrôlés à l’entrée du backtest. Pour une nouvelle méthode d’allocation, partir de `optimization.optimize_returns`.

## Interface et nouveaux modules

- **Découpage par domaine.** Chaque nouveau module du terminal (ex. macro/marchés, suivi live) vit dans un dossier dédié côté backend (`src/portfolio_engine/<module>`) et côté frontend (`frontend/src/modules/<module>`), sans couplage entre modules.
- **Contrats typés de bout en bout.** Toute nouvelle option traverse toute la chaîne en une fois (moteur, `api_models`, régénération de `frontend/src/api/schema.d.ts` via `npm run api:types`, tests). Pour les nouveaux endpoints, déclarer des modèles Pydantic de réponse typés plutôt que `JsonObject` générique afin d’éviter le parsing défensif côté React.
- **Indicateurs et graphes maison pilotés par le backend.** Les vues macro, quant et indicateurs personnalisés sont définis en Python via un contrat de panneau uniforme (titre, KPIs, séries, tableau optionnel) et affichés par un moteur de grille unique côté React : ajouter un indicateur ne doit pas nécessiter de nouveau composant UI.
- **Frontend léger et maintenable.** Garder les fichiers `.tsx` sous ~400 lignes en séparant formulaire, affichage et logique pure (`model.ts`). Mutualiser les primitives répétées (chargement/annulation/debounce, helpers de graphiques, tableaux), regrouper l’état d’un formulaire dans un seul objet plutôt que multiplier les `useState`, et réutiliser les classes de layout de `frontend/src/styles/app.css` sans ajouter de framework CSS ou de gestionnaire d’état externe.
