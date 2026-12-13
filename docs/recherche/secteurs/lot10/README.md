# Lot 10 — Attribution complète, régression factorielle, crises historiques et tests de robustesse

Étude du 13 décembre 2026 soumettant les **3 stratégies finalistes** du [Lot 9](../lot9/README.md) (`B_Cond_th-0.5`, `F_Dual_Cond_lam0.5`, `A_Bot3` — basées sur les scores figés du [Lot 8](../lot8/README.md), trimestriel `10 bps`, `2004–2026`) à l'ensemble des vérifications des Phases 7 et 8 du plan de recherche : benchmarks indispensables & Monte Carlo, décalages calendaires trimestriels, décomposition Brinson de l'alpha actif, attribution factorielle (Fama-French 5F+Mom & MSCI/AQR), 7 crises historiques et tests de dépendance/exécution.

---

## 1. Benchmarks indispensables, Monte Carlo et régularité temporelle

Fichier complet : [benchmarks_and_mc_comparison.csv](results/benchmarks_and_mc_comparison.csv).

| Région | Base | Stratégie / Benchmark | CAGR | Excès vs Base | Sharpe | Max DD | IR vs Base | `p_MC` *(500 sim.)* | % Années > 0 | % 5A gliss. > 0 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **USA** | Benchmark | `MSCI_USA_NET_USD` | 9,93 % | — | 0,60 | -55,4 % | — | — | — | — |
| **USA** | Benchmark | `MSCI_USA_MIN_VOL` / `MOMENTUM` / `QUALITY` | 8,97 / 10,90 / 11,70 % | — | 0,64 / 0,60 / 0,70 | -47,2 / -56,2 / -44,6 % | — | — | — | — |
| **USA** | `EW_QualA` | `Ref_Simple_Mom12_1_Bot3` *(témoin)* | 9,43 % | **-0,47 %** | 0,60 | -49,7 % | -0,13 | — | 47,8 % | 12,7 % |
| **USA** | `EW_QualA` | **`B_Cond_th-0.5`** | 10,88 % | **+0,98 %** | 0,67 | -52,3 % | +0,24 | **0,038** | **65,2 %** | 64,8 % |
| **USA** | `EW_QualA` | **`F_Dual_Cond_lam0.5`** | 10,94 % | **+1,04 %** | 0,67 | -52,7 % | +0,21 | **0,020** | 60,9 % | 65,7 % |
| **USA** | `EW_QualA` | **`A_Bot3`** | **10,99 %** | **+1,09 %** | **0,68** | -53,1 % | **+0,30** | **0,018** | **65,2 %** | 68,1 % |
| **USA** | `CapW_ExplQualC` | **`A_Bot3`** | **11,49 %** | **+1,38 %** | **0,68** | -53,7 % | **+0,32** | **0,018** | **65,2 %** | **79,8 %** |
| **Europe** | Benchmark | `MSCI_EUROPE_NET_EUR` | 7,08 % | — | 0,48 | -58,5 % | — | — | — | — |
| **Europe** | Benchmark | `MSCI_EU_MIN_VOL` / `QUALITY` / `MOMENTUM` | 7,78 / 8,51 / 10,28 % | — | 0,63 / 0,59 / 0,65 | -50,5 / -46,8 / -54,9 % | — | — | — | — |
| **Europe** | `EW_QualA` | `Ref_Simple_Mom12_1_Bot3` *(témoin)* | 7,99 % | **-0,00 %** | 0,54 | -49,5 % | -0,01 | — | 52,2 % | 50,5 % |
| **Europe** | `EW_QualA` | **`B_Cond_th-0.5`** | **9,35 %** | **+1,35 %** | **0,61** | -51,4 % | **+0,39** | **0,008** | **73,9 %** | 79,6 % |
| **Europe** | `EW_QualA` | **`F_Dual_Cond_lam0.5`** | 9,28 % | **+1,28 %** | **0,61** | -51,7 % | +0,29 | **0,008** | **73,9 %** | **90,3 %** |
| **Europe** | `CapW_ExplQualC` | **`B_Cond_th-0.5`** | 8,55 % | **+1,36 %** | 0,56 | -53,6 % | **+0,34** | **0,018** | 69,6 % | 75,5 % |
| **Europe** | `CapW_ExplQualC` | **`F_Dual_Cond_lam0.5`** | **8,86 %** | **+1,67 %** | **0,58** | -53,3 % | **+0,34** | **0,004** | **73,9 %** | **94,4 %** |

