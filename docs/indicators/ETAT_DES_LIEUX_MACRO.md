# État des lieux — indicateurs macro existants

**Périmètre :** audit local initial des séries macro du registre ETF.
**Date d'audit :** 2026-11-07.
**Statut du document :** phase A uniquement. Aucun provider, schéma, calcul ou
stratégie n'a été modifié.

## Décision de qualification

`macro_series` contient 272 626 observations réparties sur 56 séries. La table
conserve bien `observation_date`, `publication_date` et `provider`, et
`DataStore.get_macro_series(..., as_of=...)` applique le filtre PIT attendu.
Cependant, le chargement FRED courant conserve principalement une seule valeur
révisée par observation et des heures de publication génériques. À la date de
l'audit, les millésimes ALFRED modernes ne sont pas présents en volume : les
quelques lignes ALFRED de CPI, chômage et activité s'arrêtent autour de 1960.

Donc, une série marquée `EXISTANT_A_CORRIGER` est utilisable pour l'affichage
actuel et l'analyse descriptive, mais est exclue de tout signal/backtest jusqu'à
la validation de son calendrier de disponibilité et, si elle est révisable, de
ses millésimes.

| ID registre | Preuve locale | Couverture observée | Statut | Décision |
|---|---|---|---|---|
| `FRED_NFCI` | `macro_series`, `NFCI`, FRED | 1980-01-04 → 2026-10-16, 2 442 lignes | `EXISTANT_A_CORRIGER` | Affichage seulement : publication effective mercredi 08:30 ET pour la semaine finie vendredi ; séries révisables. |
| `FRED_ANFCI` | `macro_series`, `ANFCI`, FRED | 1980-01-04 → 2026-10-16, 2 442 lignes | `EXISTANT_A_CORRIGER` | Même contrainte NFCI ; pas de signal avant un calendrier/vintage validé. |
| `FRED_BAA10Y` | Aucun identifiant `BAA10Y` en base | — | `MANQUANT_REALISABLE` | Ajouter ultérieurement comme spread Baa, sans le renommer High Yield. |
| `FRED_DGS2` | `DGS2`, FRED | 1976-06-01 → 2026-10-23, 13 149 lignes | `EXISTANT_A_CORRIGER` | Taux en % annuel ; disponibilité de clôture à qualifier pour tout usage décisionnel. |
| `FRED_DGS10` | `DGS10`, FRED | 1962-01-02 → 2026-10-23, 16 909 lignes | `EXISTANT_A_CORRIGER` | Même règle que `DGS2`. |
| `FRED_DGS3MO` | `DGS3MO`, FRED | 1981-09-01 → 2026-10-23, 11 779 lignes | `EXISTANT_A_CORRIGER` | Taux en % annuel ; présent mais absent du catalogue visuel. |
| `FRED_DGS1` | `DGS1`, FRED | 1980-01-01 → 2026-10-23, 12 214 lignes | `EXISTANT_A_CORRIGER` | Taux en % annuel ; présent mais absent du catalogue visuel. |
| `FRED_T10Y2Y` | `T10Y2Y`, FRED | 1976-06-01 → 2026-10-23, 13 149 lignes | `EXISTANT_A_CORRIGER` | Déjà affiché ; valeur négative économiquement valide, pas une anomalie. |
| `FRED_DFII10` | `DFII10`, FRED | 2003-01-02 → 2026-10-23, 6 212 lignes | `EXISTANT_A_CORRIGER` | Taux réel en % annuel ; valeurs négatives possibles et observées. |
| `FRED_DTWEXBGS` | `DTWEXBGS`, FRED | 2006-01-02 → 2026-10-23, 5 430 lignes | `EXISTANT_A_CORRIGER` | Nom obligatoire : dollar US broad trade-weighted, jamais DXY. |
| `FRED_WALCL` | `WALCL`, FRED | 2002-12-18 → 2026-10-21, 1 245 lignes | `EXISTANT_A_CORRIGER` | Hebdomadaire ; publication/éventuelles révisions à qualifier. |
| `FRED_M2SL` | Aucun identifiant `M2SL`; `WM2NS` existe | `WM2NS` : 1981-01-05 → 2026-08-31 | `MANQUANT_REALISABLE` | Ne pas substituer `WM2NS` à `M2SL` sans définition, fréquence et disponibilité documentées. |
| `FRED_CPIAUCSL` | `CPIAUCSL`, FRED + ALFRED partiel | FRED 1960-01 → 2026-09 ; ALFRED 1950-1959 | `EXISTANT_A_CORRIGER` | Série révisable : affichage descriptif seulement ; ALFRED doit couvrir les périodes étudiées. |
| `FRED_UNRATE` | `UNRATE`, FRED + ALFRED partiel | FRED 1960-01 → 2026-09 ; ALFRED 1950-1959 | `EXISTANT_A_CORRIGER` | Même exigence de millésimes que CPI. |
| `FRED_BAMLH0A0HYM2` | FRED | 2023-10-10 → 2026-10-23, 805 lignes | `EXISTANT_A_CORRIGER` | Descriptif/récent uniquement ; interdit pour backtest long. |
| `FRED_BAMLHE00EHYIOAS` | FRED | 2023-10-10 → 2026-10-23, 805 lignes | `EXISTANT_A_CORRIGER` | Descriptif/récent uniquement ; interdit pour backtest long. |
| `VIX` | `VIXCLS`, FRED | 1990-01-02 → 2026-10-23, 9 604 lignes | `EXISTANT_A_CORRIGER` | Indicateur affiché ; source Cboe, heure de disponibilité et contrôle direct à valider. |
| `VIX3M`, `VIX9D`, `VVIX`, `VXEEM` | Aucun identifiant correspondant | — | `MANQUANT_REALISABLE` | Étudier un connecteur Cboe dédié, sans interpolation ni proxy silencieux. |
| `ECB_ESTR` | `EcbProvider`, série BCE `EST.B.EU000A2X2A25.WT` | Historique BCE depuis 2019-10 ; flux réel validé du 2026-11-03 au 2026-11-05 | `EXISTANT_VALIDE` | Source officielle ; disponible le J+1 TARGET après la publication finale de 09:00 CET. Utilisable seulement à partir de 2019-10, pour une décision/exécution strictement postérieure à cette heure. |
| `ECB_EURUSD` | `EcbProvider`, série BCE `EXR.D.USD.EUR.SP00.A` | Historique BCE depuis 1999-01 ; flux réel validé du 2026-11-03 au 2026-11-06 | `EXISTANT_VALIDE` | USD par EUR, référence publiée vers 16:00 CET ; par prudence PIT, disponible en backtest au J+1 TARGET. Indicateur de référence, jamais prix d'exécution. |
| `ECB_ECB_EUR_YC` | Aucun connecteur local ; dataset BCE `YC` qualifié | `YC` disponible depuis 2004-09-06, quotidien ouvré | `MANQUANT_REALISABLE` | Cible : courbe spot zéro-coupon AAA, `YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_2Y` et `SR_10Y`, en % annuel. Rendements modélisés, pas prix tradables. |
| `CASH_RATE_EUR_DAILY` | Aucun calcul dérivé | — | `MANQUANT_REALISABLE` | Ne pas dériver de rendement avant convention ACT/360 et calendrier TARGET explicites. |

