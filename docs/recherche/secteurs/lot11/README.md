# Lot 11 — Walk-forward historique purgé, validation géographique croisée et sélection finale

Étude du 13 décembre 2026 exécutant intégralement les **Phases 9 et 12** du plan de recherche (Sections 11 et 12) : walk-forward historique sur 6 blocs croissants purgés (`2010–2026`), 5 expériences de validation géographique croisée USA $\leftrightarrow$ Europe, walk-forward distinct sur l'univers 11 secteurs post-2016 (avec Immobilier) et grille officielle de décision sur 10 critères.

> **Transparence méthodologique (Section 11.1) :** toute la période `2004–2026` ayant déjà été observée lors des lots exploratoires précédents, ce walk-forward constitue une validation historique purgée (sans chevauchement d'apprentissage) et non un échantillon prospectif vierge. La vraie validation prospective débutera avec le gel du modèle et le suivi papier du **Lot 13**.

---

## 1. Walk-forward historique sur 6 blocs (`2010–2026`, trimestriel `10 bps`)

Fichiers complets : [wf_6blocks_summary.csv](results/wf_6blocks_summary.csv) et [wf_6blocks_finalists.csv](results/wf_6blocks_finalists.csv).
Blocs exacts du plan : `2010–2012`, `2013–2015`, `2016–2018`, `2019–2021`, `2022–2024`, `2025–2026`. Critère cible Section 12 : **au moins 60 % de blocs positifs ($\ge 4/6$)**.

| Région | Base | Stratégie | Blocs > 0 vs Base | % Pos. | Moy. excès / bloc | CAGR `2010–26` | Excès vs Base | Excès vs Parent | Sharpe | IR vs Base | Max DD |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **USA** | `EW_QualA` | `B_Cond_th-0.5` | **4 / 6** | **66,7 %** | +1,45 % | 13,58 % | +1,55 % | +0,71 % | 0,87 | +0,39 | -34,0 % |
| **USA** | `EW_QualA` | `F_Dual_Cond_lam0.5` | **4 / 6** | **66,7 %** | +1,34 % | 13,51 % | +1,48 % | +0,63 % | 0,86 | +0,32 | -35,5 % |
| **USA** | `EW_QualA` | **`A_Bot3`** | **5 / 6** | **83,3 %** | **+1,59 %** | **13,60 %** | **+1,57 %** | **+0,72 %** | **0,88** | **+0,46** | **-34,0 %** |
| **USA** | `CapW_ExplQualC` | `B_Cond_th-0.5` | **4 / 6** | **66,7 %** | +0,39 % | 13,67 % | +0,57 % | +0,79 % | 0,83 | +0,13 | -33,7 % |
| **USA** | `CapW_ExplQualC` | `F_Dual_Cond_lam0.5` | 3 / 6 | 50,0 % | +0,25 % | 13,56 % | +0,46 % | +0,68 % | 0,82 | +0,10 | -35,3 % |
| **USA** | `CapW_ExplQualC` | **`A_Bot3`** | **5 / 6** | **83,3 %** | **+1,72 %** | **14,72 %** | **+1,62 %** | **+1,84 %** | **0,89** | **+0,40** | **-33,7 %** |
| **Europe** | `EW_QualA` | **`B_Cond_th-0.5`** | **5 / 6** | **83,3 %** | +1,49 % | 10,12 % | +1,37 % | +2,03 % | **0,69** | **+0,41** | -36,6 % |
| **Europe** | `EW_QualA` | **`F_Dual_Cond_lam0.5`** | **5 / 6** | **83,3 %** | **+1,50 %** | **10,14 %** | **+1,39 %** | **+2,05 %** | 0,68 | +0,33 | -38,3 % |
| **Europe** | `EW_QualA` | **`A_Bot3`** | **6 / 6** | **100,0 %** | +1,14 % | 9,81 % | +1,07 % | +1,73 % | 0,68 | +0,35 | **-35,9 %** |
| **Europe** | `CapW_ExplQualC` | `B_Cond_th-0.5` | **5 / 6** | **83,3 %** | +0,96 % | 9,15 % | +0,91 % | +1,07 % | 0,62 | +0,27 | -36,5 % |
| **Europe** | `CapW_ExplQualC` | **`F_Dual_Cond_lam0.5`** | **5 / 6** | **83,3 %** | **+1,42 %** | **9,58 %** | **+1,33 %** | **+1,49 %** | **0,64** | **+0,32** | -38,6 % |
| **Europe** | `CapW_ExplQualC` | **`A_Bot3`** | **6 / 6** | **100,0 %** | +1,04 % | 9,20 % | +0,95 % | +1,11 % | 0,63 | +0,29 | **-36,2 %** |

**Constat clé :** sur la période `2010–2026`, les 3 finalistes dépassent toutes le seuil des 60 % de blocs positifs en EW Qualité A (`4/6` à `5/6` aux USA, `5/6` à `6/6` en Europe) avec un `IR` de `0,32` à `0,46`. **`A_Bot3`** signe **`11/12` blocs positifs** (`5/6` US, `6/6` EU) aussi bien en EW qu'en CapW.

---

## 2. Validation géographique croisée (5 expériences purgées, Section 11.2)

Fichiers : [cross_geography_5exp_summary.csv](results/cross_geography_5exp_summary.csv) et [cross_geography_5exp_blocks.csv](results/cross_geography_5exp_blocks.csv).
Sur chaque bloc, le modèle candidat (parmi 8 architectures économiques simples combinant les 4 piliers et règles A/B/C/F) est sélectionné **strictement sur la fenêtre d'apprentissage purgée à 3 mois** (`execution[s+3] <= train_end`) de la ou des régions d'entraînement, puis figé et appliqué au bloc futur de la région cible (`EW_QualA`, trimestriel `10 bps`, `2010–2026`).

| Expérience | Apprentissage | Application | Blocs > 0 | CAGR OOS | Excès vs Base | Excès vs Parent | Sharpe | IR vs Base |
|---|---|---|---:|---:|---:|---:|---:|---:|
| **Exp 1** | USA | **USA futur** | **6 / 6** (100 %) | 13,60 % | **+1,57 %** | +0,72 % | 0,87 | **+0,48** |
| **Exp 2** | Europe | **Europe futur** | **5 / 6** (83 %) | 9,02 % | +0,27 % | +0,93 % | 0,62 | +0,09 |
| **Exp 3 *(croisé aveugle)*** | **USA** | **Europe futur** | **6 / 6** (100 %) | **9,44 %** | **+0,69 %** | **+1,35 %** | **0,65** | **+0,24** |
| **Exp 4 *(croisé aveugle)*** | **Europe** | **USA futur** | **5 / 6** (83 %) | **13,07 %** | **+1,04 %** | +0,19 % | **0,84** | **+0,27** |
| **Exp 5 *(commun)*** | **USA + Europe** | **USA futur** | **6 / 6** (100 %) | **13,60 %** | **+1,57 %** | +0,72 % | **0,87** | **+0,48** |
| **Exp 5 *(commun)*** | **USA + Europe** | **Europe futur** | **6 / 6** (100 %) | **9,44 %** | **+0,69 %** | **+1,35 %** | **0,65** | **+0,24** |

**Preuve de généralisation transatlantique :**
- Un modèle sélectionné **exclusivement sur les USA** bat l'Europe sur **6/6 blocs futurs (`+0,69 %/an` vs EW, `+1,35 %` vs MSCI Europe)** — faisant mieux que la sélection intra-européenne (`+0,27 %/an`) !
- Symétriquement, un modèle sélectionné **exclusivement sur l'Europe** bat les USA sur **5/6 blocs futurs (`+1,04 %/an`, `IR = 0,27`)**.
- Le modèle commun (`USA + Europe`) atteint **`12/12` blocs positifs** (`6/6` US et `6/6` EU), confirmant que le mécanisme découvert (momentum résiduel local + confirmation internationale + crédit BAA + matrice macro 6M) est **structurellement généralisable** et non un artefact régional.

---

## 3. Walk-forward 11 secteurs post-2016 (avec Immobilier)

Fichier : [wf_11sec_post2016.csv](results/wf_11sec_post2016.csv) (`EW11_QualA`, trimestriel `10 bps`).

| Région | Stratégie | Bloc `2020–2022` *(excès vs EW11 / Parent)* | Bloc `2023–2026` *(excès vs EW11 / Parent)* |
|---|---|---:|---:|
| **USA (11)** | **`B_Cond_th-0.5`** | **+4,41 %** / +5,60 % | **+2,34 %** / -0,94 % |
| **USA (11)** | **`F_Dual_Cond_lam0.5`** | **+5,78 %** / +6,98 % | **+1,32 %** / -1,95 % |
| **USA (11)** | **`A_Bot3`** | **+2,66 %** / +3,85 % | **+2,20 %** / -1,07 % |
| **Europe (11)** | **`B_Cond_th-0.5`** | **+3,75 %** / +3,07 % | **+2,69 %** / +2,09 % |
| **Europe (11)** | **`F_Dual_Cond_lam0.5`** | **+4,27 %** / +3,58 % | **+2,53 %** / +1,93 % |
| **Europe (11)** | **`A_Bot3`** | **+2,60 %** / +1,91 % | **+1,76 %** / +1,15 % |

**12/12 blocs positifs** face à l'équipondéré 11 secteurs (incluant l'Immobilier) sur les deux régimes opposés (`2020–2022` Covid/inflation et `2023–2026` concentration IA).