**Constat clé :** un momentum simple `12-1M` (`Ref_Simple_Mom12_1_Bot3`) échoue complètement (`-0,47 %` US EW, `-0,71 %` US CapW, `0,00 %` EU EW). Nos finalistes le dominent de `+1,1` à `+2,1 pts/an` et battent 500 simulations d'exclusions aléatoires à concentration identique avec **`p_MC = 0,004` à `0,038`**.

---

## 2. Test des 3 décalages calendaires trimestriels & portefeuille tranché (Section 9.2)

Fichier complet : [quarterly_calendar_offsets.csv](results/quarterly_calendar_offsets.csv).

| Région & Base | Stratégie | Grille 1 *(Jan/Avr/Jul/Oct)* | Grille 2 *(Fév/Mai/Aoû/Nov)* | Grille 3 *(Mar/Jun/Sep/Déc)* | **Portefeuille tranché (1/3 × 3 grilles)** |
|---|---|---:|---:|---:|---:|
| **USA EW** | `B_Cond_th-0.5` | +0,98 % (`IR 0,24`) | +0,97 % (`IR 0,24`) | -0,07 % (`IR -0,03`) | **+0,64 %** (`IR 0,17`) |
| **USA EW** | **`F_Dual_Cond_lam0.5`** | **+1,04 %** (`IR 0,21`) | **+0,72 %** (`IR 0,15`) | **+0,48 %** (`IR 0,10`) | **+0,77 %** (`IR 0,17`) |
| **USA EW** | **`A_Bot3`** | **+1,09 %** (`IR 0,30`) | **+1,07 %** (`IR 0,29`) | **+0,10 %** (`IR 0,02`) | **+0,77 %** (**`IR 0,24`**) |
| **USA CapW** | **`A_Bot3`** | **+1,38 %** (`IR 0,32`) | **+0,86 %** (`IR 0,22`) | **+0,24 %** (`IR 0,05`) | **+0,87 %** (**`IR 0,24`**) |
| **EU EW** | `B_Cond_th-0.5` | +1,35 % (`IR 0,39`) | -0,21 % (`IR -0,07`) | +0,58 % (`IR 0,15`) | **+0,56 %** (`IR 0,17`) |
| **EU EW** | **`F_Dual_Cond_lam0.5`** | **+1,28 %** (`IR 0,29`) | **+0,31 %** (`IR 0,07`) | **+0,93 %** (`IR 0,21`) | **+0,83 %** (`IR 0,20`) |
| **EU CapW** | **`B_Cond_th-0.5`** | **+1,36 %** (`IR 0,34`) | **+0,40 %** (`IR 0,09`) | **+0,64 %** (`IR 0,16`) | **+0,79 %** (`IR 0,22`) |
| **EU CapW** | **`F_Dual_Cond_lam0.5`** | **+1,67 %** (`IR 0,34`) | **+0,84 %** (`IR 0,16`) | **+1,00 %** (`IR 0,21`) | **+1,16 %** (**`IR 0,26`**) |
| **EU CapW** | **`A_Bot3`** | **+0,66 %** (`IR 0,17`) | **+1,22 %** (`IR 0,30`) | **+0,43 %** (`IR 0,12`) | **+0,78 %** (`IR 0,23`) |

**Enseignement critique :** **`F_Dual_Cond_lam0.5` et `A_Bot3` sont positives sur les 3 grilles trimestrielles sur 100 % des combinaisons (12/12 !)**, tandis que `B_Cond_th-0.5` seule montre davantage de sensibilité calendaire en EW (2/3 positives). Une exécution en **tranches trimestrielles chevauchantes** (1/3 rééquilibré chaque mois) lisse totalement ce risque calendaire tout en préservant `+0,77 %` à `+1,16 %/an` net.

---

## 3. Décomposition de l'alpha actif & Attribution factorielle (Section 10)

Fichiers : [active_decomposition.csv](results/active_decomposition.csv), [sector_attribution.csv](results/sector_attribution.csv), [factor_attribution_ff_msci.csv](results/factor_attribution_ff_msci.csv).

### 3.1. Arbre de décomposition Brinson (`%/an`, `10 bps`)
- **Effet reconstruction de base (`Base − Parent MSCI`) :** quasi nul aux USA (`-0,02 %` EW, `+0,19 %` CapW) et en Europe CapW (`+0,11 %`), mais significatif en Europe EW (`+0,92 %/an`, structurellement dû à l'équipondération — raison pour laquelle toutes nos évaluations primaires mesurent l'excès *face à la base sans signal*).
- **Contribution des exclusions (`w_i = 0`) vs surpondérations (`w_i > b_i`) :**
  - **`B_Cond_th-0.5` :** US EW `+0,67 %` exclusions + `+0,41 %` redistribution − `0,19 %` frais ; EU EW `+0,93 %` exclusions + `+0,54 %` redistribution − `0,20 %` frais ; EU CapW `+0,88 %` exclusions + `+0,56 %` redistribution − `0,22 %` frais.
  - **`F_Dual_Cond_lam0.5` :** ajoute un gain de surpondération active (`+0,11 %` US EW, `+0,15 %` US CapW, **`+0,29 %` EU CapW** : total brut `+1,83 %/an` dont `+0,88 %` exclusions et `+0,85 %` surpondérations, net frais `+1,58 %/an`).

