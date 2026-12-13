# Lot 9 — Méthodes de pondération sans bornage (Méthodes A à F)

Étude du 13 décembre 2026 comparant les **6 méthodes de pondération (A à F)** de la Section 8 du plan de recherche, appliquées exactement aux mêmes scores composites figés du [Lot 8](../lot8/README.md) (`M3_Rmom_Intl_Macro`, `Score_Attractiveness`, et `M6_Prob_Bot3` pour la Méthode E) via le moteur de backtest natif de Portfolio Engine (`_simulate` / `analyze`).

**Respect intégral de l'absence de bornage :**
- Seules contraintes appliquées : $w_i \ge 0$ et $\sum_{i=1}^N w_i = 1$.
- Aucun plafond individuel de concentration (poids max mesuré jusqu'à `94 %` en exponentielle agressive), aucun plancher minimal (`0 %` atteint sur des secteurs pesant `30–34 %` de l'indice), aucune limite d'écart actif (écarts actifs réels mesurés jusqu'à `75 pts`).
- Zéro déclenchement de fallback sur l'ensemble des 91–92 rééquilibrages trimestriels (`fallback_count = 0` sur toutes les méthodes A–F).

---

## 1. Comparaison complète des Méthodes A à F (`10 bps`, trimestriel, `2004–2026`)

Fichier complet (17 variantes × 2 régions × 2 bases) : [methods_A_to_F_10sec_Q10bps.csv](results/methods_A_to_F_10sec_Q10bps.csv).

### 1.1. Base Qualité A — Équipondéré 10 secteurs (`EW_QualA`, base US `9,88 %` / EU `8,15 %`)

| Région | Méthode | CAGR | Excès vs Base | Excès vs Parent | Sharpe | Max DD | IR vs Base | Turnover/an | Nb détenus | Poids max | $N_{\text{eff}}$ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **USA** | **`A_Bot3`** | **10,97 %** | **+1,09 %** | **+1,04 %** | **0,68** | -53,1 % | **+0,30** | **78,2 %** | 7,00 | 14,3 % | 7,00 |
| **USA** | **`B_Cond_th-0.5`** | 10,86 % | +0,98 % | +0,93 % | 0,67 | -52,3 % | +0,24 | 97,5 % | 6,73 | 20,0 % | 6,73 |
| **USA** | `B_Cond_th0.0` | 10,89 % | +1,01 % | +0,96 % | 0,67 | **-51,0 %** | +0,18 | 142,6 % | 5,04 | 33,3 % | 5,04 |
| **USA** | `C_Lin_lam1.0` | 10,94 % | +1,06 % | +1,01 % | **0,68** | -52,0 % | +0,22 | 117,7 % | 8,18 | 33,7 % | 6,07 |
| **USA** | **`D_Exp_th-0.5_lam0.5`** | **11,02 %** | **+1,14 %** | **+1,09 %** | **0,68** | -51,9 % | +0,23 | 117,3 % | 6,73 | 36,7 % | 5,99 |
| **USA** | `F_Dual_Cond_lam0.5` | 10,92 % | +1,04 % | +0,99 % | 0,67 | -52,7 % | +0,21 | 118,0 % | 6,73 | 35,0 % | 5,99 |
| **USA** | `F_Dual_Bot3_lam0.5` | 10,94 % | +1,07 % | +1,02 % | **0,68** | -53,6 % | +0,23 | 113,4 % | 7,00 | 33,8 % | 6,17 |
| **Europe** | `A_Bot3` | 8,93 % | +0,78 % | +1,85 % | 0,58 | -54,3 % | +0,24 | **85,0 %** | 7,00 | 14,3 % | 7,00 |
| **Europe** | **`B_Cond_th-0.5`** | **9,54 %** | **+1,38 %** | **+2,46 %** | **0,61** | -51,4 % | **+0,39** | 99,2 % | 6,79 | 20,0 % | 6,79 |
| **Europe** | `B_Cond_th0.0` | 9,43 % | +1,28 % | +2,35 % | 0,60 | **-50,7 %** | +0,25 | 141,1 % | 4,97 | 33,3 % | 4,97 |
| **Europe** | `C_Lin_lam1.0` | 9,25 % | +1,10 % | +2,17 % | 0,60 | -52,6 % | +0,25 | 117,9 % | 8,24 | 35,0 % | 6,06 |
| **Europe** | `D_Exp_th-0.5_lam0.5` | 9,50 % | +1,35 % | +2,42 % | **0,61** | -51,9 % | +0,30 | 118,0 % | 6,79 | 39,2 % | 6,00 |
| **Europe** | `F_Dual_Cond_lam0.5` | 9,46 % | +1,31 % | +2,38 % | **0,61** | -51,7 % | +0,29 | 117,5 % | 6,79 | 39,4 % | 5,96 |
| **Europe** | `F_Dual_Bot3_lam0.5` | 8,97 % | +0,82 % | +1,89 % | 0,58 | -54,0 % | +0,19 | 117,0 % | 7,00 | 36,1 % | 6,09 |

