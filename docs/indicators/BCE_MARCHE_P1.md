# Contrat BCE — indicateurs de marché P1

**Périmètre :** dérivés locaux des séries BCE déjà qualifiées : `ESTR`,
`EURUSD`, `ECB_EUR_YC_2Y` et `ECB_EUR_YC_10Y`.

## Séries et disponibilité

- `EURUSD` est exprimé en USD par EUR et n'est transmis au moteur qu'après sa
  disponibilité PIT J+1 TARGET ;
- `ESTR` est un taux annuel en pourcentage, transmis après 09:00 CET au J+1
  TARGET ;
- les points de courbe AAA 2Y et 10Y sont en pourcentage annuel et transmis
  après publication BCE à 12:00 CET.

Les indicateurs ne modifient pas ces calendriers : ils n'emploient que les
observations qui leur sont fournies. Aucune observation n'est interpolée ou
remplie.

## Calculs P1

- EUR/USD : rendements simples sur 1, 5, 20, 60, 126 et 252 observations ;
  volatilités réalisées sur 20, 60 et 126 rendements, avec `ddof=1` et
  annualisation `sqrt(252)` ;
- €STR : niveau et variation sur 5, 20 et 60 observations, exprimée en points
  de base (`100 × (taux[t] - taux[t-N])`) ;
- courbe AAA : niveaux 2Y, 10Y et pente 10Y–2Y, avec variations sur 5, 20 et
  60 observations exprimées en points de base.

Une fenêtre insuffisante, une donnée absente ou des calendriers 2Y/10Y non
communs donne une valeur manquante. Ces indicateurs sont descriptifs ; ils ne
définissent ni allocation, ni règle de trading, ni date d'exécution.
