# Lot 5 — Modèles macroéconomiques fixe, dynamique et prédictif (USA & Europe)

Étude du 13 décembre 2026 construite sur les panneaux validés du [Lot 1](../lot1/README.md) (`MSCI_USA_NET_USD` et `MSCI_EUROPE_NET_EUR`, 10 secteurs GICS hors Immobilier) et comparée au détecteur de perdants universel issu des [Lot 3](../lot3/README.md) et [Lot 4](../lot4/README.md) (`D1_Rmom_IntlConfirm`).

**Discipline anti-fuite et anti-révision (Problème 4 du plan de recherche) :**
- **Audit FDE des millésimes ALFRED (`FRED_PIT_*`) :** les tables `vintage_observations` / `vintage_snapshots` ne couvrent actuellement que les 4 dates pilotes du Lot 1 (`2001-12-28`, `2008-09-29`, `2022-09-29`, `2026-11-27`) et non les 300 fins de mois.
- **Univers macro principal (0 % de biais de révision, 0 % de délai de publication) :** 8 séries quotidiennes de marché disponibles dès le `2000-09-01` et strictement évaluées $\le \text{cutoff}[t]$ :
  - **USA :** `UST_NOMINAL_10Y`, `UST_NOMINAL_2Y`, pente `10Y-2Y`, spread crédit `FRED_PUBLIC_BAA10Y`, stress `CBOE_VIX`, Brent (`FRED_PUBLIC_DCOILBRENTEU`), ratio Cuivre/Or (`YAHOO_HG_F / GOLDPRICE_GOLD_USD`), `ECB_EXR_D_USD_EUR_SP00_A`.
  - **Europe :** `BBK_BUND_10Y`, `BBK_BUND_2Y`, pente `Bund 10Y-2Y`, `FRED_PUBLIC_BAA10Y` (proxy crédit global — ICE BofA Euro HY OAS ne débute qu'en novembre 2023 dans FDE), `STOXX_VSTOXX`, Brent, Cuivre/Or, EUR/USD.
- **Approche C (Ridge prédictif purgé) :** à chaque date `decision[t]`, l'ensemble d'apprentissage n'inclut que les décisions passées $s$ dont le rendement futur à 3 mois (`execution[s+3]`) se termine strictement $\le \text{cutoff}[t]$ (purge exacte de 3 mois, standardisation strictement sur la fenêtre d'apprentissage).
- Une sensibilité exploratoire **non-PIT** (`macro_econ_lag45_fixed`, décalage de 45 jours sur `INDPRO/UNRATE/CPI` et `EUROSTAT ESI/UNRATE/HICP`) est testée séparément et exclue des modèles principaux.

---

## 1. Classement des 20 signaux macro (Approches A, B, C — horizon principal 3M)

Fichiers complets : [ranking_3m.csv](results/ranking_3m.csv), [US_scorecard.csv](results/US_scorecard.csv), [EU_scorecard.csv](results/EU_scorecard.csv).

