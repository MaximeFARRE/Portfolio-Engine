# Fournisseurs gratuits, séries à rechercher et univers d'ETF

**État des informations :** vérification des documentations publiques le 7 novembre 2026. Les disponibilités, droits et historiques doivent être **testés depuis le dépôt/environnement cible** avant d'être déclarés opérationnels. **Ne pas créer de nouveaux connecteurs si des équivalents corrects existent déjà.**

## 1. Fournisseurs prioritaires

| Source | Données | Accès/limites | Position Codex | Document officiel |
|---|---|---|---|---|
| **FRED / ALFRED** | Taux US, NFCI, crédit, inflation, chômage, dollar large, millésimes (*vintages*) | API avec clé gratuite ; certaines données tierces ont des restrictions de licence / historique | **Priorité 1** si absent, choisir séries explicites, gérer publication/vintages | https://fred.stlouisfed.org/docs/api/fred/series_observations.html ; https://fred.stlouisfed.org/docs/api/fred/realtime_period.html |
| **Cboe historique** | VIX, VIX9D, VIX3M, VVIX, VXEEM, parfois ratios put/call | CSV/pages publiques ; données historiques détaillées d'options parfois payantes ; conditions d'usage | **Priorité 1** pour volatilité implicite, tests de format/continuité | https://www.cboe.com/tradable_products/vix/vix_historical_data ; https://www.cboe.com/us/options/market_statistics/historical_data/ |
| **ECB/BCE Data Portal** | €STR, EUR/USD, taux européens, courbes souveraines | API SDMX gratuite ; `format=csvdata` ; `includeHistory` existe selon série | **Priorité 1** | https://data.ecb.europa.eu/help/api/data |
| **Yahoo Finance / yfinance** | Historiques ETF UCITS, indices/proxys, distributions, splits | **Non officiel**, destiné recherche personnelle ; trous, erreurs de change/splits, quotas non contractuels | **Candidat**, `GO` uniquement après contrôles par instrument | https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html ; https://github.com/ranaroussi/yfinance |
| **Émetteurs UCITS (iShares, Amundi, Xtrackers, VanEck, etc.)** | KID, indice suivi, ISIN, TER, réplication, holdings actuels, sometimes NAV/performances | Documents et téléchargements hétérogènes ; historiques de compositions limités, droits d'usage à valider | Référentiel instruments / contrôle croisé ; snapshots horodatés | https://www.ishares.com ; https://www.amundietf.fr ; https://etf.dws.com |
| **SEC EDGAR** | Bilans US (10-K/10-Q), revenus, capex, FCF publié, historique de filings | API publique sans clé ; identifier User-Agent ; max 10 requêtes/s ; données IFRS/GAAP variables | Phase ultérieure si code existant, `filing_date` requis | https://www.sec.gov/search-filings/edgar-application-programming-interfaces ; https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data |
| **Chicago Fed** | NFCI/ANFCI officiel | Hebdomadaire, publication mercredi généralement | Contrôle calendrier / source alternative FRED | https://www.chicagofed.org/research/data/nfci/current-data |
| **Eurostat / OCDE** | Inflation, PMI publics/proxys, conjoncture, activité | API gratuites, historiques généralement révisés ; Eurostat n'archive pas les versions via API standard | Diagnostics macro ou backtest seulement avec vraie date de connaissance | https://ec.europa.eu/eurostat/en/web/user-guides/data-browser/api-data-access/api-introduction ; https://www.oecd.org/en/data/insights/data-explainers/2024/09/api.html |
| **CFTC** | Commitments of Traders (positionnement futures) | Archives officielles gratuites, calendrier hebdomadaire | P2 optionnel après mappage contrats et disponibilité | https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalCompressed/index.htm |

**À ne PAS prendre comme base Europe UCITS gratuite sans preuve :** Twelve Data (plan Basic restreint à certains marchés, notamment pas les places européennes couvertes par les offres payantes), EODHD (plan gratuit très court, vérification indépendante insuffisante pour tester depuis 2000), agrégateurs de fundamentals gratuits avec historiques/consensus incertains. Stooq peut servir de recoupement sur un échantillon **après** test des symboles/termes de licence ; ce n'est pas un provider de secours automatiquement universel.

