# Architecture

## Principes et décisions
- Monolithe modulaire, organisé par fonctionnalité, avec un backend Python et une interface web. Pas de microservices, bus d'événements, système de plugins dynamique ni orchestrateur d'agents initialement.
- Financial Data Engine reste indépendant. Une frontière unique donne accès à ses lectures et délègue l'actualisation à son interface publique ; voir [contrat](data-contract.md).
- Une même fonction métier sert à Python, CLI, API HTTP et éventuellement MCP. Le stockage et la présentation ne décident pas des règles financières.
- Le Strategy Lab est le seul module métier initial. Ajouter les autres à la demande, sans fichiers vides ni abstractions anticipées.

## Flux
```text
Financial Data Engine (lecture et actualisation déléguées)
          ↓
  adaptation des données
          ↓
  stratégie → allocation cible → simulation → résultats
               ↑                    ↓
       optimisation            statistiques / validation
                                    ↓
                           historique des runs
                                    ↑
           Python / CLI / API HTTP / futur MCP
                            ↑
                         interface web (via API)
```
La stratégie ne connaît ni HTTP ni stockage. Le moteur ne connaît pas la formule du signal. L'optimisation réutilise le même moteur de simulation, sauf accélération explicitement vérifiée contre lui. L'interface web appelle uniquement l'API.

## Organisation cible (progressive)
```text
src/portfolio_engine/
  data.py                   # frontière Financial Data Engine
  strategy_lab/
    models.py               # contrats typés
    strategies.py           # familles et paramètres
    backtest.py             # simulation / adaptation du moteur
    analytics.py            # statistiques
    optimization.py         # allocation et recherche de paramètres
    validation.py           # évaluation hors échantillon
    runs.py                 # sauvegarde et lecture des expériences
  api.py                    # assemblage HTTP
  cli.py                    # commandes fines
frontend/src/
  features/strategy-lab/
  components/               # uniquement le partagé réel
  app/                      # navigation, composition
examples/                   # configurations et exemples exécutables
research/                   # expériences isolées, si nécessaire
tests/                      # tests métier et intégration
docs/
AGENTS.md
README.md
pyproject.toml
uv.lock
```
Ce plan est indicatif : créer seulement les fichiers nécessaires à l'étape en cours. Transformer un fichier en package si ses responsabilités deviennent réellement distinctes. Les routes et commandes peuvent être réparties par module si l'application grandit ; aucun fichier central ne doit devenir une seconde couche métier.

## Contrats publics (cibles à valider)
- `StrategySpec` : identifiant de famille, version, univers, paramètres, contraintes et cadence de décision.
- `BacktestSpec` : période, devise, benchmark, règles d'exécution, frais, taux sans risque et référence de données.
- `TargetWeights` : allocations cibles datées, calculées à partir de données disponibles à la décision. L'état du portefeuille peut être fourni si nécessaire ; pas d'accès aux données futures.
- `RunResult` : identifiant, spécification résolue, provenance, performance, allocations, transactions, métriques et avertissements. Les sorties volumineuses sont référencées, non systématiquement incluses.
- `ExperimentSpec` / `ExperimentResult` : objectifs, espace de recherche, protocole temporel, essais et résultats, y compris échecs.

Les noms ci-dessus ne sont pas une API existante. Utiliser des modèles typés et un schéma généré à partir de ces modèles. Ne pas recopier manuellement les mêmes définitions dans trois langages. Utiliser une interface stable pour les séries et leurs identifiants.

## Accès agents et interface
CLI avant MCP : commandes découvrables avec `--help`, sortie JSON compacte, erreurs explicites et codes de retour non nuls en cas d'échec. Une expérience renvoie un identifiant et un résumé ; les séries détaillées sont accessibles sur demande. Aucun agent n'a besoin de modifier le code pour exécuter une stratégie existante.

Exemples de commandes envisagées (à documenter dans README après implémentation) : `pe strategies list`, `pe strategies describe momentum`, `pe backtest run config.json`, `pe results show RUN_ID`, `pe results compare A B`, `pe optimize run config.json`. Le futur MCP délègue aux fonctions publiques, sans logique ni persistance propres.

## Stockage et exécution
SQLite pour configurations et métadonnées de runs si la persistance est nécessaire ; Parquet pour sorties volumineuses si justifié. Un run terminé est immuable ; une relance crée un nouvel identifiant. Écritures atomiques ou transactionnelles, échecs visibles. Pas de duplication de la base financière. Commencer par l'exécution synchrone ; introduire une exécution asynchrone locale et un suivi d'état seulement si les temps mesurés le justifient.

## Stack et interface graphique
Python 3.12 candidat (compatibilité à vérifier), NumPy/Pandas, Pydantic, uv, Pytest/Ruff ; Typer pour CLI, FastAPI pour HTTP. React/TypeScript/Vite, Tailwind/shadcn/ui et Plotly sont les choix proposés. Sélection des moteurs : [références](references.md).

Design : terminal sobre inspiré de Fincept, Koyfin et TradingView ; fond sombre ou clair cohérent, typographie lisible, navigation courte, graphiques interactifs, légendes et unités explicites. Strategy Lab : bibliothèque, configuration, résultats, comparaison, optimisation et robustesse. Afficher erreurs, chargement, données absentes et provenance ; aucun résultat fictif présenté comme réel.

## Maintenabilité
- Dépendances orientées vers le métier ; pas d'import de l'interface depuis le métier, pas de dépendances circulaires entre modules.
- Toute nouvelle abstraction doit supprimer une duplication réelle ou isoler une frontière utile. Ne pas créer un service pour envelopper mécaniquement une fonction.
- Un fichier dépassant environ 500 lignes déclenche une revue, pas une règle de découpage automatique. Une modification traversant de nombreux fichiers déclenche aussi une revue.
- Tests ciblés, puis suite pertinente ; contrôles CI reproductibles. Suivre lorsque possible les fichiers touchés, durée, régressions et tokens par tâche comparable. Pas de seuil arbitraire ni de promesse de réduction non mesurée.
- Mettre à jour ce document uniquement si une décision architecturale change. Les détails d'implémentation restent dans le code et les tests.
