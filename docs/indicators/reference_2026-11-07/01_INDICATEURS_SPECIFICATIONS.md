# Catalogue technique des indicateurs — conventions et calculs

**Objectif :** tous les indicateurs utiles à l'étude d'une stratégie ETF x1/x2 + réserve courte + rotations, mais **implémenter uniquement ce que la qualité des données permet de défendre**. Le détail opérationnel, le provider et la priorité sont dans `indicators_registry.csv`.

## 0. Niveaux de décision sur les indicateurs

- **`GO`** : calcul déterministe à partir de séries de prix/volume **validées** ou donnée officielle dont la date de publication est connue ; exploitable en backtest après tests de qualité/PIT.
- **`CONDITIONNEL`** : gratuit potentiel, mais profondeur, provenance, licence ou *point-in-time* à confirmer ; peut être collecté/affiché, **interdit comme entrée de backtest tant que non validé**.
- **`DIFFERE`** : pas de source gratuite suffisamment fiable et historique confirmé ; **documentation uniquement, aucun faux signal**.
- Les niveaux sont **des candidatures, pas des affirmations que le dépôt ou le provider est déjà fonctionnel**. Les prix Yahoo restent conditionnels jusqu'au contrôle des symboles/ajustements.
- `P0` critique (base), `P1` important (analyse sectorielle / robustesse), `P2` recherche avancée (uniquement si fiable).

## 1. Base de données de prix : préalable à tous les indicateurs

Séries minimales par ETF : `date`, `open`, `high`, `low`, `close_raw`, `close_adjusted` **ou** `total_return`, `volume` (si disponible), `distributions`, `split_factor`, `currency`, `trading_venue`, `isin`, `source`, `available_at`, `quality_status`.

- D'abord l'**ISIN** (identifie le fonds/part), puis la **place + devise + ticker** (identifie une ligne de cotation). Plusieurs tickers peuvent désigner le même ISIN.
- Pour le marché, utiliser des prix ajustés correspondant à une série de rendement total si les distributions sont correctement prises en compte. Pour le calcul du RSI/ATR, décider si utiliser les OHLC ajustés cohérents ou une variante basée sur closes ; **jamais H/L bruts et Close ajusté mélangés**.
- Si les prix sont en USD, la performance du portefeuille et du benchmark en EUR doit être calculée par conversion correcte des niveaux, sans double conversion des fonds déjà négociés en EUR ; attention au décalage de clôture et au marché des changes.
- Pour x2, la série ETF réelle est prioritaire. Un x2 synthétique futur devra rester `simulated=true` et **n'est pas dans le scope de cette étape**. Ne jamais prendre `2 × performance cumulée` comme historique x2.
- Minimum qualité : historique début/fin, couverture de jours ouvrés adaptés au calendrier de la place, taux de trous, doublons, anomalies, splits, mouvements atypiques, comparaison émetteur/2e source sur échantillons, dates d'introduction. Le calcul peut être disponible sur un historique court mais doit être étiqueté comme tel.

## 2. Définitions de référence — prix, tendance et momentum

Soit `P_t` le prix *total return/adjusted* validé à la clôture t, `r_t=P_t/P_(t-1)-1` le rendement simple quotidien, et `L` un nombre de séances de l'instrument (pas de jours calendaires).

| ID/famille | Formule / convention à vérifier dans le dépôt | Paramétrage |
|---|---|---|
| `RET` | `P_t/P_(t-L)-1` ; ne pas confondre rendement de prix vs total return | 1, 5, 20, 60, 126, 252 séances |
| `SMA` | Moyenne simple de `P` sur les **L dernières séances incluant t** | 20, 50, 100, 200 |
| `EMA` | Moyenne exponentielle des `P` selon une initialisation documentée | 12, 26, 50, 200 |
| `DIST_SMA` | `P_t/SMA_L(t)-1` ; dimension sans unité, signe conservé | 50 et 200 |
| `SMA_SLOPE` | `SMA_200(t)/SMA_200(t-20 ou 60)-1` | 20, 60 |
| `MOM_ABS` | `P_t/P_(t-L)-1` ; option 12–1 mois = `P_(t-21)/P_(t-252)-1` | 21, 63, 126, 252, 252–21 |
| `MOM_REL` | comparer performances **même devise/horizon**, par `[(1+R_actif)/(1+R_World)]-1`, pas simple soustraction si convention multiplicative | mêmes horizons |
| `MA_CROSS` | indicateur binaire MM50 au-dessus de MM200 ; pas de décision de trading associée | 50/200 |
| `HIGH_52W` | `P_t/max(P_(t-251)..P_t)-1`, diagnostic de distance au sommet récent | 252 |
| `DD` | `P_t/max_(s<=t)P_s -1` ; version rolling 252 aussi | depuis début / 252 |
| `ADX` | DMI/ADX de Wilder ; nécessite OHLC cohérents et suffisamment de données | 14 |
| `MACD` | `EMA12−EMA26`, signal `EMA9(MACD)`, histogramme = différence | 12/26/9 |