---

## 4. Grille officielle des 10 critères (Section 12) & Sélection finale pour les Lots 12–13

Fichiers : [selection_criteria_scorecard.csv](results/selection_criteria_scorecard.csv) et [final_model_manifest.json](results/final_model_manifest.json).

| Critère Section 12 | `F_Dual_Cond_lam0.5` *(Double Décision)* | `B_Cond_th-0.5` *(Excl. conditionnelle)* | `A_Bot3` *(Bottom 3)* |
|---|---|---|---|
| **Excès net annualisé `10 bps` (EW US / EU)** | **+1,04 % / +1,28 %** | +0,98 % / **+1,35 %** | **+1,09 %** / +0,76 % |
| **Excès net `10 bps` (CapW US / EU)** | +0,68 % / **+1,67 %** | +0,53 % / +1,36 % | **+1,38 %** / +0,66 % |
| **Information Ratio (`2004–26` / `2010–26` EW)** | `0,21–0,29` / **`0,32–0,33`** | `0,24–0,39` / **`0,39–0,41`** | `0,24–0,30` / **`0,35–0,46`** |
| **Robustesse géographique (US & EU > 0)** | **OUI (4/4)** | **OUI (4/4)** | **OUI (4/4)** |
| **Blocs walk-forward positifs ($\ge 60\ \%$)** | **4/6 US, 5/6 EU** *(3/6 US CapW)* | **4/6 US, 5/6 EU** *(4/6 & 5/6 CapW)* | **5/6 US, 6/6 EU** *(5/6 & 6/6 CapW)* |
| **Résistance aux frais `25 bps` (EW US / EU)** | **+0,68 % / +0,95 %** | **+0,69 % / +1,08 %** | **+0,86 % / +0,52 %** |
| **3 décalages calendaires trimestriels** | **12 / 12 positifs** | 9 / 12 *(lissé par tranches)* | **12 / 12 positifs** |
| **Supériorité vs hasard (`p_MC` US / EU EW)** | **0,020 / 0,008** | **0,038 / 0,008** | **0,018** / 0,060 |
| **Anticipation impossible & Reproductibilité** | **PASS** *(22 tests, bit-à-bit)* | **PASS** *(22 tests, bit-à-bit)* | **PASS** *(22 tests, bit-à-bit)* |