### 1.2. Base Qualité C exploratoire — Pondérations CapW RBSA (`CapW_ExplQualC`, base US `10,09 %` / EU `7,33 %`, parent US `9,93 %` / EU `7,08 %`)

| Région | Méthode | CAGR | Excès vs Base CapW | Excès vs Parent MSCI | Sharpe | Max DD | IR vs Base (Parent) | Turnover/an | Poids max | Écart actif max | $N_{\text{eff}}$ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **USA** | **`A_Bot3`** | **11,47 %** | **+1,38 %** | **+1,54 %** | **0,68** | -53,7 % | **+0,32** (**+0,37**) | **92,8 %** | 52,5 % | 34,0 pts | 5,31 |
| **USA** | `B_Cond_th-0.5` | 10,62 % | +0,53 % | +0,69 % | 0,64 | -53,0 % | +0,10 (+0,15) | 105,4 % | 55,6 % | 31,1 pts | 5,10 |
| **USA** | `B_Cond_th0.0` | 10,90 % | +0,81 % | +0,97 % | 0,65 | **-51,9 %** | +0,13 (+0,16) | 158,5 % | 70,8 % | 39,4 pts | 3,92 |
| **USA** | `C_Lin_lam1.0` | 10,90 % | +0,81 % | +0,98 % | 0,65 | -52,4 % | +0,15 (+0,20) | 117,1 % | 56,1 % | 31,5 pts | 4,90 |
| **USA** | `F_Dual_Cond_lam0.5` | 10,76 % | +0,67 % | +0,84 % | 0,65 | -53,1 % | +0,12 (+0,16) | 121,0 % | 63,1 % | 31,1 pts | 4,78 |
| **USA** | **`F_Dual_Bot3_lam0.5`** | **11,20 %** | **+1,11 %** | **+1,27 %** | **0,67** | -54,1 % | +0,21 (+0,26) | 115,7 % | 59,3 % | 34,0 pts | 4,92 |
| **Europe** | `A_Bot3` | 8,00 % | +0,68 % | +0,92 % | 0,53 | -58,3 % | +0,17 (+0,21) | **100,4 %** | 40,3 % | 30,1 pts | 5,67 |
| **Europe** | **`B_Cond_th-0.5`** | 8,72 % | **+1,39 %** | **+1,64 %** | 0,56 | -53,6 % | **+0,34** (**+0,37**) | 111,0 % | 40,6 % | 30,1 pts | 5,53 |
| **Europe** | **`B_Cond_th0.0`** | **9,48 %** | **+2,15 %** | **+2,40 %** | **0,60** | **-52,7 %** | **+0,37** (**+0,40**) | 146,4 % | 56,2 % | 38,1 pts | 4,12 |
| **Europe** | `C_Lin_lam1.0` | 8,82 % | +1,49 % | +1,74 % | 0,57 | -55,0 % | +0,30 (+0,34) | 121,7 % | 62,1 % | 35,6 pts | 5,09 |
| **Europe** | `D_Exp_th-0.5_lam0.5` | 8,97 % | +1,64 % | +1,89 % | **0,58** | -53,7 % | +0,33 (+0,37) | 125,2 % | 61,5 % | 40,9 pts | 4,98 |
| **Europe** | **`F_Dual_Cond_lam0.5`** | **9,04 %** | **+1,71 %** | **+1,96 %** | **0,58** | -53,3 % | **+0,34** (**+0,37**) | 124,2 % | 62,3 % | 41,7 pts | 4,96 |

