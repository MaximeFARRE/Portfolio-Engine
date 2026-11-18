# Architecture cible

**Conserver le monolithe Python, DuckDB local et le moteur de backtest.** La refonte porte sur trois contrats partagés : ce que l’on savait à une date, ce que la stratégie a décidé, et ce qui a été comptabilisé. Chaque contrat peut évoluer derrière les imports, routes et outils existants. Les noms ci-dessous sont des propositions de destination. Leur création suit la migration de vrais appelants.

## Carte cible

```text
src/portfolio_engine/
  core/                         instruments et identités stables
  data/
    types.py                    barres, actions, points macro, provenance
    providers.py                adaptateurs externes existants
    series_catalog.py           séries routées, codes externes, conventions
    ingestion.py                rafraîchissement explicite et couverture
    prices.py                   chargement qualifié prix / rendement total
    store.py                    lecture et écriture DuckDB, requêtes as-of
    factset.py, factset_store.py conversion et accès au snapshot figé
    fx.py, total_return.py      change daté et reconstruction des rendements
  analytics/
    price_indicators.py, vix_indicators.py, bce_market_indicators.py, ohlc_indicators.py
    indicator_catalog.py        définitions des sorties et familles
    market_features.py          calcul avec les seules entrées qualifiées
    market_feature_store.py     matérialisation versionnée, lecture PIT
    market_zones.py             règles de classement facultatives
    returns.py                  métriques communes
    regional_equity.py, commodity_monitor.py, fixed_income_monitor.py
  strategies/
    definition.py, registry.py, publication.py
    strategy.py, composite.py   stratégies existantes et protocole public
    signals.py, regimes.py, volatility_targeting.py
  optimization/, estimation/, risk/, capital/, factors/, attribution/
  backtest/
    engine.py, execution.py, orders.py, types.py
    calendar.py                 dates de décision avec politique explicite
  validation/, research/        validation et protocoles expérimentaux
  portfolio/
    managed.py, runner.py       commandes paper ; transactions et fixing
    storage.py                  contrat de stockage, implémentations existantes
    state.py, mandate.py, valuation.py, benchmark.py
  reporting/, notifications/    résultats calculés, rendu, règles, livraison
  app/
    api.py, schemas.py          HTTP local et DTO compatibles
    services.py                 façade temporaire des anciens imports
    markets.py, analysis.py     vues du Studio et assemblage de réponses
    light_api.py, light_macro.py
    static/                     sources de la partie web commune
  mcp/                          transport, rôles, audit, adaptation des réponses
public/                         distribution web légère, capacités propres
api/, supabase/                 adaptateur Vercel et migrations
```

Les modules d’étude World, backups, CLIs, exemples et scripts gardent leur fonction actuelle. Un appel peut aller d’un transport vers un cas d’usage, du cas d’usage vers les lecteurs/calculs et de l’exécution vers la comptabilité. Un calcul de rendement ou une valorisation n’importe aucun DTO du Studio. Le déclenchement réseau, l’écriture en base et l’envoi d’un e-mail ont des points d’entrée explicites.

## Décisions sur l’existant