Ne pas imposer des signaux achat/vente ou seuils sur ces valeurs. Un indicateur brut n'est pas encore une stratégie.

## 3. Volatilité, risque et levier

| ID/famille | Calcul et conventions | Paramètres |
|---|---|---|
| `RV` | `std(r) × sqrt(252)` (échantillon `ddof=1`), en décimal/an ; fixer la convention une fois | 10/20/60/126 |
| `EWMA_VOL` | Variance pondérée des `r²`, paramètre `lambda` versionné, annualisation `sqrt(252)` | lambda 0,94 comme hypothèse initiale |
| `DOWNSIDE_VOL` | Semi-déviation des rendements sous un seuil explicite (0 ou taux sans risque correctement converti) | 20/60 |
| `ATR_PCT` | True Range de Wilder / close ajusté cohérent ; ne pas fabriquer de H/L | 14 |
| `VOL_OF_VOL` | Volatilité/variation glissante de RV20, mesurée à partir des RV observées | 20/60 |
| `VIX` | niveau Cboe, **points de volatilité annualisée**, pas % de performance de l'ETF | quotidien |
| `VIX_PERCENTILE` | rang empirique **sur fenêtre passée uniquement**, pas percentile rétrospectif global | 252/756 |
| `VIX_RV_RATIO` | convertir VIX en décimal (`VIX/100`), diviser par RV20 S&P 500 validée ; **ne pas utiliser la RV d'un ETF Europe/EM pour cette mesure US** | 20 |
| `VIX_CURVE` | pentes/ratios VIX9D/VIX et VIX/VIX3M, séries contemporaines et annualisations cohérentes | 9j/30j/3m |
| `VVIX` | valeur officielle Cboe avec timestamp, diagnostics non identiques à RV | quotidien |
| `RISK_ADJ_MOM` | `MOM_ABS_L / (RV_k × sqrt(L/252))`, avec `(L,k)=(63,60)` ou `(126,126)` ; valeur nulle/indisponible si risque nul | 63/126 |
| `CORR_WORLD` | corrélation des rendements EUR synchronisés vs World, paires complètes | 60/120/252 |
| `BETA_WORLD` | `cov(r_asset,r_world)/var(r_world)` sur dates et devise identiques | 60/252 |
| `TRACK_ERROR` | `std(r_asset−r_benchmark) × sqrt(252)` ; ne pas mélanger dates | 252 |

Les volatilités doivent être calculées **sur le sous-jacent x1 aussi** lorsqu'on étudie un ETF x2, et non uniquement sur la série x2 (qui incorpore son propre profil de volatilité).

## 4. Corrections, extension, participation

| ID/famille | Définition | Remarques |
|---|---|---|
| `RSI` | RSI de Wilder sur variations du close ajusté, 14 séances, cas pertes nulles traité | 14 |
| `ZSCORE_LOGPRICE` | `(log(P_t)−moyenne(log P sur L))/std(log P sur L)` ; ne pas mélanger avec z-score des rendements | 60/120 |
| `BOLLINGER_Z` | `(P_t−SMA20)/std(P,20)` ; bandes ±2 écart-types | 20 |
| `MOM_ACCEL` | `MOM_ABS_20(t) - MOM_ABS_20(t-L)`, **L=20 ou 60 séances**, différence de rendements en points (pas ratio de pourcentages) | 20/60 |
| `RISK_REVERSAL_PROX` | choc/retour sur rendements 5/20 jours **proxy descriptif**, pas delta d'options | 5/20 |
| `SECTOR_BREADTH_PROXY` | part des **ETF sectoriels validés** au-dessus de leur MM50/MM200 ; nommé explicitement `proxy ETF secteurs` | 50/200 |
| `EQW_CAPW_SPREAD` | performance equal-weight vs cap-weight **pour un même univers documenté** ; si pas d'ETF fiable, différer | 63/126 |
| `HIGH_LOW_PROXY` | proportion d'ETF sectoriels faisant un plus haut/bas 252j ; ne pas appeler breadth des constituants | 252 |

