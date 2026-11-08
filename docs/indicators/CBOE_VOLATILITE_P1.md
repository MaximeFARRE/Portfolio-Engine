# Contrat Cboe — volatilité implicite P1

**Périmètre :** VIX3M, VIX9D, VVIX et les ratios locaux VIX9D/VIX,
VIX/VIX3M du registre P1.

## Source et couverture vérifiées

Les séries proviennent des CSV quotidiens officiels Cboe :

| Série | Endpoint | Première date observée | Lignes observées au 2026-11-08 |
|---|---|---:|---:|
| VIX3M | `VIX3M_History.csv` | 2009-09-18 | 4 311 |
| VIX9D | `VIX9D_History.csv` | 2011-01-04 | 3 985 |
| VVIX | `VVIX_History.csv` | 2006-03-06 | 5 142 |

VIX3M et VIX9D utilisent les colonnes `DATE` et `CLOSE`; VVIX utilise `DATE`
et `VVIX`. Les niveaux sont des points de volatilité annualisée, et non des
rendements d'actifs.

## Disponibilité et calcul

Par convention PIT conservatrice commune au VIX direct, chaque clôture est
disponible à 16:15 heure de New York le jour observé. Cette convention interdit
toute utilisation avant cette heure et ne prétend pas reconstituer une archive
intraday de millésimes.

Les ratios sont calculés seulement sur les dates communes, sans remplissage :

- `VIX9D / VIX` ;
- `VIX / VIX3M`.

Ils sont adimensionnels. Ils décrivent la forme relative de la volatilité
implicite ; ils ne constituent ni un signal de contango/backwardation, ni une
règle d'allocation ou d'exécution.
