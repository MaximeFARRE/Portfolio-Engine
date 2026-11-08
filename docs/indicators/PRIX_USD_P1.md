# Contrat prix — indicateurs locaux P1 en USD

**Périmètre :** indicateurs P1 du registre qui ne demandent que les niveaux de
rendement total USD déjà admis par le contrat P0 et, lorsque précisé, le
benchmark World USD.

## Indicateurs inclus

- EMA 12/26/50/200 : moyenne exponentielle `adjust=False`, disponible après la
  fenêtre complète ;
- pente SMA200 sur 20/60 séances : `SMA200[t] / SMA200[t-N] - 1` ;
- momentum 12–1 : `P[t-21] / P[t-252] - 1`, excluant les 21 dernières séances ;
- écart SMA50/SMA200 : `SMA50 / SMA200 - 1`, valeur continue et non signal
  d'allocation ;
- semi-volatilité baissière 20/60 : racine de la moyenne des carrés des
  rendements négatifs (cible 0), annualisée par `sqrt(252)` ;
- vol-of-vol 20/60 : écart-type échantillonnal de la volatilité réalisée 20j
  annualisée, sans nouvelle annualisation ;
- corrélation et bêta World 60/120/252 : rendements simples sur calendrier
  commun, bêta `cov(asset, World) / var(World)` avec `ddof=1` ;
- volatilité EWMA : lambda `0.94`, variance initialisée après 20 rendements,
  puis `v[t] = .94 v[t-1] + .06 r[t]^2`, annualisée par `sqrt(252)` ;
- momentum ajusté du risque 63/126 : momentum géométrique annualisé divisé par
  la volatilité réalisée de même horizon ;
- accélération du momentum : variation du rendement 20j sur 20/60 séances ;
- z-score Bollinger 20 : niveau moins SMA20, divisé par l'écart-type 20j
  (`ddof=1`) ;
- distance au plus haut 252 : `P / max(P, 252j) - 1`. C'est le même niveau que
  le drawdown 252j P0, conservé avec le nom P1 du registre.

## Règles communes

Les fenêtres comptent des observations de bourse réellement présentes. À
chaque date, seules la valeur courante et les valeurs antérieures sont admises.
Les séries ETF/World sont jointes uniquement sur leurs dates communes ; aucune
valeur n'est remplie, interpolée ou interprétée comme une règle de trading.

ADX/ATR et les Cboe additionnels ont leur contrat dédié et sont livrés. Restent
conditionnels : breadth, holdings historiques et séries FRED/ALFRED sans
calendrier de publication et millésimes complets.
