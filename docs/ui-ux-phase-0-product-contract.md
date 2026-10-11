# Phase 0 — Contrat produit du Portfolio Studio

## Objectif

Figer le parcours de construction, d'optimisation et d'analyse avant toute
modification du moteur ou de l'interface. Le tableau d'actifs est la source de
vérité unique pour tous les calculs.

## Invariants financiers

- Le portefeuille est long-only : aucun poids négatif.
- Le portefeuille est investi à 100 %, Cash inclus : la somme des poids vaut 1.
- Le levier au niveau du portefeuille est interdit et ne sera pas ajouté.
- Un ETF ou instrument à levier reste un actif ordinaire ; son levier interne
  n'autorise ni emprunt, ni poids négatif, ni somme des poids supérieure à 1.
- Chaque actif possède une borne minimale et maximale comprise entre 0 et 1.
- Une borne non renseignée signifie 0 % au minimum et 100 % au maximum.
- Le backend reste l'autorité finale de validation des contraintes.

## Cash

`CASH` est une ligne synthétique, toujours visible et épinglée en bas du tableau.
Elle ne provient pas du Hub et ne peut pas être supprimée.

- Minimum par défaut : 0 %.
- Maximum par défaut : 100 %.
- Poids cible par défaut en mode manuel : 0 %.
- Devise de la première version : USD, affichée explicitement.
- Rendement : taux cash annuel explicite, égal au taux sans risque de la
  configuration dans la première version, avec capitalisation sur 252 séances.
- Volatilité et covariance avec les actifs risqués : nulles par convention.
- Aucun frais ni slippage n'est appliqué à la jambe Cash elle-même.
- Les achats et ventes d'actifs risqués financés par Cash restent inclus dans le
  turnover et supportent les coûts d'exécution normaux.
- Cash est exclu des vues et du prior Black-Litterman, mais peut recevoir le
  reliquat de l'allocation finale.

Le taux cash, la devise, la convention de capitalisation et l'hypothèse de risque
nul doivent apparaître dans « Méthodologie et données ».

## Modes de construction

### Poids manuels

Le poids cible est éditable pour chaque ligne, Cash inclus. La somme doit être
égale à 100 % et chaque poids doit respecter ses bornes avant l'analyse.

### Preset

Un preset charge des actifs et des poids fixes documentés dans le tableau. Il
peut être dupliqué en portefeuille manuel, sans modifier le preset d'origine.

### Optimisation

Le poids cible est remplacé par un poids calculé en lecture seule. L'utilisateur
configure les bornes puis choisit l'objectif d'optimisation.

Compatibilité Cash :

| Méthode | Règle Cash |
|---|---|
| Markowitz, Sharpe max, CVaR min | Cash variable autorisé |
| Variance min (Minimum Variance) | Cash contraint à ses bornes explicites (0 % si par défaut [0, 1] pour éviter l'effondrement trivial à 100 % cash à variance nulle) |
| Equal Weight | Cash reçoit 1/N si ce poids respecte ses bornes |
| ERC, HRP, diversification max | Cash doit être absent ou fixé (`min = max`) |

Une méthode incompatible doit être bloquée avec une explication. Le moteur ne
doit jamais ignorer ou contourner silencieusement une contrainte.

## Tableau d'actifs

```text
┌──────────────────────────────┬────────────┬────────────┬─────────┬─────────┬──────────┐
│ Actif                        │ Données    │ Poids      │ Min.    │ Max.    │ Action   │
├──────────────────────────────┼────────────┼────────────┼─────────┼─────────┼──────────┤
│ SPY — S&P 500 ETF            │ À jour     │ 40 %       │ 20 %    │ 60 %    │ Retirer  │
│ TLT — Treasury 20+           │ À jour     │ 30 %       │ Auto    │ 40 %    │ Retirer  │
│ GLD — Or                     │ À jour     │ 30 %       │ 10 %    │ Auto    │ Retirer  │
│ Cash — USD                   │ Synthétique│ 0 %        │ Auto    │ Auto    │ Épinglé  │
└──────────────────────────────┴────────────┴────────────┴─────────┴─────────┴──────────┘
 Somme des poids : 100 %   Somme des minima : 30 %   Capacité maximale : 300 %
```

« Auto » représente une valeur vide dans l'interface et une valeur effective de
0 % ou 100 % dans la requête normalisée.

Actions globales : rechercher dans le Hub, ajouter un actif, équipondérer,
réinitialiser les bornes et vider les actifs risqués. Ajouter un actif crée une
ligne ; aucun sélecteur d'univers ne doit être caché dans les options avancées.

## Validations visibles

- Au moins deux actifs risqués pour une optimisation ; Cash ne compte pas.
- Aucun doublon de ticker.
- `0 % ≤ minimum ≤ maximum ≤ 100 %` pour chaque ligne.
- Somme des minima ≤ 100 %.
- Somme des maxima ≥ 100 %.
- En mode manuel, somme des poids = 100 % à la tolérance définie.
- En mode manuel, chaque poids respecte son intervalle.
- Historique et fraîcheur des données affichés avant le lancement.
- Les erreurs sont attachées à la ligne concernée et résumées près de l'action.

## Benchmark et évaluation

Le benchmark est indépendant du tableau et n'est jamais ajouté implicitement au
portefeuille. Les périodes d'estimation et d'évaluation sont distinctes en OOS.
Le bouton principal est « Analyser le portefeuille » en manuel/preset et
« Optimiser et analyser » en optimisation.

## Architecture de la page

```text
[ Mode : Manuel | Preset | Optimisation ]  [ Benchmark ]  [ Périodes ]
[ Recherche Hub / Ajouter un actif ]
[ Tableau d'actifs et Cash ]
[ Objectif et contraintes, si optimisation ]
[ Hypothèses d'évaluation ]                         [ Action principale ]

Après succès :
[ Synthèse décisionnelle ]
[ Construction : allocation, bornes, frontière efficiente ]
[ Performance et risque ]
[ Validation et robustesse — repliable ]
[ Méthodologie et données — repliable ]
```

Il n'y a aucun sous-onglet dans la page Backtest / Analyse. Avant le premier
calcul, les résultats sont remplacés par un état vide pédagogique.

## Hors périmètre

- Vente à découvert, emprunt, marge et levier de portefeuille.
- Multi-devises et couverture de change pour la première version.
- Projection artificielle de bornes sur HRP présentée comme du HRP canonique.
- Recommandation d'investissement automatique.

## Critères d'acceptation de la phase 0

- Les règles long-only, 100 % investi, Cash et absence de levier sont explicites.
- Les trois modes ont un comportement non ambigu.
- Le tableau constitue l'unique représentation éditable de l'univers.
- Les défauts et validations des bornes sont spécifiés.
- Les incompatibilités entre Cash, bornes et optimiseurs sont documentées.
- Le benchmark et Cash ne sont jamais confondus avec un actif risqué implicite.
- Le wireframe ne contient aucun des sept anciens sous-onglets.
- Ce contrat peut servir directement aux schémas et tests de la phase 1.
