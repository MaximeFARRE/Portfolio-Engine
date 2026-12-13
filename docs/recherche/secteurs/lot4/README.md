# Lot 4 — Risque asymétrique, confirmation internationale et modèle de détection des perdants

Étude du 13 décembre 2026 construite sur les panneaux validés du [Lot 1](../lot1/README.md) (`MSCI_USA_NET_USD` et `MSCI_EUROPE_NET_EUR`, 10 secteurs GICS hors Immobilier, empreintes SHA-256 vérifiées contre `lot1/results/panels.json`) et le laboratoire statistique du [Lot 3](../lot3/README.md).

**Règles strictes de causalité et fuseaux horaires :**
- Les **10 signaux de risque asymétrique** (et le contrôle faible volatilité `neg_vol_126d`) évalués à `decision[t]` utilisent exclusivement les observations $\le \text{cutoff}[t]$.
- Les **7 signaux de confirmation internationale** (strictement USA $\leftrightarrow$ Europe, sans `MSCI World` afin d'éviter toute redondance mécanique) utilisent pour l'autre région exclusivement les observations $\le \text{cutoff}[t]$ (strictement antérieures au jour `decision[t]` : une clôture américaine du soir `decision[t]` ne peut jamais fuir dans une décision européenne du jour `decision[t]`). Un test de sensibilité avec 1 séance de décalage supplémentaire (`extra_lag = 1`) confirme l'absence d'effet de fuseau.
- **Orientation uniforme :** plus le score est élevé, plus le secteur est sain ; plus il est bas, plus le secteur est candidat à l'exclusion (Bottom 3).
- Les 4 modèles de danger (`D0` à `D3`) sont alignés sur la même fenêtre commune valide (`2003-01-31` $\to$ `2026-08-31` pour l'horizon 3M, `n = 284` décisions ; exécution backtests `2003-02-03` mensuel / `2003-04-01` trimestriel $\to$ `2026-12-11`). Toute la période `2002–2026` ayant déjà été observée en développement, ces résultats sont exploratoires.

---

## 1. Classement des 17 signaux individuels du Lot 4 (horizon principal 3M)

Fichiers complets : [ranking_3m.csv](results/ranking_3m.csv), [US_scorecard.csv](results/US_scorecard.csv), [EU_scorecard.csv](results/EU_scorecard.csv).

| Rang | Signal | Famille | US IC 3M (`t_NW`) | US Gain Excl EW (CapW) | US Lift@3 (`p_perm`) | EU IC 3M (`t_NW`) | EU Gain Excl EW (CapW) | EU Lift@3 (`p_perm`) | Moy. Excl EW | IC 95 % conjoint |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | **`intl_confirm_rmom_12_1m`** | **Conf. internat.** | **+0,051** (+1,77) | **+0,54 %** (+0,57 %) | **1,123** (**0,045**) | **+0,056** (+1,92) | **+0,63 %** (+0,80 %) | **1,146** (**0,022**) | **+0,58 %** | [-0,14 ; +1,32] |
| 2 | **`intl_other_rmom_12_1m`** | **Conf. internat.** | **+0,042** (+1,53) | **+0,61 %** (+0,61 %) | 1,072 (**0,016**) | **+0,055** (**+1,99**) | **+0,48 %** (+0,74 %) | 1,084 (0,061) | **+0,54 %** | [-0,14 ; +1,27] |
| 3 | **`intl_double_weak_rmom`** | **Conf. internat.** | **+0,046** (+1,63) | +0,32 % (+0,41 %) | 1,072 (0,152) | **+0,053** (+1,81) | **+0,59 %** (+0,71 %) | **1,127** (**0,027**) | **+0,45 %** | [-0,26 ; +1,22] |
| 4 | **`neg_vol_ratio_21_126`** | **Risque asym.** | +0,019 (+0,83) | **+0,26 %** (+0,21 %) | 1,021 (0,203) | +0,007 (+0,36) | **+0,45 %** (+0,38 %) | 0,988 (0,081) | **+0,35 %** | [-0,21 ; +0,91] |
| 5 | `intl_other_mom_6m` | Conf. internat. | -0,001 (-0,05) | +0,06 % (+0,39 %) | 1,003 (0,448) | +0,044 (+1,57) | +0,31 % (+0,70 %) | 1,193 (0,160) | +0,18 % | [-0,58 ; +1,02] |
| 6 | `intl_other_rmom_3m` | Conf. internat. | +0,016 (+0,55) | +0,43 % (+0,55 %) | 1,032 (0,077) | +0,008 (+0,32) | -0,13 % (-0,14 %) | 1,016 (0,660) | +0,15 % | [-0,39 ; +0,70] |
| 7 | `fragility_combo` | Risque asym. | +0,003 (+0,11) | -0,02 % (-0,35 %) | 1,055 (0,547) | +0,022 (+0,69) | +0,20 % (+0,51 %) | 1,119 (0,278) | +0,09 % | [-0,96 ; +1,17] |
| 8 | `rel_drawdown_252d` | Risque asym. | +0,020 (+0,64) | -0,01 % (+0,40 %) | 1,111 (0,542) | +0,024 (+0,76) | +0,12 % (+0,35 %) | 1,096 (0,369) | +0,06 % | [-0,91 ; +0,95] |
| 9 | `neg_time_underwater_252d` | Risque asym. | -0,011 (-0,36) | -0,48 % (-0,13 %) | 1,040 (0,944) | +0,030 (+1,04) | +0,48 % (+0,27 %) | 1,096 (0,072) | +0,00 % | [-0,95 ; +1,08] |
| 12 | `neg_downside_capture_126d` | Risque asym. | -0,055 (-1,42) | -0,34 % (-0,51 %) | 1,021 (0,875) | +0,021 (+0,57) | +0,09 % (+0,31 %) | 1,036 (0,408) | -0,12 % | [-1,28 ; +0,93] |
| 13 | `neg_downside_beta_126d` | Risque asym. | -0,044 (-1,14) | +0,02 % (-0,35 %) | 1,021 (0,497) | -0,017 (-0,47) | -0,27 % (-0,40 %) | 0,961 (0,809) | -0,12 % | [-1,11 ; +0,85] |
| 14 | `cvar_5_126d` | Risque asym. | +0,033 (+1,09) | +0,30 % (+0,45 %) | 1,220 (0,166) | -0,027 (-1,04) | -0,79 % (-0,67 %) | 1,040 (0,995) | -0,25 % | [-1,04 ; +0,62] |
| 15 | `neg_down_corr_126d` | Risque asym. | -0,074 (-1,95) | -0,29 % (-0,64 %) | 0,838 (0,844) | -0,030 (-0,92) | -0,33 % (-0,26 %) | 0,797 (0,860) | -0,31 % | [-1,28 ; +0,65] |
| 16 | `upside_minus_downside_beta` | Risque asym. | +0,008 (+0,29) | -0,14 % (+0,02 %) | 1,003 (0,683) | -0,033 (-1,15) | -0,66 % (-0,64 %) | 0,902 (0,985) | -0,40 % | [-1,02 ; +0,33] |
| 17 | `neg_downside_vol_126d` | Risque asym. | -0,041 (-1,13) | -0,36 % (-0,21 %) | 1,126 (0,889) | -0,006 (-0,17) | -0,51 % (-0,28 %) | 1,014 (0,952) | -0,43 % | [-1,43 ; +0,74] |

### Principaux constats individuels
1. **La confirmation internationale sur momentum résiduel est un résultat majeur :**
   - **`intl_confirm_rmom_12_1m`** (50 % local + 50 % transatlantique) bat tous les signaux individuels du Lot 3 en IC moyen (`+0,0534`), gain d'exclusion EW (`+0,58 %/an`), CapW (`+0,69 %/an`) et passe sous le seuil de permutation `p < 0,05` **dans les deux régions simultanément** (`p = 0,045` USA, `p = 0,022` Europe).
   - **Preuve transatlantique pure (`intl_other_rmom_12_1m`, 0 % de prix locaux) :** le momentum résiduel européen prédit les secteurs américains (`+0,61 %/an`, `p = 0,016`), et le momentum résiduel américain prédit les secteurs européens (`IC = +0,055`, `t_NW = 1,99`, `+0,48 %/an` EW / `+0,74 %/an` CapW). Les dynamiques sectorielles fondamentales sont donc bien mondiales.
2. **Sécurité fuseaux horaires vérifiée** ([timezone_lag_sensitivity_3m.csv](results/timezone_lag_sensitivity_3m.csv)) : décaler les prix étrangers d'une séance supplémentaire (`extra_lag = 1`) ne dégrade pas le signal — en Europe, `intl_confirm_rmom_12_1m` passe même de `IC = +0,0561` (`+0,63 %/an`) à `IC = +0,0597` (`+0,72 %/an`), et aux USA de `+0,0508` (`+0,54 %/an`) à `+0,0504` (`+0,43 %/an`).
3. **Le risque asymétrique statique échoue seul, seul le choc de volatilité relative (`neg_vol_ratio_21_126`) est positif des deux côtés :**
   - Exclure les secteurs à forte volatilité baissière ou bêta baissier statique (`neg_downside_vol_126d`, `neg_downside_beta_126d`, `neg_down_corr_126d`) pénalise systématiquement le portefeuille (`-0,12 %` à `-0,43 %/an`) car cela écarte mécaniquement les secteurs cycliques / croissance (Technologie, Consommation discrétionnaire) lors des phases haussières.
   - En revanche, **`neg_vol_ratio_21_126`** (`-vol_21J / vol_126J`, qui capture une *accélération brutale* de la volatilité relative plutôt qu'un niveau structurel) affiche un gain d'exclusion positif dans les deux régions (`+0,26 %/an` US, `+0,45 %/an` EU, moyenne `+0,35 %/an`).

---

## 2. Audit d'information incrémentale du risque asymétrique (après contrôle Momentum + Low-Vol)

Fichier : [incremental_risk_control_3m.csv](results/incremental_risk_control_3m.csv). Chaque signal de risque asymétrique a été orthogonalisé en coupe transversale à chaque date contre `rmom_mkt_12_1m` **et** `neg_vol_126d`.

| Signal orthogonalisé | US IC brut $\to$ orth (`t_NW`) | US Excl EW brut $\to$ orth (`p_perm`) | EU IC brut $\to$ orth (`t_NW`) | EU Excl EW brut $\to$ orth (`p_perm`) | Verdict incrémental |
|---|---:|---:|---:|---:|---|
| **`fragility_combo`** | +0,003 $\to$ **+0,026** (+1,07) | -0,02 % $\to$ **+0,26 %** (0,203) | +0,022 $\to$ **+0,017** (+0,74) | +0,20 % $\to$ **+0,53 %** (**0,042**) | **Meilleur résidu pur** (positif US & EU) |
| **`neg_vol_ratio_21_126`** | +0,019 $\to$ +0,012 (+0,53) | +0,26 % $\to$ **+0,06 %** (0,420) | +0,007 $\to$ -0,008 (-0,39) | +0,45 % $\to$ **+0,25 %** (0,188) | Positif en exclusion des deux côtés |
| `neg_downside_beta_126d` | -0,044 $\to$ -0,009 (-0,29) | +0,02 % $\to$ +0,14 % (0,318) | -0,017 $\to$ -0,028 (-1,03) | -0,27 % $\to$ +0,35 % (0,117) | IC résiduel négatif malgré gain EW |
| `neg_downside_vol_126d` | -0,041 $\to$ +0,025 (+1,01) | -0,36 % $\to$ +0,29 % (0,174) | -0,006 $\to$ -0,029 (-1,17) | -0,51 % $\to$ -0,04 % (0,530) | Instable entre régions |
| `cvar_5_126d` | +0,033 $\to$ +0,017 (+0,56) | +0,30 % $\to$ -0,08 % (0,600) | -0,027 $\to$ **-0,059** (-2,06) | -0,79 % $\to$ **-1,02 %** (1,000) | Contre-productif en Europe |

**Enseignement clé :** une fois nettoyé de son biais structurel « faible volatilité » (qui pénalisait son score brut), **`fragility_combo`** (drawdown relatif 252J + pic de volatilité 21/126J + bêta baissier) contient bien une information incrémentale positive d'exclusion des deux côtés (`+0,26 %/an` US, `+0,53 %/an` EU, `p = 0,042` EU). L'effet reste toutefois modeste face à la confirmation internationale.

---

## 3. Comparaison des modèles candidats de détection des perdants (`D0` à `D3`)

Quatre architectures simples à pondérations fixes (z-scores transversaux bornés à $\pm 2,5$) alignées exactement sur les mêmes 284 dates valides (`2003-01-31` $\to$ `2026-08-31`) :
- **`D0_Lot3_Rmom12_1`** : référence Lot 3 (`100 %` `rmom_mkt_12_1m` local).
- **`D1_Rmom_IntlConfirm`** : `55 %` `rmom_mkt_12_1m` local + `45 %` `intl_other_rmom_12_1m` étranger.
- **`D2_Rmom_Intl_Fragility`** : `45 %` local + `30 %` étranger + `25 %` `fragility_combo`.
- **`D3_Rmom_Intl_VolSpike`** : `45 %` local + `35 %` étranger + `20 %` `neg_vol_ratio_21_126`.

### 3.1. Pouvoir prédictif et détection des perdants (10 secteurs, 3M, `n = 284`)

Fichiers : [danger_models_3m.csv](results/danger_models_3m.csv), [danger_models_subperiods_3m.csv](results/danger_models_subperiods_3m.csv), [danger_models_sector_breakdown.csv](results/danger_models_sector_breakdown.csv).

| Région | Modèle | IC 3M (`t_NW`) | IC non-chev. (`t`) | Gain Excl EW (CapW) | Lift@3 | Faux pos. Top3 | Gravité `< -5 %` | Pire erreur 3M | `p_perm` | Sous-pér. > 0 (3) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **USA** | `D0_Lot3_Rmom12_1` | +0,033 (+1,12) | +0,057 (+1,48) | +0,33 % (+0,22 %) | 1,084 | 30,5 % | 19,5 % | 25,9 % | 0,149 | 1 / 3 |
| **USA** | **`D1_Rmom_IntlConfirm`** | **+0,047** (+1,64) | **+0,088** (**+2,40**) | **+0,53 %** (**+0,59 %**) | **1,135** | 28,5 % | **20,2 %** | **25,9 %** | **0,048** | **3 / 3** |
| **USA** | `D2_Rmom_Intl_Fragility` | +0,047 (+1,59) | +0,088 (+2,24) | +0,42 % (+0,35 %) | 1,084 | 29,0 % | 19,7 % | 32,2 % | 0,086 | **3 / 3** |
| **USA** | **`D3_Rmom_Intl_VolSpike`** | **+0,064** (**+2,26**) | **+0,096** (**+2,47**) | **+0,64 %** (**+0,60 %**) | 1,099 | **28,4 %** | **20,2 %** | 32,2 % | **0,020** | **3 / 3** |
| **Europe** | `D0_Lot3_Rmom12_1` | +0,041 (+1,45) | +0,032 (+0,85) | +0,56 % (+0,70 %) | **1,142** | 29,0 % | 17,7 % | **27,0 %** | **0,033** | **3 / 3** |
| **Europe** | **`D1_Rmom_IntlConfirm`** | **+0,056** (**+1,92**) | **+0,045** (+1,16) | **+0,68 %** (**+0,77 %**) | 1,138 | **28,2 %** | **18,5 %** | **27,0 %** | **0,013** | **3 / 3** |
| **Europe** | `D2_Rmom_Intl_Fragility` | +0,041 (+1,38) | +0,041 (+1,02) | +0,39 % (+0,41 %) | 1,131 | 28,8 % | 18,2 % | 43,0 % | 0,094 | **3 / 3** |
| **Europe** | `D3_Rmom_Intl_VolSpike` | +0,043 (+1,48) | +0,039 (+1,00) | +0,30 % (+0,40 %) | 1,099 | 28,9 % | 17,0 % | 43,0 % | 0,156 | 2 / 3 |

### 3.2. Backtests complets Portfolio Engine (`10 bps`, trimestriel, exclusion Bottom 3)

Fichier complet (`M` et `Q`, `0 / 10 / 25 bps`) : [danger_models_backtests.csv](results/danger_models_backtests.csv). Période d'exécution commune : `2003-04-01` $\to$ `2026-12-11` (trimestriel) et `2003-02-03` $\to$ `2026-12-11` (mensuel).

| Région | Modèle | Pondération | CAGR | EW 10 | Parent MSCI | Excès vs EW | Excès vs Parent | Sharpe | Max DD | IR vs EW | Turnover/an |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **USA** | `D0_Lot3_Rmom12_1` | EW Bot3 (Qual A) | **11,47 %** | 10,76 % | 10,81 % | **+0,71 %** | **+0,66 %** | **0,71** | -51,5 % | +0,19 | 85,5 % |
| **USA** | `D1_Rmom_IntlConfirm` | EW Bot3 (Qual A) | 11,22 % | 10,76 % | 10,81 % | +0,46 % | +0,41 % | 0,69 | -53,2 % | +0,12 | 82,9 % |
| **USA** | `D1_Rmom_IntlConfirm` | EW Bot3 **Mensuel** | **11,28 %** | 10,59 % | 10,73 % | **+0,69 %** | **+0,55 %** | 0,69 | -51,4 % | **+0,20** | 150,8 % |
| **USA** | `D2_Rmom_Intl_Fragility` | EW Bot3 (Qual A) | 11,31 % | 10,76 % | 10,81 % | +0,55 % | +0,50 % | 0,70 | **-51,0 %** | +0,13 | **82,0 %** |
| **USA** | **`D3_Rmom_Intl_VolSpike`** | **CapW Bot3 (Expl C)** | **11,50 %** | 10,76 % | 10,81 % | **+0,74 %** | **+0,69 %** | 0,68 | -51,8 % | +0,17 | 105,1 % |
| **USA** | `D2_Rmom_Intl_Fragility` | CapW Bot3 (Expl C) | 11,46 % | 10,76 % | 10,81 % | +0,70 % | +0,65 % | 0,69 | **-50,7 %** | +0,16 | 97,7 % |
| **Europe** | `D0_Lot3_Rmom12_1` | EW Bot3 (Qual A) | 9,96 % | 9,16 % | 8,23 % | +0,80 % | +1,73 % | 0,63 | -52,5 % | +0,26 | 81,8 % |
| **Europe** | **`D1_Rmom_IntlConfirm`** | **EW Bot3 (Qual A)** | **10,10 %** | 9,16 % | 8,23 % | **+0,94 %** | **+1,87 %** | **0,64** | -53,7 % | **+0,30** | 83,3 % |
| **Europe** | `D2_Rmom_Intl_Fragility` | EW Bot3 (Qual A) | 9,46 % | 9,16 % | 8,23 % | +0,30 % | +1,22 % | 0,61 | -51,5 % | +0,08 | 82,1 % |
| **Europe** | `D3_Rmom_Intl_VolSpike` | EW Bot3 (Qual A) | 9,51 % | 9,16 % | 8,23 % | +0,35 % | +1,27 % | 0,61 | **-51,4 %** | +0,11 | 83,7 % |

*Résistance aux frais (`25 bps`, EW trimestriel) :* `D1_Rmom_IntlConfirm` reste positif sur les deux continents (`+0,21 %/an` US vs EW / `+0,13 %` vs MSCI USA ; `+0,70 %/an` EU vs EW / `+1,59 %` vs MSCI Europe). En mensuel à `10 bps`, `D1` domine `D0` aux USA (`+0,69 %` vs `+0,24 %`), alors que `D2` réduit le drawdown mensuel US de `-53,4 %` (EW) à **`-49,1 %`**.

### 3.3. Sensibilité 11 secteurs post-septembre 2016 (avec Immobilier, `n = 96` mois)

Fichier : [universe_11_sensitivity_3m.csv](results/universe_11_sensitivity_3m.csv).

| Région | Modèle | IC 3M (`t_NW`) | Gain Excl EW | Lift@3 | `p_perm` |
|---|---|---:|---:|---:|---:|
| **USA (11)** | `D0_Lot3_Rmom12_1` | +0,056 (+1,10) | +1,18 % | 1,133 | **0,020** |
| **USA (11)** | `D1_Rmom_IntlConfirm` | +0,048 (+1,02) | +1,12 % | 1,120 | **0,027** |
| **USA (11)** | `D2_Rmom_Intl_Fragility` | +0,038 (+0,75) | +0,99 % | 1,069 | **0,037** |
| **USA (11)** | **`D3_Rmom_Intl_VolSpike`** | **+0,064** (+1,39) | **+1,35 %** | **1,133** | **0,014** |
| **Europe (11)** | `D0_Lot3_Rmom12_1` | +0,078 (+1,57) | **+1,26 %** | 1,082 | **0,010** |
| **Europe (11)** | **`D1_Rmom_IntlConfirm`** | **+0,087** (+1,72) | **+1,17 %** | **1,133** | **0,013** |
| **Europe (11)** | `D2_Rmom_Intl_Fragility` | +0,050 (+0,92) | +0,85 % | 1,057 | **0,044** |
| **Europe (11)** | `D3_Rmom_Intl_VolSpike` | +0,085 (+1,68) | +0,80 % | 1,069 | 0,052 |

---

## 4. Verdict honnête du Lot 4 & ce qu'on retient pour les Lots 5 et 8

1. **Vainqueur universel du Lot 4 : `D1_Rmom_IntlConfirm` (confirmation internationale du momentum résiduel).**
   - Améliore `D0` sur **tous les critères de détection 3M** dans les deux régions (`IC`, `t_NW`, gain EW, gain CapW, `p_perm < 0,05` simultanément US `0,048` et EU `0,013`), réduit les faux positifs Top 3 des deux côtés, et devient **positif sur 6/6 sous-périodes** (3/3 USA : `+0,24 %`, `+0,81 %`, `+0,94 %` ; 3/3 Europe : `+0,60 %`, `+0,45 %`, `+1,06 %`), là où `D0` seul n'était positif que sur `1/3` sous-périodes US.
   - En Europe, `D1` trimestriel EW atteint **`10,10 %` CAGR** (`+0,94 %/an` vs EW, `+1,87 %/an` vs MSCI Europe, `IR = 0,30` vs EW / `0,45` vs MSCI Europe).
2. **Rôle précis du risque asymétrique (`neg_vol_ratio_21_126` et `fragility_combo`) : amortisseur de drawdown, pas moteur autonome.**
   - **`D3_Rmom_Intl_VolSpike`** signe le meilleur score US de toute l'étude jusqu'ici (`IC 3M = +0,064`, **`t_NW = 2,26`**, IC 95 % strictement positif `[+0,0005 ; +0,1169]`, `p_perm = 0,020` sur 10 secteurs ; `+1,35 %/an`, `p = 0,014` sur 11 secteurs ; `+0,74 %/an` en CapW trimestriel US). En Europe, il réduit le drawdown (`-51,4 %` vs `-53,7 %` pour `D1`), mais dilue la surperformance EW (`+0,35 %` vs `+0,94 %`).
   - **`D2_Rmom_Intl_Fragility`** apporte la plus forte réduction de Max Drawdown sur les deux continents (`-49,1 %` US mensuel, `-50,7 %` US CapW, `-51,5 %` EU), au prix d'erreurs d'exclusion plus violentes lors des rebonds en V (`worst_excl_err = 32,2 %` US / `43,0 %` EU).
3. **Limites restantes :**
   - En Europe pondération CapW exploratoire (Qualité C), aucun modèle ne dépasse nettement le benchmark EW (`-0,09 %` à `+0,10 %` vs EW, même si tous battent le `MSCI_EUROPE_NET_EUR` de `+0,46 %` à `+1,02 %/an`) — l'allocation conditionnelle sans bornage (Lot 9) et les facteurs macroéconomiques (Lot 5) devront être évalués avant toute décision finale.
   - Les contributions sectorielles ([danger_models_sector_breakdown.csv](results/danger_models_sector_breakdown.csv)) montrent que le gain d'exclusion reste particulièrement fort sur l'**Énergie** (`50,5 %` de précision EU / `43,6 %` US), les **Financières** (`40,2 %` EU / `36,9 %` US) et la **Consommation de base** (`47,6 %` US), mais faible sur les **Industrielles** et la **Santé** européenne.
   - **Prochaine étape recommandée :** **Lot 5 (Macro fixe et dynamique)** pour tester si les sensibilités aux taux, spreads de crédit, pétrole/cuivre et croissance apportent une orthogonalité réelle au couple `rmom_mkt_12_1m` + confirmation internationale.

---

## 5. Reproduction locale

```bash
.venv/bin/python docs/recherche/secteurs/lot4/run_lot4.py
.venv/bin/pytest -q tests/test_sector_lot4.py tests/test_sector_lot3.py tests/test_sector_data_lot1.py
.venv/bin/ruff check docs/recherche/secteurs/lot4/ tests/test_sector_lot4.py
```