### Qualification Cboe VIX — lot P0

La source primaire retenue pour le prochain connecteur est le CSV quotidien
officiel Cboe `VIX_History.csv`, qui publie les clôtures du VIX de 1990 à
aujourd'hui. Un contrôle sans écriture le 2026-11-08 retourne 9 312 lignes,
avec les colonnes `DATE`, `OPEN`, `HIGH`, `LOW`, `CLOSE` et une première date
au 1990-01-02.

Cboe documente le calcul et la dissémination du VIX pendant la session RTH
jusqu'à 16:15 ET. Le connecteur devra donc affecter à chaque clôture quotidienne
une disponibilité PIT à 16:15 heure de New York le jour d'observation, en
tenant compte du changement d'heure. Cette convention interdit toute décision
fondée sur la clôture avant cette heure ; la décision d'exécution relèvera
ultérieurement du moteur de backtest.

Le CSV quotidien n'est pas une archive de millésimes intraday. Il convient pour
un indicateur de clôture non révisable sous cette convention, mais une capture
versionnée à l'ingestion reste nécessaire pour la reproductibilité stricte.

Les dérivés locaux P0 associés sont : percentile empirique VIX sur 252 et 756
clôtures, incluant la clôture courante, et ratio VIX/RV20. Les percentiles sont
exprimés de 0 à 100 et ne sont publiés qu'une fois la fenêtre complète présente.
Pour VIX/RV20, le numérateur VIX en points est converti en décimal avant sa
division par l'écart-type échantillonnal annualisé (`sqrt(252)`) des 20 derniers
rendements simples du **niveau prix** S&P 500. La série S&P 500 doit partager la
date de clôture VIX ; aucune date n'est remplie ou interpolée.

