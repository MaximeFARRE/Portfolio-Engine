# Sources, qualité et consommateurs — macro locale

**Périmètre :** application locale uniquement, audit du 2026-11-07 complété
par les lots P0/P1. L'état compact canonique est `docs/indicators/README.md`.
**Décision générale :** les séries FRED actuellement chargées sont admises pour
le diagnostic et l'affichage courant. Elles ne sont pas admises comme entrées
de backtest tant que leur disponibilité et leurs millésimes ne sont pas qualifiés.

## Source actuelle et niveau de qualité

| Famille | Séries locales | Source stockée | Usage actuel admis | Limite bloquante |
|---|---|---|---|---|
| Marché US | `DGS*`, `T10Y2Y`, `T10Y3M`, `DFII10`, `T5YIE`, `DTWEXBGS` | FRED | Affichage, diagnostics contemporains | Heure de disponibilité générique dans `FredProvider`. |
| Volatilité implicite US | `VIX`, `VIX3M`, `VIX9D`, `VVIX` | CSV officiels Cboe | Affichage descriptif PIT | Disponibilité uniforme 16:15 ET ; pas de millésimes intraday. |
| Macro révisable | `CPIAUCSL`, `UNRATE`, `INDPRO`, `PCEPILFE`, `FEDFUNDS` | FRED, ALFRED très partiel | Affichage descriptif | Pas de chaîne de millésimes moderne couvrant la période de recherche. |
| Conditions financières | `NFCI`, `ANFCI` | FRED | Affichage descriptif | Publication mercredi pour la semaine précédente et révisions non encodées par le provider actuel. |
| Crédit ICE | `BAML*`, dont HY US / Europe | FRED | Observation récente uniquement | Historique FRED de trois ans et conditions de réutilisation ICE. |
| Banque centrale / masse monétaire | `WALCL`, `WM2NS`, `ECBDFR`, `ECBMRRFR` | FRED | Diagnostics actuels | Calendrier, définition et révisions à confirmer série par série. |
| FX EUR/USD | `DEXUSEU` | FRED | Monitor régional EUR/USD | Ne remplace pas la série BCE demandée ; convention et disponibilité à documenter. |
| BCE officielle | `ESTR`, `EURUSD` | `EcbProvider` / API SDMX BCE | €STR admis dès 2019-10 ; EUR/USD dès 1999-01 | €STR est visible après 09:00 CET le J+1 TARGET ; EUR/USD, publié autour de 16:00, est décalé au J+1 TARGET par prudence PIT. |
| Courbe souveraine euro | `ECB_EUR_YC_2Y`, `ECB_EUR_YC_10Y` | Dataset BCE `YC`, API SDMX | Affichage/PIT BCE | Courbe spot AAA Svensson, publication 12:00 CET ; pente locale non persistée. |

Les téléchargements FRED actuels passent par `FredProvider.fetch_macro_series`.
Ils utilisent le CSV public actuel et attribuent une disponibilité générique :
15:30 UTC+1/2 le jour d'observation, ou le 15 du mois suivant pour une courte
liste de séries mensuelles. Cette règle est insuffisante pour NFCI/ANFCI et ne
constitue pas une preuve de disponibilité historique pour les séries révisables.

`EcbProvider` utilise les réponses SDMX `TIME_PERIOD` et `OBS_VALUE` des séries
officielles. Un contrôle sans écriture le 2026-11-07 a renvoyé trois valeurs €STR
(3–5 novembre) et quatre références EUR/USD (3–6 novembre). Le provider conserve
la convention EUR/USD « USD pour 1 EUR » ; une valeur en USD se convertira donc
en EUR par division, jamais par multiplication.

Pour l'€STR, `EcbProvider` calcule le premier jour ouvré TARGET strictement
postérieur à l'observation, en couvrant les fermetures standard : week-ends,
1er janvier, Vendredi saint, lundi de Pâques, 1er mai, 25 et 26 décembre. Par
prudence PIT, la valeur devient disponible à 09:00 CET, après la publication
finale éventuelle. Le test du store vérifie qu'elle demeure invisible juste
avant cet instant. La série ne commence qu'en octobre 2019.

EUR/USD est une référence officielle « USD par EUR » disponible depuis janvier
1999. La BCE la publie autour de 16:00 CET/CEST les jours ouvrés, hors fermetures
TARGET ; cette heure n'étant pas une borne garantie, le provider l'expose au
premier jour TARGET suivant. Le calendrier est le même que pour l'€STR et les
tests contrôlent le passage de Pâques. Cette série peut être un indicateur macro
ou de valorisation de référence, mais jamais un prix d'exécution FX.

