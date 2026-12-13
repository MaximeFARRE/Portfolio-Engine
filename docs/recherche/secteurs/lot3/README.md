# Lot 3 — Momentum relatif, momentum résiduel et dégradation de tendance

Étude du 13 décembre 2026 construite directement sur les panneaux et calendriers validés du [Lot 1](../lot1/README.md) (`MSCI_USA_NET_USD` et `MSCI_EUROPE_NET_EUR` natifs, 10 secteurs GICS hors Immobilier, 300 décisions mensuelles du `2001-12-31` au `2026-11-30`, empreintes SHA-256 vérifiées contre `lot1/results/panels.json`).

**Règles de causalité strictes :**
- Chaque signal évalué à `decision[t]` utilise exclusivement les observations $\le \text{cutoff}[t]$.
- Les rendements futurs à horizon $h \in \{1\text{M}, 3\text{M}, 6\text{M}, 12\text{M}\}$ sont mesurés exactement de `execution[t]` à `execution[t+h]` ; les horizons futurs incomplets sont exclus (`299 / 297 / 294 / 288` observations maximales avant préchauffage).
- Pour le **momentum résiduel**, les coefficients OLS ($\alpha, \beta$) sont estimés exclusivement sur une fenêtre antérieure et strictement disjointe de la fenêtre d'accumulation des résidus (`[cutoff − h − 252, cutoff − h − 1]` → résidus hors échantillon accumulés sur `[cutoff − h, cutoff]`).
- Toute la période `2002–2026` ayant déjà été observée en développement, ces résultats constituent une sélection exploratoire de briques pour les lots suivants (aucun test final indépendant).

---

## 1. Classement des 21 signaux individuels (horizon principal 3M)

Fichiers complets : [ranking_3m.csv](results/ranking_3m.csv), [US_scorecard.csv](results/US_scorecard.csv), [EU_scorecard.csv](results/EU_scorecard.csv).

| Rang | Signal | Famille | US IC 3M (`t_NW`) | US Gain Excl EW | US Lift@3 (`p_perm`) | EU IC 3M (`t_NW`) | EU Gain Excl EW | EU Lift@3 (`p_perm`) | Moy. Gain Excl | IC 95 % conjoint |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | `slope_accel` | Tendance & dégrad. | -0,022 (-0,78) | +0,07 % | 1,018 (0,435) | +0,046 (+1,73) | +0,85 % | 1,119 (0,005) | **+0,46 %** | [-0,21 ; +1,04] |
| 2 | **`rmom_mkt_12_1m`** | **Momentum résiduel** | **+0,033** (+1,12) | **+0,33 %** | **1,084** (0,149) | **+0,042** (+1,47) | **+0,56 %** | **1,142** (**0,037**) | **+0,45 %** | [-0,37 ; +1,24] |
| 3 | `rmom_mkt_rates_oil_6m` | Momentum résiduel | +0,025 (+1,00) | **+0,45 %** | 1,042 (0,077) | -0,003 (-0,09) | +0,22 % | 1,069 (0,246) | **+0,34 %** | [-0,28 ; +1,11] |
| 4 | `pct_pos_months_12m` | Tendance & dégrad. | +0,027 (+0,89) | -0,05 % | 1,002 (0,562) | **+0,049** (+1,61) | **+0,68 %** | 1,100 (**0,017**) | +0,32 % | [-0,72 ; +1,26] |
| 5 | `rmom_mkt_style_6m` | Momentum résiduel | +0,025 (+1,09) | +0,30 % | 1,027 (0,171) | +0,016 (+0,62) | +0,31 % | 1,100 (0,162) | +0,30 % | [-0,29 ; +0,92] |
| 6 | `rmom_mkt_rates_6m` | Momentum résiduel | +0,029 (+1,19) | +0,34 % | 1,019 (0,146) | -0,004 (-0,15) | +0,23 % | 1,065 (0,243) | +0,29 % | [-0,41 ; +1,17] |
| 10 | `mom_12_1m_vol` | Momentum relatif | +0,030 (+0,94) | +0,04 % | 1,055 (0,456) | +0,037 (+1,17) | +0,28 % | 1,044 (0,192) | +0,16 % | [-0,97 ; +1,21] |
| 13 | `mom_12_1m` | Momentum relatif | +0,021 (+0,63) | -0,19 % | 1,040 (0,735) | +0,040 (+1,23) | +0,38 % | 1,066 (0,120) | +0,10 % | [-0,93 ; +1,15] |
| 16 | `mom_6m` | Momentum relatif | +0,015 (+0,48) | -0,06 % | 1,053 (0,593) | -0,002 (-0,07) | +0,12 % | 1,041 (0,369) | +0,03 % | — |
| 18 | `mom_3m` | Momentum relatif | -0,003 (-0,12) | -0,45 % | 0,990 (0,933) | +0,007 (+0,28) | +0,06 % | 1,030 (0,443) | -0,20 % | — |