## 2. Séries FRED à auditer (vérifier code, disponibilité, unité et conditions d'usage)

| Code FRED | Nom / rôle | Priorité | Vigilance |
|---|---|---|---|
| `VIXCLS` | VIX de référence FRED | P1 | Cboe primaire, comparer valeurs |
| `NFCI`, `ANFCI` | conditions financières Chicago Fed | P1 | **hebdomadaire**, publication différée, vintages |
| `BAA10Y` | Moody's Baa vs Treasury 10Y | P1 | spread Baa ≠ HY ; restrictions licence Moody's |
| `BAMLH0A0HYM2` | ICE BofA US HY OAS | P1 **récent / documentation historique** | FRED limité à 3 ans depuis avril 2026 |
| `BAMLHE00EHYIOAS` | ICE BofA Euro HY OAS | P1 **récent / documentation historique** | même limite sur la famille ICE, vérifier série avant activation |
| `DGS2`, `DGS10`, `DGS3MO`, `DGS1` | taux US 2, 10 ans, 3 mois, 1 an | P1 | valeurs % p.a. |
| `T10Y2Y` | courbe des taux 10–2 ans | P1 | peut aussi se calculer DGS10-DGS2 |
| `DFII10` | taux réel US 10 ans indexé inflation | P2 | convention instrument |
| `WALCL` | actifs du bilan Fed | P2 | fréquence hebdomadaire |
| `M2SL` | M2 US | P2 | révisions et fréquence mensuelle |
| `CPIAUCSL`, `UNRATE` | CPI et chômage US | P2 | indispensable d'utiliser la date de publication et/ou vintages ALFRED |
| `DTWEXBGS` | Dollar US trade-weighted **broad** | P1 | **n'est pas DXY** ; fréquence et base propres |

Lien série : `https://fred.stlouisfed.org/series/<CODE>` ; API : `https://api.stlouisfed.org/fred/series/observations?series_id=<CODE>&api_key=...&file_type=json`. Clés à lire dans variables d'environnement, jamais commit.

**Vérification importante :** FRED signale explicitement la limite de 3 ans depuis avril 2026 pour les séries ICE BofA OAS : https://fred.stlouisfed.org/series/BAMLH0A0HYM2 . Aucun chargement rétrospectif fictif de ces spreads avant l'historique réel accessible.

## 3. Séries BCE prioritaires

- `EST.B.EU000A2X2A25.WT` : €STR quotidien ; taux en **% annualisé**, opérationnel depuis 2019 ; pour réserve court terme, versionner les règles de capitalisation.
- `EXR.D.USD.EUR.SP00.A` : taux de référence EUR/USD **USD par EUR** ; jamais supposer l'inverse.
- `YC` : courbe des taux souverains zone euro ; inspecter les dimensions exactes avant de coder une série de maturité.

API : `https://data-api.ecb.europa.eu/service/data/EST/EST.B.EU000A2X2A25.WT?format=csvdata` et `https://data-api.ecb.europa.eu/service/data/EXR/EXR.D.USD.EUR.SP00.A?format=csvdata`.

## 4. Séries Cboe prioritaires

- VIX historique quotidien : https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv
- VIX3M historique quotidien : https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX3M_History.csv
- Page officielle avec autres indices (VIX9D, VVIX, VXEEM) : https://www.cboe.com/tradable_products/vix/vix_historical_data
- Cboe put/call : https://www.cboe.com/us/options/market_statistics/historical_data/ — archive par périodes, **ne pas considérer une série continue complète comme acquise**.

Contrôle automatique : dates, coupures, doublons, valeur positive/plausible, décalage fuseau US vs Europe, fenêtre d'historique réelle et droit d'usage.

## 5. Univers ETF à identifier (périmètre de recherche, PAS ordre d'achat)

### 5.1. Indices d'allocation : paires x1/x2

Les ISIN ci-dessous sont des **candidats déjà évoqués** ; Codex doit vérifier **KID/prospectus émetteur, disponibilité au 07/11/2026, place de cotation, devise, part, indice exact, frais, réplication et ticker Yahoo**. Les indices dont les profils diffèrent **ne sont pas des paires interchangeables**.

