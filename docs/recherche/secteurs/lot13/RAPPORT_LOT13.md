# Lot 13 — Suivi Prospectif (Portefeuille Papier & Journal Horodaté des Décisions)

**Date de gel du protocole :** 13 décembre 2026 (cutoff de données : `2026-12-11`)  
**Protocole :** `lot13_prospective_v1` · **Modèle figé :** `lot11_m3_dual_v1`  
**Source de vérité unique :** `portfolio_engine.terminal.prospective` + `portfolio_engine.terminal.sector_rotation`

---

## 1. Objet de la validation prospective (Section 11.3)

Toute l'étude historique 2002–2026 (Lots 0 à 11) ayant été observée au fil de la recherche, seule la performance **postérieure au 11 décembre 2026** constitue une validation véritablement vierge.  
Ce Lot 13 fige intégralement les paramètres, enregistre les premières décisions **avant de connaître leurs rendements futurs** dans un journal append-only chaîné par empreintes SHA-256, et fournit la synchronisation idempotente de deux portefeuilles papier indépendants (USA en USD, Europe en EUR) dans le module Live de Portfolio Engine.

---

## 2. Protocole figé (`prospective_protocol.json`)

| Élément | Valeur figée |
|---|---|
| Univers USA | 11 secteurs GICS MSCI USA Net Total Return (`USD`) vs `MSCI_USA_NET_USD` |
| Univers Europe | 11 secteurs GICS MSCI Europe Net Total Return (`EUR`) vs `MSCI_EUROPE_NET_EUR` |
| Score de danger | `M3_Rmom_Intl_Macro` (`35% rmom_mkt_12_1m + 30% intl_other_rmom_12_1m + 20% macro_beta_credit_baa + 15% macro_fixed_6m`) |
| Score d'attractivité | `Score_Attractiveness` (`30% rmom_mkt_12_1m + 20% rmom_mkt_style_6m + 25% intl_other_rmom_12_1m + 15% macro_beta_credit_baa + 10% macro_fixed_6m`) |
| Règle de pondération | **Double décision (`dual`, `F_Dual_Cond_lam0.5`)** : exclusion (`0 %`) si `danger_z <= -0.5`, puis surpondération exponentielle $\propto b_i e^{0.5 A_i}$ |
| Bornage artificiel | **Aucun** ($w_i \ge 0$, $\sum w_i = 1$ ; concentration libre jusqu'à 100 %, exclusion totale à 0 %) |
| Bases enregistrées | `capw` (RBSA causale 126J, Qualité C) et `ew` (équipondéré exact $1/11$, Qualité A — témoin sans biais d'estimation) |
| Exécution & frais | Clôture $T+1$ strictement postérieure au cutoff ; frais centraux `10 pb` ; cadence trimestrielle (suivi mensuel journalisé) |

---

## 3. Décisions initiales enregistrées (Cutoff `2026-12-11`, statut `pending_forward_data`)

Journal append-only vérifié : `docs/recherche/secteurs/lot13/prospective_decisions.jsonl` (chaîne SHA-256 valide, 4 enregistrements initiaux).

| Région | Base | `decision_id` | `data_hash` (préfixe) | `record_hash` (préfixe) | Exclus (`0 %`) | Poids max | Active Share | `Eff N` |
|---|---|---|---|---|---|---|---|---|
| **USA (USD)** | `capw` | `9cd492ddeaa05715a526e5be` | `90396f558b35` | `516d4c9205b5` | 4 (`Finance`, `Comm.`, `Conso. disc.`, `Industrie`) | `49,09 %` | `39,80 %` | `3,23` |
| **Europe (EUR)** | `capw` | `6f33d065713c2c9d3a72beba` | `a7968c41033e` | `1318f18fdc32` | 4 (`Finance`, `Conso. disc.`, `Industrie`, `Comm.`) | `26,39 %` | `52,36 %` | `5,14` |
| **USA (USD)** | `ew` | `f4e58b1bad9df1ac5f3591eb` | `f2054542c20a` | `fb40e041f940` | 4 (`Finance`, `Comm.`, `Conso. disc.`, `Industrie`) | `24,63 %` | `36,49 %` | `6,15` |
| **Europe (EUR)** | `ew` | `98534dd363b7c1541a341345` | `1ae6651926dc` | `4ac69d2b05de` | 4 (`Finance`, `Conso. disc.`, `Industrie`, `Comm.`) | `24,28 %` | `37,97 %` | `6,15` |

### Allocations cibles initiales (`dual` / `capw`, cutoff `2026-12-11`)

| Secteur GICS | USA Cible | USA Écart | USA Décision | Europe Cible | Europe Écart | Europe Décision |
|---|---|---|---|---|---|---|
| Technologie | `49,09 %` | `+12,87 pts` | Surpondérer | `9,85 %` | `+0,95 pt` | Surpondérer |
| Santé | `20,31 %` | `+10,73 pts` | Surpondérer | `26,38 %` | `+13,80 pts` | Surpondérer |
| Énergie | `11,94 %` | `+8,23 pts` | Surpondérer | `18,46 %` | `+13,31 pts` | Surpondérer |
| Consommation de base | `10,31 %` | `+5,99 pts` | Surpondérer | `25,88 %` | `+16,79 pts` | Surpondérer |
| Matériaux | `2,90 %` | `+1,00 pt` | Surpondérer | `8,52 %` | `+3,24 pts` | Surpondérer |
| Services aux collectivités | `2,85 %` | `+0,41 pt` | Neutre | `7,84 %` | `+2,76 pts` | Surpondérer |
| Immobilier | `2,60 %` | `+0,57 pt` | Surpondérer | `3,07 %` | `+1,52 pt` | Surpondérer |
| Industrie | `0,00 %` | `-8,74 pts` | **Exclure** | `0,00 %` | `-18,67 pts` | **Exclure** |
| Consommation discrétionnaire | `0,00 %` | `-9,10 pts` | **Exclure** | `0,00 %` | `-5,55 pts` | **Exclure** |
| Services de communication | `0,00 %` | `-9,89 pts` | **Exclure** | `0,00 %` | `-3,38 pts` | **Exclure** |
| Finance | `0,00 %` | `-12,07 pts` | **Exclure** | `0,00 %` | `-24,77 pts` | **Exclure** |

---

## 4. Procédure opérationnelle (CLI & API)

À chaque fin de mois ou fin de trimestre (après actualisation de Financial Data Engine) :

1. **Enregistrer les nouvelles décisions avant toute observation future (idempotent) :**
   ```bash
   pe sectors-prospective record --region ALL --method dual --base capw
   pe sectors-prospective record --region ALL --method dual --base ew
   ```
2. **Vérifier l'intégrité cryptographique de la chaîne :**
   ```bash
   pe sectors-prospective verify
   ```
3. **Mesurer la performance réalisée strictement post-cutoff vs benchmark :**
   ```bash
   pe sectors-prospective evaluate
   # ou via l'API : GET /api/v1/terminal/sectors/prospective
   ```
4. **Provisionner / actualiser les deux portefeuilles papier dans le module Live :**
   ```bash
   pe sectors-prospective sync-paper --region ALL --propose
   ```

---

## 5. Limites documentées

- Aucune performance prospective réalisée n'est disponible à la date d'initialisation (`2026-12-11` est la dernière séance en base FDE) : les 4 décisions affichent donc `status = pending_forward_data`.
- Les portefeuilles papier ne sont pas créés automatiquement dans `~/.portfolio_engine/live.db` sans appel explicite à `pe sectors-prospective sync-paper` afin de préserver la base Live personnelle existante.
- Les pondérations de base `capw` restent en Qualité C (RBSA 126J) ; le témoin `ew` (Qualité A) est enregistré en parallèle à chaque décision pour dissocier la valeur du signal de l'estimation des poids indiciels.