## Contrôles effectués

- Les séries ci-dessus n'ont pas de doublon par `series_id`, `provider` et date
  d'observation ; les valeurs négatives de NFCI/ANFCI, pente 10Y–2Y et taux réel
  sont compatibles avec leur définition économique.
- Les observations quotidiennes les plus récentes s'arrêtent majoritairement au
  2026-10-23 ; NFCI/ANFCI au 2026-10-16. Elles sont donc périmées au jour de cet
  audit et ne doivent pas être présentées comme temps réel.
- Les tests existants couvrent le filtre PIT du store, l'exigence de millésime
  ALFRED et le refus d'une attribution historique stricte alimentée par FRED
  courant. Ils ne couvrent pas encore les calendriers série par série.

## Sources et règles de promotion

- L'API FRED permet de demander observations et périodes temps réel ; par défaut,
  elle renvoie ce qui est connu aujourd'hui. Les séries révisables exigent donc
  ALFRED ou une requête FRED avec période temps réel explicite avant promotion :
  [documentation FRED](https://fred.stlouisfed.org/docs/api/fred/series_observations.html),
  [périodes temps réel](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html).
- La Chicago Fed publie NFCI et ANFCI le mercredi à 08:30 ET pour la semaine
  terminée le vendredi précédent, avec révisions possibles :
  [calendrier NFCI](https://www.chicagofed.org/research/data/nfci/current-data).
- FRED confirme que les OAS ICE ne conservent plus que trois ans d'historique à
  partir d'avril 2026 et impose des restrictions de réutilisation :
  [note BAMLH0A0HYM2](https://fred.stlouisfed.org/series/BAMLH0A0HYM2).
- Le provider BCE emploie les endpoints SDMX officiels et a été validé sans
  persistance le 2026-11-07. L'€STR est publié le jour ouvré TARGET suivant à
  08:00 CET, avec une publication finale à 09:00 CET ; son calendrier applique
  les fermetures TARGET standard (week-ends, Nouvel An, Vendredi saint, lundi
  de Pâques, 1er mai, 25 et 26 décembre). Le taux EUR/USD de référence est
  publié vers 16:00 CET :
  [€STR](https://www.ecb.europa.eu/stats/financial_markets_and_interest_rates/euro_short-term_rate/html/index.en.html),
  [change EUR](https://www.ecb.europa.eu/stats/exchange_rates/html/index.en.html).

- La BCE documente le dataset `YC`, ses courbes estimées et sa couverture depuis
  septembre 2004 : [méthodologie des courbes](https://data.ecb.europa.eu/methodology/yield-curves),
  [série spot AAA 10 ans](https://data.ecb.europa.eu/data/datasets/YC/YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y).

  Pour EUR/USD, l'heure officielle étant « autour de » 16:00 et non une borne
  garantie, le provider décale volontairement l'accessibilité PIT au prochain
  jour TARGET. Cette référence BCE sert à l'analyse macro ; elle ne représente
  pas un prix négociable ni une instruction d'exécution.

- La BCE publie le dataset `YC` chaque jour ouvré depuis le 6 septembre 2004.
  La page méthodologique indique une mise à jour à 12:00 CET et précise qu'il
  n'existe aucune observation lorsque la place de négociation est fermée. La
  cible minimale est la pente `SR_10Y` moins `SR_2Y` de la courbe spot AAA de
  la zone euro à composition changeante ; elle est estimée par Svensson à
  partir d'obligations souveraines et ne représente donc pas une performance
  d'obligation ou d'ETF. La pente est calculée en mémoire seulement sur les
  dates communes, avec comme disponibilité la plus tardive des deux composants.

Une série passera à `EXISTANT_VALIDE` seulement après : source et unité vérifiées,
calendrier de disponibilité testé, couverture suffisante pour l'usage ciblé,
fraîcheur contrôlée, et test de non-fuite déterministe. Pour les séries révisables,
la conservation de millésimes couvrant la période du backtest est obligatoire.