**Interdit :** calculer la vraie part de 500 actions au-dessus de leur MM200 avec la seule série d'un ETF ; transformer le proxy sectoriel en breadth « constituants » ; reconstruire un univers historique avec la composition d'aujourd'hui (biais survivant).

## 5. Macro, crédit, taux, devise : observations ≠ date de disponibilité

- `BAA10Y` (FRED) : indicateur de spread crédit **Baa**, **pas High Yield OAS**. Ne pas renommer en HY.
- `NFCI`, `ANFCI` : valeurs **hebdomadaires publiées en général le mercredi pour la semaine précédente** ; la date d'observation n'est pas la date de publication. Si date de publication inconnue, signal exclu du backtest jusqu'au mapping/calendrier validé.
- `DGS2`, `DGS10`, `T10Y2Y`, `DGS3MO`, `DFII10` : taux en pourcentage annuel, non rendements d'un ETF.
- `VIXCLS`, `BAA10Y`, indices FRED, données macro : peuvent être révisés ou avoir des conditions de licence. Préférer données Cboe pour VIX et **ALFRED vintages** pour séries macro révisées.
- `BAMLH0A0HYM2` et `BAMLHE00EHYIOAS` : spreads ICE HY limités à **3 années d'observations sur FRED depuis avril 2026** ; donc **pas de signal backtest de longue durée** basé sur leur historique FRED actuel. Collecte récente uniquement ou statut différé pour validation longue.
- `CPIAUCSL`, `UNRATE`, `M2SL`, PMI, OCDE, Eurostat : ne pas utiliser les valeurs finales d'aujourd'hui comme si elles étaient connues à la date passée. Exiger date de publication/vintage ; sinon afficher comme contexte, *pas* comme feature d'optimisation historique.
- `EURUSD`: ECB `EXR.D.USD.EUR.SP00.A` représente **USD pour 1 EUR** ; un actif en USD se convertit en EUR par division par ce taux. Valider la convention avec tests chiffrés.
- `ESTR`: taux annuel en %, convertir en rendement de cash sur intervalle (ACT/360 selon convention) ; ne pas substituer mécaniquement une performance d'ETF monétaire net de frais. Historique €STR à partir de 2019 ; EONIA antérieure seulement avec changement documenté.
- `USD_DXY` : DXY officiel si source licite fiable disponible ; **proxy** FRED `DTWEXBGS` (broad trade weighted USD index) seulement si identifié sous son vrai nom, ce n'est pas le DXY.

## 6. Valorisation, fundamentals, IA et expositions

**Si et seulement si l'historique point-in-time existe :** calculs sur BPA publié, revenus, marge, FCF, ROE/ROIC, CapEx de sociétés US depuis SEC EDGAR, identifiants CIK et dates de dépôt. Stocker la source `accessionNumber`, `filed`, `form`, `fy`, `fp`, `start`, `end`, `unit` ; ne pas sélectionner la dernière valeur retraitée pour un ancien signal. Normaliser unités et exercices décalés. Les dépenses totales d'investissement d'un hyperscaler **ne mesurent pas directement** les dépenses IA.

**Instantané uniquement sauf archives établies :** poids pays/secteurs/Top10, composition physique et thématique des ETF téléchargée chez les émetteurs. Date as-of, date de téléchargement et licence obligatoires. Ne pas rétroprojeter les poids d'aujourd'hui.

**Différé documentaire :** consensus et révisions des BPA, P/E *forward* historiques sectoriels, vraies breadth et compositions historiques, flux ETF UCITS, volatilités implicites historiques Europe si licence/série indisponible, PMI privés sans permission, données alternatives IA propriétaires. Voir `03_INDICATEURS_DIFFERES.md`.

## 7. Test de non-fuite et rendus attendus

Pour tout indicateur, stocker `lookback`, `min_observations`, `signal_timestamp`, `available_at`, `frequency`, `source`, `quality_status`. Un indicateur disponible après la clôture t ne peut servir à une décision réalisée au même prix de clôture t. Les séries **sans date de publication fiable** restent `analysis_only`.

Pour les indicateurs `GO`, livrer aussi : valeur exemple calculée à la main, fenêtre de démarrage (warm-up), traitement NaN/0, choix des calendriers et validation du test de décalage temporel. Pour les `CONDITIONNEL` : résultats de QA + décision explicite. Pour les `DIFFERE` : documentation uniquement.