### Principaux constats
1. **Supériorité nette du momentum résiduel sur le momentum relatif brut :** neutraliser le bêta marché (puis les taux/style) sur la fenêtre pré-accumulation fait nettement progresser la détection des perdants aux USA comme en Europe. **`rmom_mkt_12_1m`** domine clairement le momentum brut `mom_12_1m` (`+0,45 %/an` vs `+0,10 %/an`, Lift@3 moyen `1,113` vs `1,053`, IC 3M `+0,033` US et `+0,042` EU, IC 6M US `+0,046`).
2. **Faux positif détecté par l'audit sous-périodes sur `slope_accel` :** bien que 1er en moyenne globale (`+0,46 %/an`), `slope_accel` provient presque exclusivement de l'Europe pré-2016 (`+1,62 %/an`) et devient **négatif sur `2021–2026`** aux USA (`-0,83 %/an`) et en Europe (`-0,06 %/an`), ainsi que sur l'univers 11 secteurs (`-0,48 %` US, `-0,16 %` EU). Il ne doit pas être retenu comme signal autonome.
3. **Lucidité statistique :** sur 10 secteurs, les `t_NW` individuels restent entre `1,1` et `1,7` et l'IC 95 % par bootstrap conjoint USA+Europe inclut `0` sur 25 ans (`[-0,37 ; +1,24]` pour `rmom_mkt_12_1m`). Aucun signal prix/momentum isolé ne suffit à lui seul : ils constituent une première brique à croiser avec le risque asymétrique (Lot 4) et la macro (Lot 5).

---

## 2. Stabilité temporelle (ruptures GICS) et sensibilité 11 secteurs (avec Immobilier)

Fichiers : [subperiods_3m.csv](results/subperiods_3m.csv) et [universe_11_sensitivity_3m.csv](results/universe_11_sensitivity_3m.csv).

- **`rmom_mkt_12_1m` sur les 3 sous-périodes (10 secteurs, 3M) :**
  - **Europe :** positif sur **3/3 sous-périodes** — `2002–2015` (`+0,68 %/an`, IC `+0,049`), `2016–2020` (`+0,56 %/an`, IC `+0,012`), `2021–2026` (`+0,26 %/an`, IC `+0,051`).
  - **USA :** neutre sur `2002–2015` (`-0,08 %/an`) et `2016–2020` (`-0,20 %/an`, IC `+0,063`), puis très fort sur **`2021–2026` (`+1,73 %/an`, IC `+0,083`, Lift@3 `1,225`)** — précisément la période où le momentum brut s'est effondré.
- **Sensibilité 11 secteurs post-septembre 2016 (avec Immobilier, `n = 96–97` mois) :**
  - **`rmom_mkt_12_1m`** se renforce nettement sur les 11 secteurs des deux côtés de l'Atlantique :
    - **USA :** `IC 3M = +0,056`, gain d'exclusion **`+1,18 %/an`**, `Lift@3 = 1,133`, **`p_perm = 0,020`**.
    - **Europe :** `IC 3M = +0,075`, gain d'exclusion **`+1,24 %/an`**, `Lift@3 = 1,071`, **`p_perm = 0,005`**.
  - En Europe sur 11 secteurs, `rmom_mkt_style_6m` (`+0,92 %/an`, `p = 0,029`) et `rmom_mkt_rates_6m` (`+0,83 %/an`, `p = 0,045`) passent aussi sous le seuil de 5 %.

---

## 3. Analyse des 4 quadrants et transition `Essoufflement → Dégradation`

Fichier : [quadrants_3m.csv](results/quadrants_3m.csv) (croisement `mom_6m` × `slope_accel`, horizon 3M).

| Région | Quadrant / Transition | Obs. | Excès rel. 3M ann. | Prob. Bottom 3 | Lift Bottom 3 | Prob. `< -5 %` |
|---|---|---:|---:|---:|---:|---:|
| USA | Leadership (`Mom >= 0, Acc >= 0`) | 712 | -0,07 % | 27,9 % | 0,932 | 17,6 % |
| USA | **Transition `Essoufflement → Dégradation`** | **127** | **-2,84 %** | 30,7 % | 1,024 | **20,5 %** |
| Europe | Leadership (`Mom >= 0, Acc >= 0`) | 749 | **+2,15 %** | 27,1 % | 0,903 | 14,0 % |
| Europe | Dégradation (`Mom < 0, Acc < 0`) | 718 | -1,07 % | 35,1 % | 1,170 | 18,9 % |
| Europe | **Transition `Essoufflement → Dégradation`** | **117** | **-2,68 %** | **40,2 %** | **1,339** | **24,8 %** |

