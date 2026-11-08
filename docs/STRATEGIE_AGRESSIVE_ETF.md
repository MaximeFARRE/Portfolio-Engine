# Stratégie agressive ETF — cadrage projet

## Objectif

Le projet prépare une stratégie de recherche et de backtest orientée croissance,
composée d'ETF obligataires et actions, avec une possibilité explicite d'ETF à
levier quotidien (x2) et une réserve de court terme. Elle pourra étudier des
rotations entre ces expositions, mais aucune règle d'allocation, de signal ou
d'exécution n'est encore arrêtée.

Ce document est un cadrage partagé : il ne constitue ni une recommandation
d'investissement, ni une stratégie publiée, ni une autorisation de trading.

## Principes non négociables

- Les instruments à levier sont des ETF à levier quotidien réels ; il est
  interdit de simuler leur historique par un multiple du rendement cumulé d'un
  ETF x1.
- Le levier est porté par l'instrument, jamais par emprunt, marge ou levier au
  niveau du portefeuille.
- Les performances utilisent des prix total return ou ajustés dont les
  dividendes, splits, devise et disponibilité sont qualifiés.
- Toute décision à la date *t* ne peut employer que les informations disponibles
  à *t* ; les signaux de clôture sont exécutés à l'observation suivante.
- Les coûts, frais des ETF, spreads, slippage, financement et éventuels impôts
  devront être explicites dans les backtests.
- Les résultats doivent distinguer échantillon d'entraînement, validation,
  hors-échantillon et analyses descriptives complètes.

## État actuel

La phase en cours porte sur les données et les indicateurs descriptifs, pas sur
la stratégie. Les séries BCE €STR, EUR/USD et courbe AAA euro ont été qualifiées
avec leurs disponibilités PIT. Les indicateurs de marché et de volatilité sont
documentés dans [`docs/indicators/`](indicators/README.md).

Avant toute règle de rotation ou d'allocation, il faut disposer d'un univers
d'ETF documenté (ISIN, place, devise, date d'introduction), de séries de prix
validées et des indicateurs nécessaires, avec leurs tests PIT.

## Décisions encore ouvertes

- univers exact des ETF x1, obligataires, court terme et x2 ;
- pondérations, plafonds d'exposition et conditions de rotation ;
- fréquence de décision et règles d'exécution ;
- budgets de risque, drawdown maximal acceptable et mécanismes de réduction du
  risque ;
- hypothèses complètes de coûts et fiscalité.

Ces choix seront versionnés comme une stratégie distincte seulement après leur
spécification, leurs tests et une validation hors-échantillon.
