# Guide pratique pour les prochaines sessions Codex

**Statut.** Ce guide décrit le travail **après** les lots correspondants. Le 18 novembre 2026, les modules proposés tels que `indicator_catalog.py`, `prices.py` et `backtest/calendar.py` restent à créer. Pendant la transition, localiser l’implémentation effective dans la [carte](01_INVENTAIRE.md) et vérifier le [lot](04_PLAN_REFACTORING.md) déjà livré. Les commandes de tests utilisent les fichiers qui existent dans la copie auditée.

## Trouver le bon propriétaire

| Si le changement concerne… | Commencer ici | Preuve à obtenir |
|---|---|---|
| Le nombre calculé pour une série | Calculateur de famille dans `analytics/` | Exemple à la main et invariance quand on ajoute des observations futures |
| La date à laquelle une valeur est utilisable | Adaptateur dans `data/providers.py`, lecteur as-of et tests de révision | Lecture juste avant et juste après publication |
| Un pourcentage affiché cent fois trop grand | Unité et échelle déclarées, puis rendu du Studio | Même valeur stockée et API, une seule conversion à l’affichage |
| L’exposition que souhaite prendre une stratégie | `strategies/definition.py`, signal ou allocation | Cible datée avant son exécution, montant en cash explicite |
| Un fill, des frais ou la NAV après transaction | `backtest/execution.py` et moteur ; `portfolio/managed.py` pour un ordre paper | Équilibre cash/titres/frais et transaction atomique pour le paper |
| Un résultat enregistré différent de l’écran initial | Manifeste de run, registre et lecteur du canal | Relecture après redémarrage avec les paramètres et la devise d’origine |

### 1. Ajouter un indicateur après le lot 5

**Exemple de référence : pente à 40 observations de la SMA200 du World.**

1. Chercher `sma_200_slope_` dans la famille prix et son catalogue. Établir la définition : SMA200(t) / SMA200(t−40) − 1 sur le même niveau World Net Total Return USD. Une observation absente dans la fenêtre doit suivre la convention documentée. Le minimum est 240 clôtures exploitables.
2. La famille calcule déjà les fenêtres 20 et 60. Ajouter 40 à la déclaration consommée par le calcul et le catalogue. Si une formule est inédite, l’implémenter dans le calculateur pur de la famille et l’inscrire une fois. Conserver la clé stable, par exemple `sma_200_slope_40d`, la source canonique, la fréquence quotidienne, le statut de qualification et la règle de disponibilité. Déclarer rapport décimal stocké, pourcentage affiché et échelle 100.
3. Alimenter le calcul avec les niveaux qualifiés au cutoff demandé. Pour une série révisée, tenir compte de toutes les entrées du calcul à cette date. Une version de formule modifiée doit être distinguable d’une ancienne version consommée par un run. Ajouter un affichage de groupe par métadonnée uniquement si l’indicateur est destiné au Studio.
4. Sur 240 niveaux successifs de 1 à 240, SMA finale = 140,5 et SMA retardée = 100,5. Attendre 140,5 / 100,5 − 1, puis la conversion ×100 pour le lecteur. Vérifier l’absence sur 239 niveaux, la valeur zéro sur une série constante, l’absence avant disponibilité et la stabilité si l’on ajoute demain.
5. Vérifier le parcours complet avec `test_price_indicators_p1.py`, `test_market_features.py`, `test_market_zones.py` et les cas Marchés de `test_app.py`. Le lecteur historique MCP doit retrouver clé, unité, source et version. Une carte standard du Studio ne demande aucun branchement propre à cette clé.

Pour un indicateur OHLC, employer des barres ajustées cohérentes. Si le fournisseur n’offre que la clôture, présenter la raison de l’absence. Une stratégie doit déclarer son utilisation d’un indicateur historique et respecter le calendrier de décision. Son ajout au catalogue seul ne crée pas de règle de trading.

### 2. Ajouter une source de données après le lot 4

**Exemple de référence : une nouvelle maturité de la courbe BCE ou un autre fournisseur de la même mesure.**