La transition ponctuelle **`Essoufflement → Dégradation`** confirme l'hypothèse du plan sur les deux régions : rendement relatif futur de **`-2,7` à `-2,8 %/an`**, et **40,2 % de probabilité de finir Bottom 3** en Europe (24,8 % de sous-performance grave `< -5 %`). Elle sera retenue comme drapeau d'alerte candidat pour le score de danger (Lot 4 / Lot 8).

---

## 4. Backtests d'exclusion des 3 derniers secteurs (Portfolio Engine, trimestriel, 10 bps)

Fichier complet (`M` et `Q`, `0 / 10 / 25 bps`) : [backtests_bot3.csv](results/backtests_bot3.csv).
Vérification exploratoire Qualité C des pondérations estimées sur les parents natifs ([capw_meta.json](results/capw_meta.json)) : **USA $R^2 = 0,99921$** (TE `0,55 %/an`), **Europe $R^2 = 0,99919$** (TE `0,53 %/an`).

| Région | Signal | Pondération | CAGR | EW 10 | Parent MSCI | Excès vs EW | Excès vs Parent | Sharpe | Max DD | IR vs EW | Turnover/an |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **USA** | **`rmom_mkt_12_1m`** | **EW Bot3 (Qual A)** | **11,47 %** | 10,76 % | 10,81 % | **+0,71 %** | **+0,66 %** | **0,71** | -51,5 % | **+0,19** | **85,5 %** |
| **USA** | **`rmom_mkt_12_1m`** | CapW Bot3 (Expl C) | **11,27 %** | 10,76 % | 10,81 % | +0,51 % | +0,46 % | 0,67 | -52,6 % | +0,13 | 104,2 % |
| **USA** | **`rmom_mkt_rates_6m`** | **EW Bot3 (Qual A)** | **11,22 %** | 10,64 % | 10,67 % | **+0,58 %** | **+0,55 %** | 0,68 | -50,7 % | +0,17 | 97,6 % |
| **USA** | **`rmom_mkt_rates_6m`** | CapW Bot3 (Expl C) | **11,47 %** | 10,64 % | 10,67 % | **+0,83 %** | **+0,80 %** | 0,67 | -52,7 % | **+0,20** | 111,6 % |
| **Europe** | **`rmom_mkt_12_1m`** | **EW Bot3 (Qual A)** | **9,18 %** | 8,39 % | 7,46 % | **+0,79 %** | **+1,72 %** | **0,59** | -52,5 % | **+0,26** | **81,7 %** |
| **Europe** | **`rmom_mkt_12_1m`** | CapW Bot3 (Expl C) | **8,44 %** | 8,39 % | 7,46 % | +0,05 % | **+0,98 %** | 0,54 | -57,1 % | +0,04 | 96,8 % |
| **Europe** | `pct_pos_months_12m` | EW Bot3 (Qual A) | 7,62 % | 6,71 % | 5,77 % | **+0,90 %** | **+1,84 %** | 0,51 | **-49,1 %** | +0,22 | **71,0 %** |

*(Les périodes de départ des backtests respectent le préchauffage exact de chaque signal : `2004-01-02` pour `rmom_mkt_12_1m` [24 mois de préchauffage], `2003-07-01` pour `rmom_mkt_rates_6m` [18 mois], `2002-01-02` pour `pct_pos_months_12m` ; chaque témoin EW et parent est aligné sur la fenêtre exacte du signal.)*

---

## 5. Candidats retenus pour la suite (Lot 4 et Lot 8)

1. **`rmom_mkt_12_1m`** — **candidat principal du Lot 3** : seul signal positif sur les deux régions, en Qualité A (`EW`) comme en Qualité C (`CapW`), à 10 comme à 11 secteurs (`p_perm = 0,020` US / `0,005` EU sur 11 secteurs), avec un turnover modéré (~82–86 %/an).
2. **`rmom_mkt_rates_6m` / `rmom_mkt_style_6m`** — candidats secondaires de momentum résiduel multi-facteurs (faible corrélation partielle avec les signaux de tendance brute dans [redundancy_corr.csv](results/redundancy_corr.csv)).
3. **Transition `Essoufflement → Dégradation`** — drapeau discret de danger sectoriel à combiner avec les indicateurs de risque asymétrique du **Lot 4**.
4. **`pct_pos_months_12m`** — candidat spécifique de régularité de tendance (très fort en Europe, à confronter au Lot 4).

---

## 6. Reproduction locale et vérifications

```bash
work=$(mktemp -d)
.venv/bin/python docs/recherche/secteurs/lot3/run_lot3.py "$work/results"
diff -rq docs/recherche/secteurs/lot3/results "$work/results"
.venv/bin/pytest -q tests/test_sector_lot3.py tests/test_sector_data_lot1.py
.venv/bin/ruff check docs/recherche/secteurs/lot3/ tests/test_sector_lot3.py
```
