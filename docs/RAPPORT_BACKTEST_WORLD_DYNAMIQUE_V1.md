# Backtest dynamique World x1/x2 — V1

## Statut

Résultats calculés le 9 novembre 2026. Le holdout 2024–2026 a été consulté une
fois pour ce rapport : il est désormais **consommé** et ne doit pas servir à
modifier la grille V1. Toute amélioration ultérieure devra être qualifiée V2 et
évaluée sur un nouveau protocole ou par validation emboîtée.

## Données et hypothèses

- Univers entièrement USD, sans effet de change.
- World x1 : MSCI World Net Total Return USD `MSCI:990100:NETR`.
- World x2 : levier quotidien x2, Fed Funds avant SOFR, SOFR ensuite, frais de
  wrapper de 0,60 % par an.
- Réserve : T-Bills US roulants 91 jours, taux d'escompte `DTB3`.
- États autorisés : D/M/O/A, expositions économiques 70/110/140/200 %.
- Signal à la dernière clôture disponible de la semaine, ordre à l'observation
  suivante, coût de 5 pb par montant échangé.
- Grille figée de 45 candidats : 12 tendance, 9 momentum, 8 ciblage de
  volatilité et 16 tendance × volatilité.
- Sélection walk-forward : cinq années de train, une année de test, sans choix
  de paramètre sur l'année test.

## Résultats hors échantillon 2007–2023

| Série | CAGR net | Volatilité | Max drawdown |
|---|---:|---:|---:|
| B1 World x1 | 6,57 % | 17,03 % | -57,82 % |
| B2 World x2 | 8,19 % | 34,06 % | -85,00 % |
| S01 Tendance | **9,93 %** | 21,51 % | **-53,04 %** |
| S02 Momentum | 6,47 % | 22,35 % | -56,70 % |
| S03 Ciblage de volatilité | 4,19 % | 23,05 % | -68,31 % |
| S04 Tendance × volatilité | **9,78 %** | 22,78 % | -59,95 % |

S01 dépasse B1 de 3,36 points de CAGR et B2 de 1,74 point, avec une volatilité
très inférieure au x2 passif. Son drawdown est également inférieur à ceux de B1
et B2. S04 confirme la valeur de la tendance mais n'améliore pas le drawdown du
World x1. S02 ne crée pas de valeur sur cette fenêtre et S03 échoue nettement.

S01 a généré 842 ordres et environ 336 % de turnover annualisé. Ce niveau est
élevé malgré les signaux hebdomadaires et justifie un test de sensibilité à la
cadence et aux coûts. Les configurations sélectionnées le plus souvent sont
SMA150 sans bande (6 années sur 17) et SMA100 avec bande de 2 % (5 sur 17) ; le
résultat ne dépend donc pas d'un unique optimum isolé.

## Holdout final 2024–6 novembre 2026

Les paramètres sont sélectionnés uniquement sur 2019–2023 puis gelés.

| Série | Configuration gelée | CAGR net | Volatilité | Max drawdown |
|---|---|---:|---:|---:|
| B1 World x1 | — | 17,02 % | 12,69 % | -16,56 % |
| B2 World x2 | — | **28,06 %** | 25,37 % | -31,45 % |
| S01 Tendance | SMA150, bande 0 % | 26,86 % | 21,53 % | -18,38 % |
| S02 Momentum | 126 jours, seuil 0 % | 23,74 % | 21,91 % | -18,38 % |
| S03 Ciblage de volatilité | vol20, cible 25 % | 19,63 % | 22,21 % | -25,25 % |
| S04 Tendance × volatilité | SMA150, vol20 < 25 % | 24,62 % | 21,92 % | -22,32 % |

Toutes les familles battent B1 sur ce holdout, mais aucune ne bat B2. S01 reste
le meilleur compromis observé : +9,84 points de CAGR contre B1 et un drawdown
de 18,38 %, mais 1,20 point de CAGR de moins que le x2 passif.

## Conclusion V1

La tendance est la seule famille qui bat simultanément le World x1 et le x2
passif sur la longue période OOS tout en réduisant leur drawdown. C'est un
candidat historique sérieux, pas une preuve de surperformance future. Le x2
passif reste supérieur pendant le holdout haussier récent ; la règle dynamique
achète en contrepartie une protection substantielle contre les grands marchés
baissiers.

Les prochains tests autorisés sans retoucher la grille V1 sont des sensibilités
préspécifiées : coûts 0/5/15 pb, cadence hebdomadaire/bimensuelle/mensuelle,
décalage d'exécution supplémentaire d'une séance et analyse par sous-période.