1. Choisir le sens de la série. Distinguer rendement de marché en % annuel, variation en pb, cours, rendement total ou taux de change. Pour une maturité BCE, confirmer code de série, unité, calendrier et règle de publication à partir des métadonnées réelles de cette série. Stocker la convention avec la série. Une nouvelle maturité du même flux réutilise le parseur BCE.
2. Pour un fournisseur différent, placer l’adaptation au format externe dans `data/providers.py` ou dans son module de fournisseur déjà créé. Transformer chaque point en `MacroPoint(series_id, observation_date, publication_date, value, provider)`. Respecter [début, fin[ et le fuseau. Un jour de vintage seul reçoit la convention prudente documentée ; une série courante révisée conserve son statut descriptif.
3. Inscrire dans le catalogue de séries le code public stable, le fournisseur, le code distant et la convention de disponibilité. L’ingestion gère la fenêtre, la couverture et les nouvelles révisions. Un identifiant identique provenant de deux bases non compatibles doit déclencher un conflit ou une nouvelle identité qualifiée. Pour les barres, conserver nature de prix, splits, distributions et devise.
4. Tester un extrait brut local via transport simulé. Inclure date invalide, valeur manquante/non finie, doublon, nouvelle révision, absence de donnée et erreur réseau. Interroger une base mémoire avant et après publication. Importer deux fois le même lot et vérifier contenu et appels effectifs au fournisseur.
5. Vérifier `test_data_providers.py`, `test_data_store.py`, le test de la famille consommatrice et `test_total_return.py` pour une source de prix. Pour un snapshot de type FactSet, reprendre les contrôles de manifeste, devise, volume, fin exclusive et proxy non négociable dans `test_factset_store.py` et `test_factset_integration.py`. Conserver les fichiers privés hors Git.

Un changement de fournisseur n’autorise pas à réutiliser automatiquement les anciens backtests. Comparer au moins une même observation, sa date de disponibilité et la convention financière. Attacher la provenance au résultat de prix pour que Studio et MCP la relisent sans seconde requête.

### 3. Ajouter ou modifier une stratégie après les lots 3 et 6

**Exemple de référence : pondération égale filtrée par SMA 300, rééquilibrage mensuel.**

1. Examiner `StrategyDefinition` et les alias existants. Pondération égale et `sma_trend` existent. Définir univers, fréquence, paramètres du signal, contraintes et cash pour le cas où aucun titre ne passe le filtre. Une variante de paramètres peut être une nouvelle définition enregistrée. Si l’algorithme est nouveau, ajouter sa fonction pure et sa déclaration de paramètres/profondeur.
2. Compiler dans `strategies/definition.py` via les mécanismes déjà en place. Demander 300 clôtures au lecteur pour la décision. Le calcul d’allocation conserve sa propre fenêtre. Indiquer si le filtre utilise une clôture de marché, une série ajustée ou un rendement total et dans quelle devise.
3. Produire une `Allocation` datée. Le moteur reçoit ensuite les cours exécutables, les niveaux de rendement total alignés, la devise, les coûts et la configuration de financement. Une décision après la clôture de t remplit sur l’observation suivante. Pour un ETF à levier, utiliser son historique qualifié ou un proxy à réinitialisation quotidienne avec financement et frais identifiés.
4. Vérifier une série croissante, une décroissante, l’amorçage incomplet, les dates non communes et l’absence de fill possible à la dernière date. Changer les prix futurs et comparer les signaux passés. Contrôler cash, première date de remplissage, frais par côté et continuité entre plis. Exécuter `test_signals.py`, `test_systematic_strategies.py`, `test_mcp_backtest.py`, `test_backtest.py` et `test_walk_forward.py`.
5. Figer définition, dataset, version, coûts, bornes et capital. Sélectionner sur validation, réserver OOS et holdout à l’évaluation, noter toute consultation. Un objectif explicite de publication paper exige en plus de tester la version publiée, la façon de passer du signal aux poids cibles et les règles de mandat. Employer `test_strategy_publication.py` et `test_paper_runner.py` pour cette partie.

### 4. Ajouter une fonctionnalité d’interface après les lots 5 et 7

**Exemple de référence : afficher la dernière mesure €STR et la date où elle est devenue disponible.**

1. Examiner la réponse de groupe de Marchés et sa déclaration de capacité locale/cloud. Si le champ existe, l’utiliser. S’il manque, étendre le DTO de manière additive, avec valeur absente autorisée et provenance. Faire remonter la véritable disponibilité de la source. La date de capture de la page ou une date de groupe peut avoir une autre signification.
2. Ajouter le rendu près de `renderMarketIndicators` dans la source web commune. Conserver l’unité du catalogue. Afficher explicitement une donnée indisponible ou périmée. Si l’utilisateur demande une actualisation, appeler la commande prévue puis relire. L’ouverture d’une page consulte les données déjà préparées.
3. Si la capacité est locale, activer l’élément pour le Studio local. Si elle est commune, contrôler les deux contrats avant de produire les deux distributions. L’API légère garde ses réponses explicites pour les fonctionnalités de recherche qu’elle n’exécute pas.
4. Vérifier avec `test_app.py` et `test_light_api.py` les cas valeur présente, valeur absente et accès refusé si l’action écrit. Ouvrir la page sur un jeu synthétique, tester chargement, commande, message d’erreur, unité et date affichées. Comparer la valeur visible à l’observation API et à son horodatage. Un test de présence des fichiers JS/HTML couvre seulement l’assemblage.

## Vérification finale d’une évolution

Exécuter les tests ciblés pendant la modification, puis les contrôles de la CI avant livraison. Contrôler les anciennes définitions enregistrées lorsque le schéma évolue. Pour les calculs critiques, donner le jeu d’entrée, la convention, le résultat attendu et le résultat obtenu. Une comparaison indépendante et la liste des chemins effectivement vérifiés permettent à la session suivante de reprendre le travail sans relire tout le dépôt.