---

## 2. Réponse directe à la question centrale : Étape 1 (Exclusion) vs Étape 2 (Surpondération des survivants)

Fichier complet : [method_F_stage2_ablation.csv](results/method_F_stage2_ablation.csv) (à Étape 1 fixée `Cond_th-0.5`, variation de l'intensité de surpondération $\lambda \in \{0 ; 0,25 ; 0,5 ; 1,0 ; 1,5\}$ via `Score_Attractiveness`).

| Région & Base | $\lambda = 0$ *(excl. seule)* | $\lambda = 0,25$ *(tilt doux)* | $\lambda = 0,50$ *(tilt modéré)* | $\lambda = 1,0$ *(concentré)* | $\lambda = 1,5$ *(extrême)* |
|---|---|---|---|---|---|
| **USA EW** | 10,86 % (`IR 0,24`, max 20 %) | **10,94 %** (`IR 0,24`, max 26 %) | 10,92 % (`IR 0,21`, max 35 %) | 10,64 % (`IR 0,13`, max 58 %) | 10,18 % (`IR 0,06`, max 79 %) |
| **USA CapW** | 10,62 % (`IR 0,10`, max 56 %) | 10,75 % (`IR 0,12`, max 60 %) | **10,76 %** (`IR 0,12`, max 63 %) | 10,50 % (`IR 0,06`, max 68 %) | 9,95 % (`IR -0,01`, max 87 %) |
| **EU EW** | **9,54 %** (`IR 0,39`, max 20 %) | **9,54 %** (`IR 0,35`, max 28 %) | 9,46 % (`IR 0,29`, max 39 %) | 9,19 % (`IR 0,18`, max 67 %) | 8,87 % (`IR 0,11`, max 86 %) |
| **EU CapW** | 8,72 % (`IR 0,34`, max 41 %) | 8,92 % (**`IR 0,35`**, max 48 %) | **9,04 %** (`IR 0,34`, max 62 %) | 9,08 % (`IR 0,27`, max 84 %) | 8,95 % (`IR 0,22`, max 94 %) |

**Verdict scientifique clair :**
1. **80 à 90 % de la création de valeur ajustée du risque (`IR`) provient de l'Étape 1 (l'élimination des secteurs faibles).**
2. **Une Étape 2 modérée ($\lambda \in [0,25 ; 0,50]$)** apporte un complément utile sur la base CapW (`+14 bps/an` aux USA, **`+32 bps/an` en Europe** pour `F_Dual_Cond_lam0.5` : `+1,71 %/an` vs CapW, `+1,96 %/an` vs MSCI Europe) sans dégrader le Sharpe ni le Max DD (`-53,3 %` vs `-58,8 %`).
3. **Pousser la concentration au-delà ($\lambda \ge 1,0$, poids max `60–94 %`, turnover `160–200 %/an`) détruit systématiquement le ratio d'information** sur les deux continents : le risque idiosyncratique et les coûts de rotation dépassent l'alpha marginal de sélection des gagnants.

---

## 3. Méthode E (Probabiliste), Fréquence, Stress de frais et Sensibilité 11 secteurs

Fichiers : [method_E_probabilistic_2008_2026.csv](results/method_E_probabilistic_2008_2026.csv), [flagships_freq_and_fee_stress.csv](results/flagships_freq_and_fee_stress.csv), [universe_11_backtests_Q10bps.csv](results/universe_11_backtests_Q10bps.csv).

