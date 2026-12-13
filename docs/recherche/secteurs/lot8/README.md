# Lot 8 — Sélection, matrices de redondance, modèles composites (`M0`–`M6`) et Double Score

Étude du 13 décembre 2026 assemblant les briques validées des [Lot 3](../lot3/README.md), [Lot 4](../lot4/README.md) et [Lot 5](../lot5/README.md) (le Lot 7 fondamental ayant été différé suite à l'audit [Lot 6](../lot6/README.md)) sur les panneaux [Lot 1](../lot1/README.md) (`MSCI_USA_NET_USD` et `MSCI_EUROPE_NET_EUR`).

Les panneaux mensuels figés des scores composites (`M0`, `M3`, `M4`, `Score_Attractiveness`, `M5`, `M6`, `M6_Prob_Bot3`, 10 et 11 secteurs) sont exportés dans `docs/recherche/secteurs/lot8/results/panels/` pour être réutilisés à l'identique dans les Lots 9, 10 et 11.

---

## 1. Analyse de redondance des 9 briques retenues (Section 7.1)

Fichiers complets : [redundancy_US.csv](results/redundancy_US.csv) et [redundancy_EU.csv](results/redundancy_EU.csv) (272–273 dates mensuelles `2004–2026`).

- **Forte redondance confirmée (attendue) :** `intl_double_weak_rmom` est corrélé à `0,81` avec `rmom_mkt_12_1m` et `intl_other_rmom_12_1m` (Jaccard Bottom 3 `0,62–0,63`, corrélation des rendements actifs `0,71–0,77`) ; `neg_vol_ratio_21_126` et `fragility_combo` partagent `0,57` de corrélation de rang.
- **Complémentarité modérée :** `rmom_mkt_12_1m` local vs `intl_other_rmom_12_1m` étranger n'ont qu'une corrélation de rang de `0,44` (Jaccard Bottom 3 `0,39`) ; `rmom_mkt_12_1m` vs `rmom_mkt_style_6m` seulement `0,26`.
- **Quasi-orthogonalité entre familles :** les briques macro (`macro_beta_credit_baa`, `macro_fixed_6m`) ont une corrélation de rang `< 0,20` avec les briques momentum/international (`0,15–0,20` pour `macro_fixed_6m`, `< 0,10` pour `macro_beta_credit_baa`) et un chevauchement Bottom 3 proche du hasard (`Jaccard ~0,25`).

---

## 2. Comparaison des modèles composites (`M0` à `M6` et `Score_Attractiveness`)

Six composites évalués sur l'horizon principal 3M (alignés exactement par fenêtre : `full_2004_2026` `n = 272–273` pour `M0..M4` + `Score_Attractiveness` ; `ml_2008_2026` `n = 221–222` pour les modèles ML purgés `M5`/`M6` face à `M0`/`M3`/`M4` sur les mêmes dates) :
- **`M0_Baseline_RmomIntl`** : référence Lot 4 (`55 % rmom_mkt_12_1m + 45 % intl_other_rmom_12_1m`).
- **`M1_EW_4Families_Z`** : moyenne équipondérée (z-scores) des 4 familles (`25 %` Momentum local, `25 %` International, `25 %` Risque asymétrique, `25 %` Macro).
- **`M2_RankAvg_4Families`** : même structure en moyenne de rangs transversaux centrés (`[-1 ; +1]`).
- **`M3_Rmom_Intl_Macro`** : **`35 % rmom_mkt_12_1m + 30 % intl_other_rmom_12_1m + 20 % macro_beta_credit_baa + 15 % macro_fixed_6m`** (sans bruit de fragilité statique).
- **`M4_Danger_Score`** : score de danger dédié intégrant `intl_double_weak_rmom`, drapeau `Essoufflement → Dégradation`, `neg_vol_ratio_21_126` et macro.
- **`Score_Attractiveness`** : **`30 % rmom_mkt_12_1m + 20 % rmom_mkt_style_6m + 25 % intl_other_rmom_12_1m + 15 % macro_beta_credit_baa + 10 % macro_fixed_6m`**.
- **`M5_Purged_Ridge_Panel`** : Ridge panel purgé (fenêtre croissante $\ge 48$ mois, purge exacte 3M `execution[s+3] <= cutoff[t]`, $\alpha = 200$).
- **`M6_Purged_Logistic_Danger`** : régression logistique L2 purgée ($\lambda = 40$) estimant directement $p_{i,t} = P(\text{Bottom 3 dans 3M})$.

### 2.1. Pouvoir prédictif et détection des perdants (10 secteurs & 11 secteurs post-2016)

Fichiers : [composite_models_3m.csv](results/composite_models_3m.csv), [composite_models_subperiods_3m.csv](results/composite_models_subperiods_3m.csv), [universe_11_sensitivity_3m.csv](results/universe_11_sensitivity_3m.csv).

| Région | Fenêtre | Modèle | IC 3M (`t_NW`) | Excl EW (CapW) | Lift@3 | Faux pos. | `p_perm` | Sous-pér. > 0 | 11 sec. Excl EW (`p_perm`) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| **USA** | `2004–26` | `M0_Baseline_RmomIntl` | +0,051 (+1,75) | +0,57 % (+0,58 %) | 1,156 | 28,7 % | 0,042 | **3 / 3** | +1,15 % (0,019) |
| **USA** | `2004–26` | `M1_EW_4Families_Z` | +0,047 (+1,55) | +0,43 % (+0,39 %) | 1,087 | 29,8 % | 0,086 | **3 / 3** | +1,22 % (0,017) |
| **USA** | `2004–26` | `M2_RankAvg_4Families` | +0,040 (+1,35) | +0,36 % (+0,40 %) | 1,058 | 29,4 % | 0,131 | **3 / 3** | +0,71 % (0,123) |
| **USA** | `2004–26` | **`M3_Rmom_Intl_Macro`** | +0,048 (+1,49) | **+0,85 %** (**+0,96 %**) | **1,152** | **27,8 %** | **0,004** | **3 / 3** | **+1,39 %** (**0,009**) |
| **USA** | `2004–26` | `M4_Danger_Score` | +0,052 (+1,71) | +0,43 % (+0,40 %) | 1,091 | 28,4 % | 0,086 | **3 / 3** | +0,61 % (0,154) |
| **USA** | `2004–26` | **`Score_Attractiveness`** | **+0,056** (**+1,88**) | **+0,69 %** (+0,63 %) | 1,111 | **27,2 %** | **0,021** | **3 / 3** | +1,15 % (0,019) |
| **USA** | `2008–26` | `M3_PostMLWarmup` *(réf.)* | +0,055 (+1,60) | **+0,80 %** (+0,69 %) | 1,131 | 27,0 % | **0,016** | — | — |
| **USA** | `2008–26` | `M5_Purged_Ridge_Panel` | +0,024 (+0,80) | +0,15 % (+0,17 %) | 1,006 | 28,2 % | 0,360 | 2 / 3 | — |
| **USA** | `2008–26` | `M6_Purged_Logistic_Danger` | +0,019 (+0,63) | +0,04 % (+0,01 %) | 1,056 | 29,3 % | 0,462 | 2 / 3 | — |
| **Europe** | `2004–26` | `M0_Baseline_RmomIntl` | +0,051 (+1,71) | +0,67 % (+0,77 %) | 1,144 | 28,4 % | 0,015 | **3 / 3** | +1,17 % (0,023) |
| **Europe** | `2004–26` | `M1_EW_4Families_Z` | +0,052 (+1,83) | +0,60 % (+0,67 %) | 1,107 | 28,8 % | 0,027 | **3 / 3** | +0,96 % (0,041) |
| **Europe** | `2004–26` | `M2_RankAvg_4Families` | +0,040 (+1,41) | +0,40 % (+0,49 %) | 1,087 | 28,9 % | 0,100 | **3 / 3** | +0,81 % (0,071) |
| **Europe** | `2004–26` | **`M3_Rmom_Intl_Macro`** | **+0,061** (**+2,18**) | **+0,75 %** (**+0,89 %**) | 1,140 | **27,6 %** | **0,008** | **3 / 3** | **+1,42 %** (**0,007**) |
| **Europe** | `2004–26` | `M4_Danger_Score` | +0,060 (+2,12) | +0,37 % (+0,44 %) | 1,140 | 29,1 % | 0,122 | **3 / 3** | +1,06 % (0,029) |
| **Europe** | `2004–26` | **`Score_Attractiveness`** | **+0,066** (**+2,42**) | **+0,75 %** (+0,74 %) | **1,176** | 28,0 % | **0,008** | **3 / 3** | **+1,57 %** (**0,004**) |
| **Europe** | `2008–26` | `M3_PostMLWarmup` *(réf.)* | **+0,069** (**+2,15**) | **+0,67 %** (+0,73 %) | 1,126 | 27,9 % | **0,027** | — | — |
| **Europe** | `2008–26` | `M5_Purged_Ridge_Panel` | +0,029 (+0,98) | +0,18 % (+0,08 %) | 1,026 | 29,0 % | 0,334 | 2 / 3 | — |
| **Europe** | `2008–26` | `M6_Purged_Logistic_Danger` | +0,033 (+1,16) | +0,49 % (+0,51 %) | 1,151 | 29,6 % | 0,087 | 2 / 3 | — |

### 2.2. Backtests complets Portfolio Engine (`10 bps`, trimestriel, exclusion Bottom 3, `2004–2026`)

Fichier complet (`M` et `Q`, `0 / 10 / 25 bps`) : [composite_models_backtests.csv](results/composite_models_backtests.csv).

| Région | Modèle | Pondération | CAGR | EW 10 | Parent MSCI | Excès vs EW | Excès vs Parent | Sharpe | Max DD | IR vs EW | Turnover/an |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **USA** | `M0_Baseline_RmomIntl` | EW Bot3 (Qual A) | 10,38 % | 9,88 % | 9,91 % | +0,50 % | +0,47 % | 0,65 | -53,2 % | +0,13 | 82,5 % |
| **USA** | `M2_RankAvg_4Families` | EW Bot3 (Qual A) | 10,61 % | 9,88 % | 9,91 % | +0,73 % | +0,70 % | 0,67 | **-48,0 %** | +0,17 | 89,1 % |
| **USA** | `M2_RankAvg_4Families` | CapW Bot3 (Expl C) | 11,25 % | 9,88 % | 9,91 % | +1,37 % | +1,34 % | **0,68** | **-47,0 %** | +0,28 | 107,2 % |
| **USA** | **`M3_Rmom_Intl_Macro`** | **EW Bot3 (Qual A)** | **10,97 %** | 9,88 % | 9,91 % | **+1,09 %** | **+1,06 %** | **0,68** | -53,1 % | **+0,30** | **78,0 %** |
| **USA** | **`M3_Rmom_Intl_Macro`** | **CapW Bot3 (Expl C)** | **11,47 %** | 9,88 % | 9,91 % | **+1,59 %** | **+1,56 %** | **0,68** | -53,7 % | **+0,34** | **92,7 %** |
| **USA** | **`Score_Attractiveness`** | EW Bot3 (Qual A) | **10,82 %** | 9,88 % | 9,91 % | **+0,94 %** | **+0,92 %** | 0,67 | -51,6 % | +0,25 | 82,3 % |
| **USA** | `Score_Attractiveness` | CapW Bot3 (Expl C) | 10,78 % | 9,88 % | 9,91 % | +0,90 % | +0,87 % | 0,64 | -52,1 % | +0,20 | 94,5 % |
| **Europe** | `M0_Baseline_RmomIntl` | EW Bot3 (Qual A) | 9,06 % | 8,15 % | 7,22 % | +0,90 % | +1,83 % | 0,59 | -53,7 % | +0,28 | 83,4 % |
| **Europe** | `M2_RankAvg_4Families` | EW Bot3 (Qual A) | 8,59 % | 8,15 % | 7,22 % | +0,43 % | +1,36 % | 0,57 | **-53,2 %** | +0,12 | 91,2 % |
| **Europe** | **`M3_Rmom_Intl_Macro`** | **EW Bot3 (Qual A)** | **8,93 %** | 8,15 % | 7,22 % | **+0,78 %** | **+1,71 %** | 0,58 | -54,3 % | +0,24 | 86,6 % |
| **Europe** | **`Score_Attractiveness`** | **EW Bot3 (Qual A)** | **9,35 %** | 8,15 % | 7,22 % | **+1,20 %** | **+2,13 %** | **0,60** | -54,1 % | **+0,38** | 85,3 % |
| **Europe** | **`Score_Attractiveness`** | **CapW Bot3 (Expl C)** | **8,47 %** | 8,15 % | 7,22 % | **+0,32 %** | **+1,25 %** | 0,55 | -58,5 % | +0,10 | 103,1 % |

*Résistance aux frais (`25 bps`, EW trimestriel) :* **`M3_Rmom_Intl_Macro`** conserve `+0,86 %/an` US vs EW (`+0,79 %` vs MSCI USA) et `+0,53 %/an` EU vs EW (`+1,46 %` vs MSCI Europe) ; **`Score_Attractiveness`** conserve `+0,70 %/an` US vs EW et `+0,95 %/an` EU vs EW (`+1,88 %` vs MSCI Europe).

### 2.3. Calibration probabiliste de `M6_Purged_Logistic_Danger`

Fichiers : [calibration_M6_summary.csv](results/calibration_M6_summary.csv), [calibration_M6_bins.csv](results/calibration_M6_bins.csv), [learned_weights_summary.csv](results/learned_weights_summary.csv).

- **USA (`2 210` obs.) :** Brier `0,2110` vs référence `0,2100` (BSS `-0,48 %`), quintile 1 observé `29,2 %` vs quintile 5 `30,8 %` — les poids appris en ligne sur ~10 secteurs sont trop bruités.
- **Europe (`2 220` obs.) :** Brier `0,2105` vs `0,2100` (BSS `-0,26 %`), meilleure séparation monotone quintile 1 (`26,8 %` observé) → quintile 5 (`34,5 %` observé) et `+0,47 %/an` EW en backtest trimestriel (`+0,01 %` CapW vs EW / `+0,91 %` vs MSCI Europe).
- **Constat majeur :** les modèles ML purgés (`M5`, `M6`) confirment économiquement le signe positif de `rmom_mkt_12_1m`, `intl_other_rmom_12_1m` et `macro_beta_credit_baa` sur les deux continents, mais leur variance d'estimation hors échantillon coûte `50` à `80 bps/an` face aux pondérations fixes simples (`M3`, `Score_Attractiveness`).

---

## 3. Verdict du Lot 8 & sélection figée pour le Lot 9 (Pondération sans bornage)

1. **Deux composites simples et robustes dominent nettement l'ensemble de la recherche :**
   - **`M3_Rmom_Intl_Macro`** (`35 % rmom_12_1m + 30 % intl_other_rmom + 20 % macro_credit_baa + 15 % macro_fixed_6m`) : **#1 détecteur de perdants** (`+0,85 %` EW / `+0,96 %` CapW US, `p = 0,004` ; `+0,75 %` EW / `+0,89 %` CapW EU, `t_NW = 2,18`, `p = 0,008` ; 11 secteurs `+1,39 %` US / `+1,42 %` EU ; backtest US EW `+1,09 %/an` à `78 %` turnover et CapW `+1,59 %/an`, `IR = 0,34`).
   - **`Score_Attractiveness`** (ajout de `20 % rmom_mkt_style_6m`) : **#1 classeur transversal global** (`IC 3M +0,056 / t = 1,88` US ; `IC 3M +0,066 / t = 2,42` EU, IC 95 % `[+0,017 ; +0,108]`, non-chevauchant `t = 2,07` ; backtest EU EW `+1,20 %/an` / `IR = 0,38` et CapW EU `+0,32 %/an` vs EW / `+1,25 %` vs MSCI Europe ; US EW `+0,94 %/an`).
2. **Rôle du risque asymétrique (`M1` / `M2`) :** dilue légèrement l'alpha 3M mais offre la meilleure **protection de drawdown** aux USA (`-47,0 %` / `-48,0 %` vs `-53,0 %` EW) — utile pour la catégorie *Stratégie de protection* du plan.
3. **Architecture retenue pour le Lot 9 (Méthodes A à F sans bornage) :**
   - **Score de Danger (décision d'exclusion)** : `M3_Rmom_Intl_Macro` (avec `M6_Prob_Bot3` pour la Méthode E probabiliste et `M2_RankAvg_4Families` en variante défensive).
   - **Score d'Attractivité (surpondération des survivants en Méthode F)** : `Score_Attractiveness`.
   - **Prochaine étape :** **Lot 9 (Méthodes A à F de pondération sans aucun bornage — $w_i \ge 0, \sum w_i = 1$)** sur ces scores figés !

---

## 4. Reproduction locale

```bash
.venv/bin/python docs/recherche/secteurs/lot8/run_lot8.py
.venv/bin/pytest -q tests/test_sector_lot8.py tests/test_sector_lot6.py tests/test_sector_lot5.py tests/test_sector_lot4.py tests/test_sector_lot3.py tests/test_sector_data_lot1.py
.venv/bin/ruff check docs/recherche/secteurs/lot8/ tests/test_sector_lot8.py
```
