# Contrat — zones descriptives de marché

## Statut

Les zones décrivent une plage observée ou une convention technique. Elles ne
constituent ni un score, ni une recommandation d'allocation, ni une règle
d'exécution.

## Seuils appliqués

| Famille | Zones |
|---|---|
| VIX | `<15`, `15–20`, `20–30`, `>30` ; identiques à la page Macro. |
| Percentile VIX | `<20e`, `20e–80e`, `80e–95e`, `>95e`. |
| VIX/RV20 S&P 500 | `<0,8x`, `0,8–1,2x`, `1,2–1,5x`, `>1,5x`. |
| Ratios VIX | `<0,9x`, `0,9–1,1x`, `>1,1x` ; descriptifs, sans signal de courbe. |
| RSI 14 Wilder | `<30`, `30–70`, `>70`. |
| Écart SMA200 World | `<−10 %`, `−10 % à 0`, `0 à +10 %`, `>+10 %`. |
| Pente SMA200 World | `<−1 %`, `−1 % à +1 %`, `>+1 %` sur l'horizon affiché. |
| Momentum World 12–1 | négatif ou positif. |
| Drawdown World | `<−20 %`, `−20 % à −10 %`, `−10 % à −2 %`, `≥−2 %`. |
| ADX 14 World | `<20`, `20–40`, `>40`. |
| Pente AAA EUR 10Y–2Y | `<−0,25 pt`, `−0,25 à +0,25 pt`, `>+0,25 pt`. |

Les taux, rendements, volatilités réalisées et variations de courbe restent
sans zone automatique : leur lecture dépend du support, de l'horizon et du
contexte.

## Intégrité

Une zone est déterminée après le calcul local de la valeur au temps *t*. Elle
n'ajoute ni lissage, ni remplissage, ni donnée future. La valeur, l'unité, la
source et la note méthodologique restent affichées avec la zone.