- **Méthode E (`M6_Prob_Bot3`, fenêtre `2008–2026`, EW Q 10 bps) :** nettement dominée par les méthodes basées sur `M3` (`E_Prob_g2_p35` : `-0,21 %/an` US / `+0,14 %/an` EU, contre **`B_Cond_th-0.5` `+1,16 %/an` US / `+1,36 %/an` EU** et **`F_Dual_Cond_lam0.5` `+1,10 %/an` US / `+1,43 %/an` EU** sur exactement les mêmes dates).
- **Trimestriel vs Mensuel :** le rééquilibrage **trimestriel** domine le mensuel sur **toutes** les méthodes et **les deux** continents (`+35` à `+60 bps/an` nets à 10 bps, moitié moins de turnover).
- **Résistance aux frais de stress (`25 bps` et `50 bps`, trimestriel) :**
  - À **`25 bps`**, `B_Cond_th-0.5` et `F_Dual_Cond_lam0.5` restent **positifs sur les 4 combinaisons US/EU × EW/CapW** (`B_Cond_th-0.5` : `+0,69 %` US EW, `+0,21 %` US CapW, `+1,08 %` EU EW, `+1,06 %` EU CapW ; `F_Dual_Cond_lam0.5` : `+0,68 %` US EW, `+0,31 %` US CapW, `+0,95 %` EU EW, `+1,33 %` EU CapW).
  - Même à **`50 bps`** (scénario stress extrême), `A_Bot3` reste positif aux USA (`+0,48 %` EW, `+0,65 %` CapW) et `B_Cond_th-0.5` / `F_Dual_Cond_lam0.5` restent positifs en Europe (`+0,58 %` / `+0,34 %` EW ; `+0,50 %` / `+0,70 %` CapW).
- **Sensibilité 11 secteurs post-2016 (avec Immobilier, EW11 Q 10 bps) :** **`B_Cond_th-0.5`** domine des deux côtés de l'Atlantique :
  - **USA (11) :** **`15,60 %` CAGR (`+3,07 %/an` vs EW11, `+1,40 %/an` vs MSCI USA, Sharpe `0,88`, `IR = 0,68`)**.
  - **Europe (11) :** **`12,36 %` CAGR (`+3,17 %/an` vs EW11, `+2,70 %/an` vs MSCI Europe, Sharpe `0,79`, `IR = 0,81`)**.
  - `F_Dual_Cond_lam0.5` suit de très près (`+2,96 %/an` US, `+3,14 %/an` EU).

---

## 4. Sélection des 3 stratégies finalistes pour le Lot 10 (Attribution, Crises & Robustesse)

Les poids trimestriels des méthodes finalistes sont exportés dans `docs/recherche/secteurs/lot9/results/weights/` pour l'audit approfondi du Lot 10 :
1. **`B_Cond_th-0.5` (Exclusion conditionnelle pure — champion universel & 11 secteurs)** : zéro sur-paramétrage, s'adapte dynamiquement (`5` à `10` secteurs détenus), `IR` maximal en Europe (`0,39` EW / `0,34` CapW) et sur 11 secteurs (`0,68` US / `0,81` EU), forte réduction de drawdown (`-51,4 %` EU EW, `-53,6 %` vs `-58,8 %` EU CapW).
2. **`F_Dual_Cond_lam0.5` (Double Décision modérée — champion rendement CapW Europe & équilibre)** : ajoute une surpondération douce des survivants via `Score_Attractiveness` (`+1,71 %/an` vs CapW EU, `+1,96 %/an` vs MSCI Europe, positif à 25 bps sur 4/4 configurations).
3. **`A_Bot3` (Exclusion simple Bottom 3 — référence parcimonieuse & champion US)** : turnover le plus bas (`78–93 %/an`), `IR` maximal aux USA (`0,30` EW / `0,32` CapW, `+1,54 %/an` vs MSCI USA).

---

## 5. Reproduction locale

```bash
.venv/bin/python docs/recherche/secteurs/lot9/run_lot9.py
.venv/bin/pytest -q tests/test_sector_lot9.py tests/test_sector_lot8.py tests/test_sector_lot6.py tests/test_sector_lot5.py tests/test_sector_lot4.py tests/test_sector_lot3.py tests/test_sector_data_lot1.py
.venv/bin/ruff check docs/recherche/secteurs/lot9/ tests/test_sector_lot9.py
```
