# Proxy MSCI World x2 quotidien

## Statut et périmètre

Le produit investissable de contrôle est **Amundi MSCI World (2x) Leveraged
UCITS ETF Acc** (ISIN `FR0014010HV4`). Sa part est en USD, il est coté sous
`LWLD.PA` (EUR) et `LVWC.DE` (EUR) et son premier NAV est le 30 septembre 2025.
Les cours de ces deux places ne sont donc ni un historique long, ni une base de
validation USD : ils incorporent l'EUR/USD et peuvent s'écarter du NAV.

La cible de recherche est l'indice **MSCI World Leveraged 2X Daily Net USD**
(code MSCI `760497`, ticker Bloomberg `MXWOLDNU`). L'ETF le réplique de façon
synthétique ; son rendement n'est pas une source de la formule du proxy.

## Convention de calcul

Pour deux niveaux du World Net Total Return USD successifs, la variation du
proxy est :

```text
r_x2,t = 2 × r_world,t
       - (2 - 1) × funding_(t-1) × calendar_days_t / 360
       - annual_fee × calendar_days_t / 365
```

Le rééquilibrage est quotidien. `calendar_days_t` est le nombre de jours entre
les deux niveaux, donc le financement de vendredi à lundi compte trois jours.
Le taux de financement utilisé est celui connu à la précédente date MSCI. Le
coût du financement et les frais de l'ETF sont séparés : les 0,60 % de frais
annoncés par Amundi ne doivent pas être ajoutés à une série qui représente déjà
l'indice MSCI. Ils sont ajoutés seulement pour une simulation de l'ETF. Les
dividendes sont déjà nets de retenues dans l'indice de base Net TR.

Cette règle est celle de la méthodologie MSCI « Short and Leveraged Daily
Indexes » : exposition `g × R`, moins le coût de financement du capital emprunté
`(g - 1) × r_f × T / 360`. La méthodologie historique cite le taux overnight
USD applicable comme taux de financement ; le taux exact doit être conservé par
date avec son fournisseur et sa date de disponibilité, et jamais comblé avec une
valeur publiée ultérieurement.

## Jeu de données et validation

1. Charger `MSCI:990100:NETR` via `MsciProvider` comme série de base USD Net
   TR. Le flux public délivre actuellement des niveaux EOD quotidiens à partir
   du 29 décembre 2000; sa première date doit être contrôlée et enregistrée à
   chaque téléchargement. La page MSCI indique une histoire longue à partir de
   1970, mais le flux public quotidien Net TR ne livre pas cette partie. Un
   backtest antérieur à cette première clôture requiert une licence MSCI ou une
   autre source qui fournisse réellement les niveaux quotidiens Net TR ; un
   indice prix ou une série mensuelle ne doit pas être substitué silencieusement.
2. Charger une courbe overnight USD documentée, strictement alignée aux dates
   de niveau. `align_financing_rates_asof` ne transporte qu'un fixing déjà
   publié, jamais un taux futur. Fournir cette série à
   `LeveragedWorldAssumptions`.
3. Construire le proxy avec `daily_reset_leveraged_proxy`.
4. Lorsqu'une série licenciée de `MXWOLDNU` est disponible, calculer
   `implied_financing_rates(base, cible)`. Des taux stables autour de la courbe
   de financement attendue valident la convention ; les écarts de NAV ETF sont
   à présenter comme tracking difference/frais, pas comme une correction de la
   règle MSCI.
5. Utiliser le NAV USD de l'ETF seulement pour un contrôle de tracking sur sa
   courte période postérieure au 30 septembre 2025. Ne pas calibrer sur le cours
   EUR sans convertir le NAV et documenter le change.

La fonction refuse les prix et taux manquants. Le proxy reste une série de
recherche, à libeller explicitement comme telle tant que le niveau historique
de l'indice MSCI x2 n'est pas archivé sous licence dans le data store.

### Couverture publique disponible

Pour la période SOFR (depuis le 3 avril 2018), employer SOFR comme demandé.
Pour remonter de 2000 au début de SOFR, une courbe de remplacement doit rester
explicitement identifiée, par exemple l'Effective Federal Funds Rate (`DFF`).
Elle produit une estimation publique du carry, pas la réplication certifiée du
financement MSCI historique (la méthodologie ancienne mentionne LIBOR USD).
L'historique de proxy public qualifiable est ainsi **2000-aujourd'hui** ; aucun
résultat antérieur ne doit être appelé MSCI World x2 Net TR sans les niveaux
quotidiens Net TR et la courbe de financement correspondante sous licence.

## Sources primaires

- MSCI, [page de l'indice](https://www.msci.com/indexes/index/760497/msci-world-leveraged-2x-daily-net-index)
  et [méthodologie](https://www.msci.com/eqb/methodology/meth_docs/MSCI_Short_and_Leveraged_Daily_Indexes_Methodology_November2014.pdf).
- Amundi, [fiche du fonds](https://www.amundietf.dk/en/professional/products/equity/amundi-msci-world-2x-leveraged-ucits-etf-acc/fr0014010hv4).