### Courbe souveraine euro — périmètre recommandé

Le dataset officiel `YC` fournit des courbes spot, forward et par pour la zone
euro à composition changeante (`U2`). Pour commencer, retenir deux séries spot
AAA, en pourcentage annuel et estimation Svensson :

- `YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_2Y` ;
- `YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y`.

La pente 10Y–2Y est calculée localement en points de pourcentage, sans
interpolation des jours absents. Le connecteur stocke la disponibilité BCE à
12:00 CET et le filtre `as_of` reste strict.
`G_N_A` désigne les obligations gouvernementales nominales des émetteurs AAA ;
`G_N_C` (tous ratings) est une variante possible, mais ne doit pas être
substituée silencieusement. La pente `ECB_EUR_YC_10Y2Y` est désormais calculée
en mémoire, uniquement aux dates communes et avec le maximum des deux heures de
publication ; elle n'est jamais persistée dans `macro_series`.

## Dépendances locales constatées

| Consommateur | Séries principales | État observé | Consigne d'audit |
|---|---|---|---|
| `app/services.py::compute_macro_regimes` et page Macro | Catalogue de 18 séries FRED | Rafraîchit/cache des données courantes et affiche un régime | Conserver pour lecture courante ; marquer les futures séries selon leur qualité. |
| `attribution/macro_regimes.py` | CPI, chômage, production, Sahm, courbe, inflation anticipée, HY, VIX | Exige que toutes les observations soient `alfred`; sinon renvoie vide | Garde-fou PIT sain, à préserver. |
| `analytics/regional_equity.py` | Taux, HY, CLI OCDE, `DEXUSEU` | Lit les dernières observations disponibles | Diagnostic seulement tant que le statut PIT n'est pas promu. |
| `analytics/fixed_income_monitor.py` | Courbe, crédit, inflation, NFCI/ANFCI | Utilise des observations macro en cache | Conserver les libellés de qualité ; ne pas qualifier l'historique ICE de long. |
| `analytics/commodity_monitor.py` | `DFII10`, `DTWEXBGS`, CPI | Analyse de moteurs macro | `DTWEXBGS` doit rester « dollar broad », jamais DXY. |
| MCP `get_macro_series` | Séries FRED locales | Expose un filtre `as_of` du store | Ne pas promettre un PIT historique complet avant ingestion de vintages. |

## Anomalies et actions avant connecteurs

1. Le commentaire de `regional_equity.py` décrivant le HY US comme « full depth »
   ne correspond pas à la couverture FRED locale (2023-10-10 → 2026-10-23) ni à
   la restriction ICE documentée. C'est une correction documentaire à prévoir.
2. La page Macro ne doit pas appeler « temps réel » des observations quotidiennes
   arrêtées au 2026-10-23 et des NFCI/ANFCI arrêtés au 2026-10-16.
3. `WM2NS` existe, mais n'est pas une validation de `M2SL`; aucune substitution
   de fréquence ou de définition ne sera faite.
4. Le connecteur ALFRED existe déjà : le besoin futur est un calendrier de
   millésimes et une persistance complète, pas un nouveau fournisseur parallèle.

## Sources externes vérifiées

- FRED indique que les requêtes par défaut reflètent les informations connues
  aujourd'hui, tandis que les périodes temps réel peuvent être paramétrées :
  [FRED Real-Time Periods](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html).
- La Chicago Fed confirme que NFCI/ANFCI sont publiés à 08:30 ET le mercredi,
  pour les données arrêtées au vendredi précédent, avec révisions possibles :
  [NFCI Current Data](https://www.chicagofed.org/research/data/nfci/current-data).
- FRED confirme la restriction de trois ans à compter d'avril 2026 pour l'OAS HY
  ICE BofA et ses conditions de réutilisation :
  [BAMLH0A0HYM2](https://fred.stlouisfed.org/series/BAMLH0A0HYM2).
- La BCE documente le dataset `YC`, les courbes Svensson et la disponibilité
  depuis le 6 septembre 2004 : [méthodologie](https://data.ecb.europa.eu/methodology/yield-curves),
  [série AAA 10 ans](https://data.ecb.europa.eu/data/datasets/YC/YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y).

## Prochaine porte de promotion

Avant de promouvoir une série existante dans un backtest, ajouter des tests
offline couvrant sa date/heure réelle de publication, le comportement à une
révision, le décalage vers l'exécution suivante et l'absence de fuite future.
Les connecteurs BCE `YC` et Cboe sont livrés. Les connecteurs supplémentaires
exigent le même niveau de qualification.