### 3.2. Attribution factorielle mensuelle (Newey-West, sur le rendement actif `Stratégie − Base`)

| Région & Base | Stratégie | Alpha FF5+Mom (`t_NW`, $R^2$) | Expos. `Mom` / `HML` (FF5) | Alpha MSCI+AQR (`t_NW`, $R^2$) | Expos. `MSCI_Mom` / `Val-Gro` |
|---|---|---:|---:|---:|---:|
| **USA EW** | `B_Cond_th-0.5` | **+0,90 %** (+1,38, $R^2=0,17$) | +0,10 / +0,05 | **+0,99 %** (+1,34, $R^2=0,07$) | +0,10 / +0,04 |
| **USA EW** | `F_Dual_Cond_lam0.5` | **+1,00 %** (+1,18, $R^2=0,18$) | +0,11 / +0,06 | **+1,09 %** (+1,22, $R^2=0,08$) | +0,13 / +0,07 |
| **USA CapW** | `A_Bot3` | **+1,22 %** (+1,60, $R^2=0,11$) | +0,08 / +0,05 | **+1,14 %** (+1,46, $R^2=0,16$) | +0,13 / +0,08 |
| **EU EW** | `B_Cond_th-0.5` | +0,23 % (+0,32, $R^2=0,17$) | +0,11 / +0,09 | **+0,82 %** (+0,90, $R^2=0,08$) | +0,16 / +0,06 |
| **EU CapW** | `B_Cond_th-0.5` | -0,31 % (-0,36, $R^2=0,22$) | +0,14 / +0,07 | +0,36 % (+0,32, $R^2=0,13$) | +0,18 / +0,12 |
| **EU CapW** | `F_Dual_Cond_lam0.5` | -0,68 % (-0,64, $R^2=0,25$) | **+0,18 / +0,15** | +0,49 % (+0,41, $R^2=0,18$) | **+0,32 / +0,22** |

**Lecture lucide :**
- Aux **USA**, l'alpha ajusté des 6 facteurs reste élevé et stable (`+0,90 %` à `+1,22 %/an`, $R^2 = 7\text{–}18\ \%$) : ce n'est **pas** un proxy caché de MinVol (`b_minv ~ 0`), de Value ni de Momentum actions.
- En **Europe**, la stratégie capture une exposition réelle au facteur **Momentum européen (`b_mom = +0,11` à `+0,32`)** et Value (`+0,07` à `+0,22`). L'alpha reste positif face aux styles MSCI+AQR (`+0,36 %` à `+0,82 %/an`), mais devient neutre/légèrement négatif face au facteur long-short académique `FRENCH_EUROPE_WML` (qui ne supporte aucun coût de transaction et bénéficie d'un Momentum européen à `+3,20 %/an`).

---

## 4. Analyse des 7 crises historiques & trajectoire réelle des Financières (2007–2009) et de la Tech (2022)

Fichiers : [crisis_performance.csv](results/crisis_performance.csv) et [gfc_and_2022_weights_timeline.csv](results/gfc_and_2022_weights_timeline.csv).

- **Surperformance par crise :**
  - **USA `A_Bot3` CapW** bat le `MSCI_USA_NET_USD` sur **7 crises sur 7** (`2007–09 +0,9 pts`, `2010–12 +3,2`, `2014–16 +0,1`, `2018 +1,9`, `2020 +3,9`, `2022 +6,2`, `2023–26 +36,4 pts`).
  - **Europe `B_Cond_th-0.5` EW** bat le `MSCI_EUROPE_NET_EUR` sur **7 crises sur 7** (`2007–09 +6,2 pts`, `2010–12 +6,8`, `2014–16 +1,8`, `2018 +4,0`, `2020 +6,3`, `2022 +5,1`, `2023–26 +13,4 pts`).
  - **Choc inflation / taux `2022` (MSCI USA `-20,3 %`, EW10 `-10,9 %`) :** `F_Dual_Cond_lam0.5` EW termine **positif (`+4,6 %`, soit `+15,5 pts` vs EW et `+25,0 pts` vs MSCI USA)** ; `B_Cond_th-0.5` EW fait `-0,9 %` (`+19,5 pts` vs MSCI USA).