### Décision finale figée pour le Lot 12 (Intégration Portfolio Engine) & le Lot 13 (Suivi papier)
Le moteur backend Python intégré dans Portfolio Engine exposera le **socle unique validé (`M3_Rmom_Intl_Macro` + `Score_Attractiveness`)** avec les **3 modes de pondération sans bornage** sélectionnables (défaut = **`F_Dual_Cond_lam0.5`** en mode Double Décision pour la richesse d'allocation active, plus **`B_Cond_th-0.5`** en exclusion pure parcimonieuse et **`A_Bot3`** en référence faible turnover) :
- **Score Danger (`M3_Rmom_Intl_Macro`) :** `35 % rmom_mkt_12_1m` + `30 % intl_other_rmom_12_1m` + `20 % macro_beta_credit_baa` + `15 % macro_fixed_6m`.
- **Score Attractivité (`Score_Attractiveness`) :** `30 % rmom_mkt_12_1m` + `20 % rmom_mkt_style_6m` + `25 % intl_other_rmom_12_1m` + `15 % macro_beta_credit_baa` + `10 % macro_fixed_6m`.
- **Règle par défaut (Double Décision, zéro bornage) :** exclure (`0 %`) tout secteur avec `Score Danger <= -0,5` ; répartir le capital restant proportionnellement à $b_i e^{0,5 A_i}$ ; normaliser à `100 %`.

---

## 5. Reproduction locale

```bash
.venv/bin/python docs/recherche/secteurs/lot11/run_lot11.py
.venv/bin/pytest -q tests/test_sector_lot11.py tests/test_sector_lot10.py tests/test_sector_lot9.py tests/test_sector_lot8.py tests/test_sector_lot6.py tests/test_sector_lot5.py tests/test_sector_lot4.py tests/test_sector_lot3.py tests/test_sector_data_lot1.py
.venv/bin/ruff check docs/recherche/secteurs/lot11/ tests/test_sector_lot11.py
```