| Exposition sous-jacente | ETF x1 candidat ISIN | ETF x2 candidat ISIN | Remarque |
|---|---|---|---|
| MSCI World | `IE00B4L5Y983` | `FR0014010HV4` | x2 journalier MSCI World, historique possiblement court |
| S&P 500 | `IE00B5BMR087` | `LU0411078552` | x2 quotidien, réplication synthétique |
| Nasdaq-100 | `IE00B53SZB19` | `FR0010342592` | x2 Nasdaq-100 ; vérifier la devise et l'indice exact |
| MSCI USA | `IE00BJ0KDR00` | `FR0010755611` | USA ≠ S&P 500 |
| STOXX Europe 600 | `LU0908500753` | **non confirmé** | ne pas remplacer par EURO STOXX 50 en prétendant même indice |
| EURO STOXX 50 | `IE00B53L3W79` | `FR0010468983` | eurozone ≠ Europe 600 |
| MSCI Emerging Markets | `IE00B4L5YC18` | **non confirmé** | pas de x2 fictif dans le catalogue réel |

**Pour cette phase, récupérer les données des produits existants / vérifier la couverture ; ne pas coder de reconstruction d'ETF x2 synthétiques ni de logique de bascule x1/x2.**

### 5.2. Rotation sectorielle (candidats UCITS)

| Secteur | ISIN candidat |
|---|---|
| Technologies de l'information monde | `IE00BM67HT60` |
| Communication monde | `IE00BM67HR47` |
| Consommation discrétionnaire monde | `IE00BM67HP23` |
| Consommation de base monde | `IE00BM67HN09` |
| Santé monde | `IE00BM67HK77` |
| Finance monde | `IE00BM67HL84` |
| Industrie monde | `IE00BM67HV82` |
| Énergie monde | `IE00BM67HM91` |
| Matériaux monde | `IE00BM67HS53` |
| Services aux collectivités monde | `IE00BM67HQ30` |
| Immobilier coté monde (indice différent) | `LU1437018838` |

**Attention :** certains univers sectoriels excluent l'immobilier ou utilisent une méthodologie différente ; ne pas calculer un rendement sectoriel relatif sans contrôler comparabilité des indices.

### 5.3. Thématiques IA et cycles

| Thème | ISIN candidat |
|---|---|
| Artificial Intelligence & Big Data | `IE00BGV5VN51` |
| Semi-conducteurs | `IE00BMC38736` |
| Infrastructure IA | `IE000X59ZHE2` |
| Data centers / infrastructure digitale | `IE00BMH5Y327` |
| Défense | `IE000YYE6WK5` |
| IA — Adopters & Applications | `IE000Q9W2IR3` |

Ces ETF ont des univers et dates de lancement spécifiques. Les traiter d'abord comme **observables**, pas nécessairement comme instruments immédiatement éligibles aux backtests longs.

### 5.4. Réserve et défensifs

| Fonction | ISIN candidat |
|---|---|
| Monétaire EUR overnight XEON | `LU0290358497` |
| Monétaire EUR overnight CSH | `FR0010510800` |
| Obligations État EUR 0–1 an | `IE000WV38GP5` |
| Obligations État EUR 1–3 ans | `IE00B3VTMJ91` |
| Actions min vol globales | `IE00B8FHGS14` |

Éviter la confusion : **ETF monétaire / swap / €STR ≠ risque nul ni rendement identique au taux brut**, et un 1–3 ans présente un risque de duration supérieur à la réserve monétaire.

## 6. Format d'un rapport de couverture des ETF

Créer si absent une table de diagnostics :

```text
isin | instrument_name | underlying_index | leverage_factor | reset_frequency
listing_ticker | exchange | trading_currency | share_class_currency
first_available_date | last_available_date | number_of_sessions | missing_rate
price_type | distributions_present | provider | secondary_check | usable_for_backtest
notes | last_checked_at
```

**Aucune sélection automatique basée sur le ticker seul.** Les performances du benchmark doivent être en **EUR total return** ou en proxy ETF MSCI World explicitement documenté ; ne jamais présenter une série ETF comme un historique officiel MSCI.