| Action | Fichiers ou fonctions | Motif et limite de migration |
|---|---|---|
| Conserver | `backtest/{engine,orders,execution,types}.py`, `portfolio/state.py`, `data/total_return.py`, `optimization/weights.py`, `risk/`, `estimation/` | Les séparer rend vérifiables allocation, remplissage, réinvestissement et estimation. Leur donner des entrées mieux qualifiées suffit pour les premiers lots. |
| Extraire du store | `ensure_macro_series`, `ensure_market_data`, sélection du fournisseur et suivi des bornes → `data/ingestion.py` | Le store garde les requêtes SQL, filtres de provenance, transactions, sérialisation et la gestion des connexions. Les méthodes actuelles délèguent tant qu’elles ont des consommateurs. |
| Mutualiser les chargeurs | `app/services.py:load_aligned_market_and_total_return_prices`, `data/store.py:get_aligned_prices`, sélection FactSet dans MCP → `data/prices.py` | Retourner cours exécutables/proxy, niveaux de rendement total, devise, source/snapshot, calendrier, validité et borne finale. Le caller demande le mode Yahoo ajusté, reconstruction avec distributions, ou snapshot qualifié. Une série de rendement ne devient jamais implicitement un prix de transaction. |
| Rassembler les définitions | Unités de `market_features.py`, labels, groupes, notes répétées dans `app/services.py` → définitions de famille et catalogue ; référence de zone reste dans `market_zones.py` | Garder les calculateurs au plus près de leurs tests. Les sources et qualifications historiques dépendent des entrées effectivement utilisées. Le CSV des indicateurs candidats reste un document de recherche. |
| Partager le calcul d’allocation | Les deux `_compute_weights` de `strategies/{strategy,composite}.py` | Une fonction commune reçoit paramètres dans la même période, historiques admissibles et actifs actifs. Les deux stratégies gardent leur politique de cash, d’amorçage et de filtres. Le Studio a des contraintes par actif et du cash dédié ; réutiliser ses solveurs, intégrer seulement les conventions communes. |
| Déplacer les conventions de calendrier | `studio_rebalance_signals`, `_generate_rebalance_dates`, `_get_rebalance_dates`, `validation/walk_forward.py` | Une fonction de sélection des dates observées plus des arguments pour l’allocation initiale, le dernier signal exécutable et le premier jour du pli. Comparer aussi la fréquence W-FRI de World avant de l’adopter. |
| Partager les cas d’usage entre adaptateurs | `app/services.py`, `mcp/{server,backtest_runner,research_runner}.py` | Garder conversion entrées/sorties dans chaque transport. Déplacer la persistance du protocole d’expérience près de `research/registry.py` et le rejeu près de `research/tournament.py`. Ne pas fusionner les tables de stratégies, expériences de sélection et analyses temporaires sans identité commune établie. |
| Clarifier l’état paper | `portfolio/{managed,runner,storage}.py`, `notifications/reports.py` | Les commandes mutantes ont une transaction commune. Lectures historiques et lectures courantes ont un contrat explicite. Les rapports lisent les flux et fixings, calculent la performance selon la convention commune, puis mettent en forme. |
| Déplacer la métadonnée financière | `app/assets_data.py`, `ASSET_METADATA_REGISTRY`, `data/fx.py` | Le référentiel d’instrument porte devise de cotation, type d’instrument et qualification. Les libellés localisés et sélections du Studio peuvent en dériver. Les tickers d’exemples ne constituent pas une référence de change. |
| Distinguer deux actions web | Les deux méthodes `openRebalanceModal` et leurs appelants dans chaque distribution | Affecter un nom distinct à l’audit des arbitrages du backtest et à la commande paper. Valider les clics puis partager seulement leur présentation commune. |
| Générer, puis retirer les doublons manuels | Ressources communes `app/static/` et `public/`, anciens blocs de métadonnées, branches et façades devenues sans appelant | Conserver d’abord un inventaire des différences voulues (notamment les fonctions cloud indisponibles). Retirer les copies éditées à la main seulement après vérification des deux distributions. Aucun fichier métier entier n’est candidat à une suppression immédiate. |

## Contrat proposé pour les indicateurs

Un dictionnaire Python de familles suffit. Une entrée déclare les séries nécessaires et une fonction vectorisée existante. Chaque sortie déclare sa clé publique, les paramètres et leur convention, l’unité stockée, le facteur d’affichage, la fréquence, la profondeur minimale, le groupe et éventuellement une règle de zone. Une famille peut construire les sorties d’une grille de fenêtres à partir d’un tuple Python. Le calcul conserve son propre test numérique.

Par exemple, une variation €STR à cinq observations stocke des **points de base**, facteur d’affichage 1. Une pente de moyenne mobile stocke un **rapport moins un**, facteur 100 pour affichage en pourcentage. Un percentile déjà sur 100 a un facteur 1. Les contrats distinguent les observations des jours calendaires. La première date réellement utilisable, les trous et la dernière disponibilité se déduisent du jeu d’entrées et du calcul. Une métadonnée « minimum 20 » ne prouve pas que 20 observations consécutives existent.

Le catalogue lie des noms connus à des fonctions Python testables. Aucun import dynamique, découverte automatique ou framework de plugins. L’inscription doit échouer sur clé en double, unité absente ou entrée inconnue. Des champs privés de calcul peuvent rester hors catalogue. Une nouvelle famille peut vivre dans le fichier métier approprié ; elle ne justifie pas un fichier par clé. Un signal basé uniquement sur les prix peut continuer à calculer sur l’historique fourni.