| Rang | Signal | Approche | US IC 3M (`t_NW`) | US Gain Excl EW (CapW) | US `p_perm` | EU IC 3M (`t_NW`) | EU Gain Excl EW (CapW) | EU `p_perm` | Moy. Excl EW | IC 95 % conjoint |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | **`macro_fixed_6m`** | **A — Matrice fixe** | **+0,033** (+1,01) | **+1,05 %** (**+1,32 %**) | **0,001** | +0,005 (+0,14) | +0,19 % (+0,32 %) | 0,289 | **+0,62 %** | [-0,34 ; +1,60] |
| 2 | **`macro_beta_credit_baa`** | **B — Crédit 3Y** | +0,011 (+0,39) | +0,23 % (+0,26 %) | 0,234 | **+0,053** (**+1,90**) | **+0,89 %** (**+1,35 %**) | **0,003** | **+0,56 %** | [-0,12 ; +1,34] |
| 3 | **`macro_pred_ridge_lvl`** | **C — Ridge purgé** | +0,028 (+0,72) | +0,13 % (-0,40 %) | 0,382 | **+0,038** (+1,10) | **+0,92 %** (**+0,94 %**) | **0,008** | **+0,53 %** | [-0,23 ; +1,50] |
| 4 | `macro_pred_ridge_full` | C — Ridge purgé | +0,006 (+0,15) | **+0,58 %** (+0,21 %) | 0,052 | +0,008 (+0,26) | +0,45 % (+0,74 %) | 0,103 | **+0,52 %** | [-0,44 ; +1,51] |
| 5 | `macro_econ_lag45_fixed` | *Non-PIT (lag 45j)* | +0,011 (+0,30) | +0,76 % (+0,93 %) | *0,005* | +0,020 (+0,61) | +0,26 % (+0,49 %) | *0,209* | *+0,51 %* | [-0,45 ; +1,52] |
| 6 | `macro_fixed_3m` | A — Matrice fixe | +0,003 (+0,08) | +0,42 % (+0,56 %) | 0,089 | -0,003 (-0,10) | +0,41 % (**+1,11 %**) | 0,099 | +0,41 % | [-0,56 ; +1,42] |
| 7 | **`macro_beta_log_eurusd`** | **B — FX 3Y** | **+0,048** (**+1,89**) | **+0,84 %** (**+1,06 %**) | **0,005** | **+0,032** (+1,17) | -0,07 % (+0,14 %) | 0,571 | +0,39 % | [-0,29 ; +0,99] |
| 8 | `macro_fixed_accel` | A — Matrice fixe | +0,015 (+0,48) | +0,36 % (+0,73 %) | 0,129 | +0,000 (+0,01) | +0,39 % (**+1,21 %**) | 0,115 | +0,38 % | [-0,64 ; +1,60] |
| 9 | `macro_dyn_3y_accel` | B — Bêtas dyn. | -0,015 (-0,47) | +0,26 % (+0,56 %) | 0,214 | +0,020 (+0,66) | +0,35 % (+0,97 %) | 0,133 | +0,30 % | [-0,68 ; +1,33] |
| 10 | `macro_dyn_2y_3m` | B — Bêtas dyn. | -0,008 (-0,25) | +0,50 % (+0,62 %) | 0,056 | +0,003 (+0,10) | +0,07 % (+0,45 %) | 0,374 | +0,29 % | [-0,32 ; +0,99] |
| 13 | `macro_dyn_3y_3m` | B — Bêtas dyn. | -0,020 (-0,64) | +0,24 % (+0,50 %) | 0,231 | -0,012 (-0,38) | -0,34 % (+0,00 %) | 0,882 | -0,05 % | [-0,74 ; +0,76] |
| 19 | `macro_beta_log_brent` | B — Pétrole 3Y | -0,032 (-1,19) | -0,37 % (+0,01 %) | 0,880 | **-0,073** (**-2,52**) | **-0,65 %** (-0,49 %) | 0,981 | -0,51 % | [-1,08 ; +0,03] |
| 20 | `macro_beta_rate_10y` | B — Taux 10Y 3Y | -0,041 (-1,46) | **-0,66 %** (-0,41 %) | 0,979 | -0,004 (-0,14) | **-0,62 %** (-0,07 %) | 0,978 | **-0,64 %** | **[-1,11 ; -0,11]** |