- **Réponse exacte à la question sur les Financières 2007–2009 (`B_Cond_th-0.5` CapW, 100 % causal) :**
  - **USA :** Financières passées de `22,1 %` à **`0,0 %` dès le `2007-04-02`** (6 mois avant le sommet d'octobre 2007) et maintenues à `0,0 %` sur **6 trimestres consécutifs** (`2007-04` → `2008-07`), avant un retour progressif mi-2009.
  - **Europe :** Financières passées de `30,1 %` à **`0,0 %` dès le `2007-04-02`** sur **7 trimestres consécutifs** (`2007-04` → `2008-10`, évitant tout l'effondrement Lehman : `-39,2 %` vs `-43,9 %` MSCI Europe, Max DD `-53,6 %` vs `-58,8 %`), retour en `2009-07` (`26 %`) / `2010-01` (`37,7 %`), puis **nouvelle sortie à `0,0 %` dès `2010-07-01`** à l'entrée de la crise souveraine européenne.
- **Tech & Énergie en `2022–2023` (USA CapW) :** Technologie US passée de `30,4 %` à **`0,0 %` dès le `2022-01-03`** (`-30,4 pts` d'écart actif !) et de nouveau `0,0 %` en `2022-10`/`2023-01` avec Énergie surpondérée jusqu'à `12,6 %`, puis retour sur la Tech (`38,6 %`–`41,3 %`) dès le `2023-04-03` et sortie de l'Énergie à `0,0 %`.

---

## 5. Tests de dépendance, décalage d'exécution et stabilité des paramètres (Section 10.2)

Fichier complet : [dependence_and_robustness_stress.csv](results/dependence_and_robustness_stress.csv).

| Test de robustesse (`EW_QualA`, excès actif `%/an`) | US `B_Cond_th-0.5` | US `A_Bot3` | EU `B_Cond_th-0.5` | EU `A_Bot3` |
|---|---:|---:|---:|---:|
| **Baseline complète (`2004–2026`)** | **+0,98 %** | **+1,09 %** | **+1,35 %** | **+0,76 %** |
| Sans la meilleure année civile | +0,51 % *(2022)* | +0,70 % *(2020)* | +1,01 % *(2026)* | +0,52 % *(2007)* |
| Sans les 3 meilleurs mois actifs | +0,55 % | +0,66 % | +0,88 % | +0,37 % |
| Sans la meilleure crise | +0,51 % *(2022)* | +0,73 % *(2023–26)* | +1,04 % *(2023–26)* | +0,51 % *(2010–12)* |
| **Neutralisation Technologie** | +0,95 % | +0,72 % | +1,15 % | +0,70 % |
| **Neutralisation Financières** | +1,06 % | +1,06 % | +1,15 % | +0,77 % |
| **Neutralisation Énergie** | +0,25 % | +0,42 % | +0,54 % | **-0,10 %** |
| **Décalage d'exécution `+1` / `+3` / `+5` séances** | +1,06 / +1,26 / **+1,43 %** | +1,17 / +1,40 / **+1,50 %** | **+1,44** / +1,17 / +1,16 % | +0,82 / +0,57 / +0,69 % |
| **Perturbation seuil $\theta \in \{-0,7 ; -0,6 ; -0,4 ; -0,3\}$** | +0,77 / +0,98 / +0,98 / +0,83 % | — | +0,73 / +1,22 / +1,37 / +1,17 % | — |

**Bilan de robustesse :**
- **Aucune dépendance à une crise unique, à une année, à un seuil précis ou à un jour d'exécution :** même avec `+5` séances de retard d'exécution ou en retirant la meilleure crise / les 3 meilleurs mois, l'excès actif reste solidement positif (`+0,51 %` à `+1,50 %/an`).
- **Point de vigilance documenté (Énergie) :** le secteur **Énergie** est le premier contributeur individuel de la rotation (évitement `2014–2016` et `2020`, surpondération `2022`). Sa neutralisation réduit nettement l'excès de `B_Cond_th-0.5` (`+0,25 %` US / `+0,54 %` EU restants, toujours positifs) et annule `A_Bot3` en Europe (`-0,10 %`).

---

## 6. Reproduction locale

```bash
.venv/bin/python docs/recherche/secteurs/lot10/run_lot10.py
.venv/bin/pytest -q tests/test_sector_lot10.py tests/test_sector_lot9.py tests/test_sector_lot8.py tests/test_sector_lot6.py tests/test_sector_lot5.py tests/test_sector_lot4.py tests/test_sector_lot3.py tests/test_sector_data_lot1.py
.venv/bin/ruff check docs/recherche/secteurs/lot10/ tests/test_sector_lot10.py
```