**Parcours proposé.** Rafraîchir une source → stocker observations qualifiées → calculer la famille possible → dater la sortie → l’exposer aux lecteurs. Pour une variable révisable, une décision à t utilise la version publiée à t de **toutes** ses entrées. Pour la matérialisation durable, tenir compte de la série/instrument, de la version, des paramètres et de la disponibilité successive. Il est possible de commencer par reconstruire à la demande pour les rares séries révisables et de réserver le stockage aux familles validées. Lecture de marché, lecture historique et notification partagent une définition seulement si leurs sources et leurs dates le permettent. Le VIX courant issu de FRED et la clôture Cboe qualifiée gardent leur provenance respective.

## Trois changements concrets, avant et après

Les comptes suivants portent sur les **fichiers d’implémentation**, hors tests et documentation. Ce sont des parcours de changement déterminés par les appels observés, avec conditions explicites, et non une moyenne par fonctionnalité.

| Changement | Aujourd’hui | Après migration et critère de preuve |
|---|---|---|
| Ajouter la pente à 40 séances de la SMA200 du World, visible et historisée | La famille a déjà les pentes 20/60. Modifier la boucle dans `analytics/price_indicators.py` et celle du service Marchés dans `app/services.py`. Pour une persistance avec **unité correcte**, ajuster aussi `analytics/market_features.py` : trois fichiers. La règle de zone par préfixe et le rendu de liste existant suffisent. Une nouvelle formule d’une famille inconnue peut aussi toucher les entrées de matérialisation et le classement. Une formule pure isolée demanderait seulement un fichier. | La formule existe. Étendre une seule déclaration de fenêtres partagée par la famille et son catalogue ; pour une formule réellement nouvelle, une fonction et une déclaration (un ou deux fichiers). Pas d’édition des routes ni du JS. Vérifier les valeurs aux dates de 239 et 240 clôtures, la conversion du rapport en %, la cohérence panneau/Studio et l’absence de sortie si l’entrée manque. |
| Ajouter une nouvelle série de courbe BCE, puis prendre en charge un fournisseur alternatif | `EcbProvider` connaît les codes distants, `ensure_macro_series` contient une liste pour le routage BCE ; le rafraîchissement du service et `_MACRO_SERIES` répètent les séries utiles. Une source qui fournit déjà des `MacroPoint` peut aujourd’hui être injectée avec `provider=` sans changement de schéma. Ajouter l’affichage automatique est une autre opération. | Pour une série du même flux, une entrée dans `series_catalog.py` suffit si la règle de publication existante s’applique. Pour un nouveau fournisseur, un adaptateur transforme son format en `MacroPoint` et une entrée relie identifiant, fournisseur et règle de publication. Réutiliser validation, import, lecteur as-of et famille ; tester un échantillon brut enregistré, une absence, une révision et deux imports identiques. Une nouvelle nature de données comme FactSet brut garde un contrat dédié. |
| Modifier une stratégie compilée pour utiliser une SMA paramétrable de 300 observations | `signals.py` sait déjà calculer la moyenne. La configuration l’accepte mais la coupure dans `composite.py` peut annuler le signal. Pour une nouvelle variante, dispatch/alias, profondeur et chemins d’exécution sont à inspecter. Le moteur ne doit pas être modifié. Les cibles paper actuelles nécessitent un raccordement explicite si ce produit doit consommer le signal. | Une définition de signal expose calcul et profondeur requise. Changer 200 en 300 dans une définition enregistrée suffit pour un nouveau paramétrage. Pour un nouvel algorithme, ajouter calcul et définition, compiler vers le même protocole. Rejouer 319 clôtures croissantes, ajouter des prix futurs sans changer les allocations passées, contrôler le premier fill à l’observation suivante. |

## Préserver les usages et données

Laisser les clés JSON, noms d’outils, routes, imports publics et anciens enregistrements lisibles. Capturer les résultats de référence sur des jeux synthétiques fixés. Comparer NAV, fills, devise, pagination des historiques, zones et statuts de données. Une divergence attendue liée à une correction financière reçoit une référence indépendante et une nouvelle version explicite. Les anciens rapports restent rattachés à leur calcul d’origine. Les cas cloud légers continuent à s’importer avec leur manifeste minimal. Valider localement chaque lot ; l’architecture ne dépend d’aucun changement d’hébergement.
