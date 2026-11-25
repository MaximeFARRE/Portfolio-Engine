# Vision et roadmap

## Vision
Un laboratoire de recherche financière personnel, inspiré de Fincept Terminal pour sa richesse et sa modularité, mais plus simple visuellement et techniquement. Créer une stratégie, l'optimiser, la valider et visualiser ses résultats doit être possible sans réécrire du code. Le même travail doit être réalisable depuis l'interface et par Codex via les fonctions publiques.

La V1 a montré les risques d'une orchestration trop volumineuse, de fichiers centraux, de chemins dupliqués et d'une maintenance coûteuse en contexte pour les agents. La V2 privilégie l'efficacité de modification et la fiabilité plutôt que le nombre de fonctions livrées. Voir [Architecture](architecture.md).

## Périmètre et priorités
| Étape | Contenu | Critère de sortie |
|---|---|---|
| 0 — Fondations | Archiver V1, auditer calculs et tests réutilisables, vérifier Data Engine et moteurs candidats | Archive récupérable ; lecture testée ; choix moteur justifié par cas analytiques |
| 1 — Tranche verticale | Une stratégie passive et une active, backtest, CLI, première page de résultats | Même configuration exécutable via CLI et UI ; résultat réel, test indépendant, provenance |
| 2 — Strategy Lab | Bibliothèque, comparaisons, historique, contraintes, statistiques et graphiques | Création et comparaison sans écrire de script ; résultats retrouvables et reproductibles |
| 3 — Optimisation | Optimisation des poids et paramètres, walk-forward, sensibilité, diagnostics | Optimisation vérifiée, essais conservés, données OOS séparées |
| 4 — Recherche avancée | Signaux macro, facteurs, Monte Carlo, ML si justifié | Chaque ajout réutilise moteur, contrats et validation |
| 5 — Terminal élargi | Markets, Economics, Portfolio, Risk, Screener, Fixed Income, Valuation | Ajouter un module sans réécrire Strategy Lab |
| 6 — Automatisation | MCP si utile, agents chercheurs, paper trading et workflows | Agents utilisant les mêmes moteurs ; recherche auditée, pas de trading réel implicite |

Le plan est séquentiel par priorité, pas une promesse calendaire. Les protections financières et la CLI commencent dès la tranche verticale ; la validation statistique avancée arrive ensuite. Pas de développement anticipé des futurs modules.

## Strategy Lab : produit prioritaire
**Bibliothèque et construction.** Buy & Hold, allocation fixe, rééquilibrage périodique, momentum, tendance (SMA/EMA/Donchian), rotation x1/x2, volatilité cible, allocation tactique et signaux macro. Ensuite : allocation optimisée, facteurs, modèles statistiques et ML. Paramètres explicites ; contraintes configurables ; pas de DSL complexe au départ.

**Simulation et comparaison.** Univers, période, devise, benchmark, cadence de décision, frais, règles d'exécution ; NAV, rendements, drawdown, allocation historique, exposition, transactions et mesures de risque. Comparer plusieurs runs sur une base commune, afficher les limites et exporter les résultats utiles.

**Optimisation.** Pondérations (équipondération, minimum variance, mean-risk, risk parity, HRP, éventuellement Black-Litterman) et paramètres (grille simple d'abord, Optuna si utile). Objectifs et contraintes définis par l'utilisateur ; validation indépendante, sensibilité, conservation des essais.

**Interface.** Navigation courte : stratégies, création, résultats/comparaison, optimisation, robustesse ; organiser selon l'usage réel, pas un onglet par bibliothèque. Graphiques prioritaires : performance base 100, drawdown, rendements calendaires, poids/exposition, turnover, volatilité et Sharpe glissants, heatmap de paramètres, frontière efficiente, corrélations et stress tests. Les courbes proviennent des résultats calculés, pas de calculs parallèles dans le frontend.

**Agents.** Un agent chercheur lance les commandes existantes, récupère les résumés et enregistre ses expériences sans modifier le code. Un agent développeur ajoute les capacités manquantes. Les deux usages sont distincts.

## Première mission de développement
- [ ] Identifier la branche/commit de la V1, l'état Git et les modifications non commitées. Proposer une archive Git vérifiable avant nettoyage ; ne pas écraser l'historique ni les changements utilisateur.
- [ ] Inventorier les calculs fiables et tests indépendants de la V1 ; éviter de copier ses couches d'orchestration.
- [ ] Vérifier le contrat réel de Financial Data Engine et tester une lecture. Noter les séries manquantes et limites point-in-time.
- [ ] Comparer BT/FFN et les alternatives utiles sur les cas de référence des [conventions](financial-conventions.md), en vérifiant licences et compatibilité.
- [ ] Choisir le moteur le plus simple satisfaisant les besoins ; documenter les preuves, sans installer toutes les alternatives.
- [ ] Définir les contrats typés, créer un exemple minimal et des tests indépendants.
- [ ] Livrer une première tranche CLI → moteur → résultat → UI ; mettre dans README les commandes vérifiées.

Arrêter la mission initiale après une restitution des fondations (quatre premières cases) si des décisions bloquantes subsistent. Ne pas masquer une incompatibilité ni construire une interface vide pour contourner un problème de données.

## Définition de terminé
Fonctionnement démontré par un cas réel ou synthétique explicitement identifié, tests ciblés exécutés, erreurs traitées, pas de duplication ni code mort ajouté, documentation et interfaces cohérentes, aucune régression connue non signalée. Pour une fonction financière : test indépendant et conventions respectées. Pour une fonction accessible aux agents : commande ou fonction découvrable et résultat exploitable. Pour une fonction visuelle : vérification réelle de l'affichage, y compris état vide et erreur.

Les éléments futurs restent des idées tant que leur besoin n'est pas démontré. Ne pas maintenir une deuxième roadmap ailleurs.