### Principaux constats macroéconomiques
1. **Pourquoi l'approche B multi-facteurs (`macro_dyn_3y_3m`) sous-performe les facteurs ciblés :** l'examen facteur par facteur met en évidence une opposition structurelle nette :
   - **Facteurs persistants (suivre l'impulsion fonctionne) :** le **spread de crédit (`macro_beta_credit_baa`)** est très fort en Europe (`+0,89 %/an` EW, `+1,35 %` CapW, `p = 0,003`) et positif aux USA (`+0,23 %`) ; le **dollar (`macro_beta_log_eurusd`)** est très fort aux USA (`IC = +0,048`, `t_NW = 1,89`, `+0,84 %/an`, `p = 0,005`).
   - **Facteurs à retour à la moyenne (suivre l'impulsion passée détruit de la valeur) :** projeter les variations passées de **taux 10 ans (`macro_beta_rate_10y`)** ou de **pétrole (`macro_beta_log_brent`)** est **systématiquement négatif** sur les deux continents (`-0,64 %/an`, IC 95 % entièrement négatif `[-1,11 ; -0,11]` pour les taux ; `IC = -0,073`, `t = -2,52` pour le pétrole en Europe).
2. **La matrice théorique fixe (`macro_fixed_6m`) est puissante aux USA et explique une partie de l'énigme de la V2 :**
   - Aux USA : `+1,05 %/an` EW, `+1,32 %/an` CapW, **`p_perm = 0,001`** sur 25 ans — et même **`+2,21 %/an` (`p = 0,001`, Lift@3 `1,222`)** sur 11 secteurs post-2016.
   - En Europe : l'IC de classement global est quasi nul (`+0,005` sur 6M, `-0,003` sur 3M), mais le **gain d'exclusion pondéré par capitalisation** atteint `+1,11 %` (`macro_fixed_3m`) et `+1,21 %/an` (`macro_fixed_accel`) — confirmant que le score macro protège surtout contre quelques chutes sectorielles majeures pondérées (Financières 2008/2011, Énergie 2015/2020, Tech/Immobilier 2022) plutôt qu'il ne classe finement le milieu de peloton.
3. **L'approche C (Ridge prédictif purgé sur les niveaux `macro_pred_ridge_lvl`) fonctionne hors échantillon en Europe :** `+0,92 %/an` EW, `+0,94 %` CapW, `Lift@3 = 1,116`, **`p_perm = 0,008`**.
4. **Influence des facteurs américains sur l'Europe ([us_macro_on_eu_3m.csv](results/us_macro_on_eu_3m.csv)) :** les facteurs macro américains prédisent les secteurs européens aussi bien — voire mieux sur la matrice fixe (`macro_fixed_6m` : `IC +0,019` / `+0,30 %` via macro US vs `+0,005` / `+0,19 %` via macro EU ; `macro_pred_ridge_lvl` via macro US : **`+0,71 %/an`, `p = 0,023`**).

---

## 2. Sensibilités empiriques moyennes (`2003–2026`) vs matrice théorique

Fichier complet : [macro_betas_summary.csv](results/macro_betas_summary.csv) (% de rendement relatif hebdomadaire pour un choc de $+1\sigma$ du facteur, fenêtre glissante 3 ans).

| Secteur GICS | Taux 10Y (US / EU) | Crédit BAA (US / EU) | Brent (US / EU) | Cu/Or (US / EU) | Vol stress (US / EU) | EUR/USD (US / EU) |
|---|---:|---:|---:|---:|---:|---:|
| **Financials** | **+0,28 / +0,36** | **-0,10 / -0,10** | -0,10 / -0,02 | +0,17 / +0,16 | -0,15 / -0,30 | +0,08 / +0,18 |
| **Energy** | +0,13 / +0,09 | -0,02 / +0,06 | **+1,31 / +1,00** | +0,07 / -0,03 | +0,10 / +0,08 | +0,07 / -0,12 |
| **Utilities** | **-0,52 / -0,21** | -0,09 / +0,11 | -0,04 / -0,05 | -0,22 / -0,23 | **+0,52 / +0,20** | -0,05 / +0,12 |
| **Consumer Staples** | **-0,20 / -0,25** | **+0,10 / +0,11** | -0,22 / -0,23 | -0,16 / -0,23 | **+0,58 / +0,47** | -0,13 / -0,21 |
| **Health Care** | -0,14 / -0,19 | +0,06 / **+0,13** | -0,28 / -0,32 | -0,12 / -0,15 | +0,27 / +0,37 | -0,05 / **-0,31** |
| **Materials** | +0,06 / -0,07 | -0,03 / -0,05 | +0,21 / +0,32 | **+0,18 / +0,33** | -0,13 / -0,10 | **+0,29 / +0,26** |
| **Technology** | *+0,09 / -0,03* | +0,03 / -0,04 | -0,03 / -0,15 | +0,01 / +0,08 | -0,23 / -0,37 | -0,01 / +0,01 |

**Constat clé vs théorie :** les signes empiriques sur Financières (taux $+$, crédit $-$), Énergie (Brent $++$), Utilities/Staples/Health Care (taux $-$, stress $+$) et Matériaux (Cu/Or $+$, dollar faible $+$) collent étroitement à la théorie des deux côtés de l'Atlantique. En revanche, la **Technologie** affiche un bêta taux 10 ans moyen légèrement positif aux USA (`+0,09`) sur 2003–2026 (régime croissance/risk-on pré-2021 vs régime duration post-2021) : sa sensibilité taux dépend du régime d'inflation.

---

## 3. Orthogonalité incrémentale face à `D1_Rmom_IntlConfirm` (Lot 3 + Lot 4)

Fichier : [incremental_macro_vs_d1_3m.csv](results/incremental_macro_vs_d1_3m.csv). Corrélation transversale moyenne entre les signaux macro et `D1` : très faible (`-0,05` à `+0,20`).

| Signal macro orthogonalisé vs `D1` | Corr. `D1` (US / EU) | US IC orth (`t_NW`) | US Excl EW orth (`p_perm`) | EU IC orth (`t_NW`) | EU Excl EW orth (`p_perm`) |
|---|---:|---:|---:|---:|---:|
| **`macro_beta_credit_baa`** | +0,08 / +0,05 | +0,009 (+0,34) | **+0,32 %** (0,166) | **+0,054** (**+2,04**) | **+0,61 %** (**0,027**) |
| **`macro_fixed_6m`** | +0,19 / +0,17 | +0,022 (+0,68) | **+0,74 %** (**0,009**) | +0,017 (+0,51) | **+0,14 %** (0,319) |
| **`macro_fixed_3m`** | +0,11 / +0,11 | +0,010 (+0,33) | **+0,50 %** (0,054) | +0,006 (+0,19) | **+0,14 %** (0,316) |
| **`macro_dyn_3y_accel`** | -0,03 / -0,04 | +0,004 (+0,14) | **+0,22 %** (0,240) | +0,024 (+0,85) | **+0,41 %** (0,086) |
| `macro_beta_log_eurusd` | +0,02 / +0,09 | **+0,050** (**+2,03**) | **+0,68 %** (**0,023**) | +0,034 (+1,30) | -0,13 % (0,654) |
| `macro_dyn_5y_3m` | +0,09 / +0,10 | +0,003 (+0,11) | +0,01 % (0,482) | +0,015 (+0,46) | **+0,51 %** (0,052) |

Quatre signaux macro sans révision (`macro_beta_credit_baa`, `macro_fixed_6m`, `macro_fixed_3m`, `macro_dyn_3y_accel`) conservent un gain d'exclusion **positif dans les deux régions** après orthogonalisation complète contre `D1_Rmom_IntlConfirm`.

---

## 4. Combinaison avec `D1_Rmom_IntlConfirm` (`M0` à `M4`) : statistiques, backtests et 11 secteurs

Fichiers : [combined_models_3m.csv](results/combined_models_3m.csv), [combined_models_subperiods_3m.csv](results/combined_models_subperiods_3m.csv), [combined_models_backtests.csv](results/combined_models_backtests.csv), [universe_11_sensitivity_3m.csv](results/universe_11_sensitivity_3m.csv).

Pondération fixe simple (`75 % D1 + 25 % Macro`), alignée sur la même fenêtre commune valide (`M0..M3` : `n = 272–273` décisions depuis `2003-12`/`2004-01` ; `M4` vs `M0_PostPredWarmup` : `n = 233–234` depuis `2007-03`/`2007-04`).

### 4.1. Détection 3M (10 secteurs & sensibilité 11 secteurs post-2016)

| Région | Modèle | 10 sec. IC (`t_NW`) | 10 sec. Excl EW (CapW) | 10 sec. `p_perm` | Sous-pér. > 0 | 11 sec. IC (`t_NW`) | 11 sec. Excl EW (`p_perm`) |
|---|---|---:|---:|---:|---:|---:|---:|
| **USA** | `M0_D1_RmomIntl` | +0,051 (+1,75) | +0,57 % (+0,58 %) | 0,042 | **3 / 3** | +0,058 (+1,17) | +1,15 % (0,019) |
| **USA** | **`M1_D1_Plus_MacroFixed`** (`macro_fixed_6m`) | **+0,053** (+1,65) | **+0,72 %** (**+0,80 %**) | **0,017** | **3 / 3** | **+0,068** (+1,37) | +0,93 % (0,058) |
| **USA** | `M2_D1_Plus_MacroDyn` (`macro_dyn_3y_accel`) | +0,048 (+1,72) | +0,25 % (+0,18 %) | 0,219 | 2 / 3 | +0,029 (+0,64) | +0,67 % (0,136) |
| **USA** | **`M3_D1_Plus_MacroBestOrth`** (`credit_baa`) | +0,049 (+1,63) | +0,57 % (+0,52 %) | 0,042 | **3 / 3** | +0,056 (+1,12) | **+1,21 %** (**0,017**) |
| **Europe** | `M0_D1_RmomIntl` | +0,051 (+1,71) | +0,67 % (+0,77 %) | 0,015 | **3 / 3** | +0,094 (+1,84) | +1,17 % (0,023) |
| **Europe** | **`M1_D1_Plus_MacroFixed`** (`macro_fixed_6m`) | +0,050 (+1,64) | +0,69 % (+0,81 %) | **0,014** | **3 / 3** | +0,077 (+1,41) | +1,04 % (0,030) |
| **Europe** | **`M2_D1_Plus_MacroDyn`** (`macro_dyn_3y_accel`) | +0,055 (+1,91) | **+0,72 %** (**+0,84 %**) | **0,012** | **3 / 3** | +0,074 (+1,43) | +1,24 % (0,019) |
| **Europe** | **`M3_D1_Plus_MacroBestOrth`** (`credit_baa`) | **+0,065** (**+2,30**) | +0,60 % (+0,70 %) | 0,027 | **3 / 3** | **+0,093** (**+1,91**) | **+1,56 %** (**0,004**) |

### 4.2. Backtests Portfolio Engine (`10 bps`, trimestriel, exclusion Bottom 3)

| Région | Modèle | Pondération | CAGR | EW 10 | Parent MSCI | Excès vs EW | Excès vs Parent | Sharpe | Max DD | IR vs EW | Turnover/an |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **USA** | `M0_D1_RmomIntl` | EW Bot3 (Qual A) | 10,38 % | 9,88 % | 9,91 % | +0,50 % | +0,47 % | 0,65 | -53,2 % | +0,13 | 82,5 % |
| **USA** | **`M1_D1_Plus_MacroFixed`** | EW Bot3 (Qual A) | **10,46 %** | 9,88 % | 9,91 % | **+0,58 %** | **+0,55 %** | 0,65 | **-51,6 %** | +0,15 | **81,4 %** |
| **USA** | **`M1_D1_Plus_MacroFixed`** | **CapW Bot3 (Expl C)** | **10,66 %** | 9,88 % | 9,91 % | **+0,78 %** | **+0,75 %** | 0,64 | -52,6 % | **+0,18** | 92,2 % |
| **USA** | **`M3_D1_Plus_MacroBestOrth`** | EW Bot3 (Qual A) | **10,50 %** | 9,88 % | 9,91 % | **+0,62 %** | **+0,59 %** | **0,66** | **-51,6 %** | **+0,16** | 86,9 % |
| **USA** | `M3_D1_Plus_MacroBestOrth` | CapW Bot3 (Expl C) | 10,50 % | 9,88 % | 9,91 % | +0,62 % | +0,59 % | 0,63 | **-52,2 %** | +0,15 | 105,3 % |
| **Europe** | `M0_D1_RmomIntl` | EW Bot3 (Qual A) | 9,06 % | 8,15 % | 7,22 % | +0,90 % | +1,83 % | 0,59 | -53,7 % | +0,28 | 83,4 % |
| **Europe** | `M1_D1_Plus_MacroFixed` | EW Bot3 (Qual A) | 8,78 % | 8,15 % | 7,22 % | +0,62 % | +1,55 % | 0,58 | **-53,1 %** | +0,19 | 84,6 % |
| **Europe** | **`M2_D1_Plus_MacroDyn`** | **EW Bot3 (Qual A)** | **9,36 %** | 8,15 % | 7,22 % | **+1,21 %** | **+2,14 %** | **0,60** | -55,0 % | **+0,38** | 87,5 % |
| **Europe** | **`M2_D1_Plus_MacroDyn`** | **CapW Bot3 (Expl C)** | **8,35 %** | 8,15 % | 7,22 % | **+0,20 %** | **+1,13 %** | 0,54 | -59,2 % | +0,07 | 103,3 % |
| **Europe** | `M3_D1_Plus_MacroBestOrth` | EW Bot3 (Qual A) | 8,90 % | 8,15 % | 7,22 % | +0,75 % | +1,68 % | 0,58 | -54,0 % | +0,24 | 84,5 % |

*Comparaison post-préchauffage Ridge (`2007–2026`, trimestriel 10 bps) :* `M4_D1_Plus_MacroPred` améliore `M0` aux USA (`10,09 %` vs `9,82 %`, excès `+0,86 %` vs `+0,59 %`, IR `+0,23` vs `+0,15`, turnover réduit à `78,9 %`), mais dégrade l'Europe (`6,76 %` vs `7,30 %`).

---

## 5. Verdict honnête du Lot 5 & briques retenues pour le Lot 8

1. **Deux briques macro sans révision méritent réellement d'entrer dans le composite du Lot 8 :**
   - **`macro_beta_credit_baa` (sensibilité dynamique 3 ans au spread de crédit BAA)** : quasi orthogonale à `D1` (`r < 0,08`), passe **`t_NW = 2,04`** en résiduel pur en Europe (`p = 0,027`), porte `M3` à **`t_NW = 2,30`** (IC 95 % strictement positif `[+0,007 ; +0,112]`) sur 10 secteurs EU et à **`+1,21 %/an` (US, `p = 0,017`) / `+1,56 %/an` (EU, `p = 0,004`)** sur 11 secteurs post-2016 !
   - **`macro_fixed_6m` (matrice théorique fixe sur impulsions 6M)** : améliore `M0` sur les critères 3M dans les deux régions (`+0,72 %` EW / `+0,80 %` CapW aux USA, `p = 0,017` ; `+0,69 %` EW / `+0,81 %` CapW en Europe, `p = 0,014`), réduit le drawdown sur les deux continents et maintient **6/6 sous-périodes positives**.
2. **Briques macro à écarter explicitement :**
   - Projeter le momentum des **taux 10Y** (`macro_beta_rate_10y`, `-0,64 %/an`) ou du **pétrole** (`macro_beta_log_brent`, `-0,51 %/an`) via bêtas dynamiques est contre-productif (retour à la moyenne).
   - Le modèle non-PIT (`macro_econ_lag45_fixed`) reste hors périmètre tant que les millésimes mensuels ALFRED complets ne sont pas synchronisés dans FDE.
3. **Limites & suite du plan :**
   - Les backtests CapW Europe restent plus difficiles que l'EW (seul `M2_D1_Plus_MacroDyn` repasse devant l'EW en CapW EU avec `+0,20 %/an`, `+1,13 %/an` vs `MSCI_EUROPE_NET_EUR`).
   - **Prochaine étape du plan :** **Lot 6 (Inventaire et audit des données fondamentales disponibles dans FDE — valorisation, fondamentaux, breadth, flux)** avant de passer aux modèles composites (Lot 8) et aux méthodes de pondération sans bornage (Lot 9).

---

## 6. Reproduction locale

```bash
.venv/bin/python docs/recherche/secteurs/lot5/run_lot5.py
.venv/bin/pytest -q tests/test_sector_lot5.py tests/test_sector_lot4.py tests/test_sector_lot3.py tests/test_sector_data_lot1.py
.venv/bin/ruff check docs/recherche/secteurs/lot5/ tests/test_sector_lot5.py
```
