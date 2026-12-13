# Lot 6 — Audit et inventaire des données fondamentales, valorisation, breadth et flux dans FDE

Audit exhaustif en lecture seule du catalogue local Financial Data Engine (13 décembre 2026 : **1 705 séries** réparties sur **40 fournisseurs**), sans ajout de collecteur et sans reconstruction approximative, conformément à `AGENTS.md` et au plan de recherche.

Fichiers générés automatiquement : [fde_providers_summary.csv](results/fde_providers_summary.csv), [fundamental_gaps_audit.csv](results/fundamental_gaps_audit.csv), [available_factor_benchmarks.csv](results/available_factor_benchmarks.csv), [meta.json](results/meta.json).

---

## 1. Inventaire des besoins fondamentaux (Lots 6 & 7)

| Besoin du plan | Priorité | Statut FDE | Constat vérifié en base | Décision pour le Lot 7 |
|---|---|---|---|---|
| **Révisions bénéficiaires sectorielles** (EPS FY1/FY2, % pos., dispersion) | P1 | **Absent** | 0 série consensus / I/B/E/S ; `sec_edgar` couvre 7 actions US isolées (`AAPL, AMZN, GOOGL, JPM, META, MSFT, NVDA`), impropre à reconstruire 10/11 secteurs sans biais de survivance. | **Différé** — aucune proxy biaisée. |
| **Valorisation relative sectorielle** (P/E fwd, P/B, EV/EBITDA, Div. Yield) | P2 | **Absent au niveau sectoriel** | `shiller` (9 séries) et `damodaran` (8 séries) ne couvrent que le S&P 500 agrégé ; les 97 séries `msci` sont toutes en Net Total Return (0 Price Return permettant d'extraire un dividend yield implicite) ; seuls 3/11 ETF `YAHOO_XL*` ont des dividendes dans `corporate_actions`. | **Différé** — couverture sectorielle insuffisante. |
| **Breadth sectorielle** (% > MM200, EW vs CapW sectoriel, constituants PIT) | P2 | **Absent au niveau sectoriel** | 0 indice sectoriel Equal Weight (`MSCI_WORLD_EQUAL_WEIGHTED_NET_USD` et `YAHOO_RSP` = marché agrégé uniquement) ; `ken_french` ne couvre que 10 industries US en Value-Weighted (classification SIC ≠ GICS, sans EW ni Europe) ; 0 constituant PIT. | **Différé** — pas de constituants historiques sans biais de survivance. |
| **Flux ETF sectoriels, options & positionnement** | P3 | **Marché uniquement** | `cftc_cot` (49 séries macro/futures depuis juin 2006) et `cboe_put_call` couvrent le marché agrégé ; 0 série de flux / encours ETF sectoriels ni d'IV sectorielle. | **Différé** au niveau sectoriel. |
| **Pondérations sectorielles historiques officielles** (MSCI USA & Europe) | P0 | **Absent** | Confirmé sur tout le catalogue (0 table de poids officiels). | Maintenir la séparation stricte **Qualité A (EW)** vs **Qualité C exploratoire (RBSA, $R^2 = 0,9992$)**. |
| **Millésimes macro mensuels complets ALFRED** (300 fins de mois) | P1 | **Partiel (4 dates)** | 8 séries `FRED_PIT_*` déclarées mais `vintage_observations` ne couvre que les 4 dates pilotes du Lot 1. | Conserver l'univers macro sans révision du **Lot 5** (8 séries quotidiennes de marché depuis 2000). |

---

## 2. Verdict explicite sur le Lot 7

Conformément au plan de recherche (*« Lot 7 : Indicateurs fondamentaux **si disponibles** — sans ces données, je n'utiliserais pas de reconstruction approximative présentée comme un historique fiable »*) :
- **Le Lot 7 est légitimement différé** tant que des séries fondamentales sectorielles point-in-time (révisions bénéficiaires, multiples sectoriels ou indices Price Return / Equal Weight sectoriels) ne sont pas ajoutées en amont dans Financial Data Engine.
- **Spécification prioritaire si enrichissement ultérieur de FDE (par ordre d'impact attendu) :**
  1. **P0 :** Pondérations sectorielles mensuelles historiques officielles `MSCI USA` et `MSCI Europe` (remplace la Qualité C RBSA par de la Qualité A).
  2. **P1 :** Révisions bénéficiaires sectorielles PIT (ou ratios fondamentaux historiques MSCI `P/E`, `P/B`, `Dividend Yield` par secteur GICS USA & Europe).
  3. **P1 :** Synchronisation mensuelle complète `ALFRED` (`FRED_PIT_INDPRO`, `UNRATE`, `CPIAUCSL`, `PCEPILFE`) pour les 300 cutoffs.
  4. **P2 :** Indices sectoriels `Equal Weight` (pour la breadth interne) et `Price Return` (pour le dividend yield implicite `NTR / PR`).

---

## 3. Ce qui EST complet et validé en base pour la suite (Lots 8 à 11)

L'audit confirme la disponibilité immédiate de **39 séries de benchmarks factoriels et de styles** ([available_factor_benchmarks.csv](results/available_factor_benchmarks.csv)) couvrant toute la période `2000-12-29` → `2026-12-11` :
- **MSCI USA (USD, quotidien, 12 séries) & MSCI Europe (EUR, quotidien, 9 séries) :** `VALUE`, `GROWTH`, `ENHANCED_VALUE`, `HIGH_DIVIDEND`, `MIN_VOL`, `MOMENTUM`, `QUALITY`, `SMALL_CAP` — en devise native exacte de chaque portefeuille.
- **Kenneth French (US & Europe, quotidien `1990–2026`, 14 séries) :** `Mkt-RF`, `SMB`, `HML`, `RMW`, `CMA`, `Mom`/`WML`, `RF`.
- **AQR (US & Europe, mensuel, 4 séries) :** `BAB` (Betting Against Beta) et `QMJ` (Quality Minus Junk).

Ces 39 séries permettent d'exécuter intégralement et sans compromis les **Lots 8 (Modèles composites & Double score Attractivité/Danger)**, **9 (Pondération sans bornage)**, **10 (Backtests, attribution factorielle complète & robustesse par crise)** et **11 (Walk-forward & validation géographique croisée)**.

---

## 4. Reproduction locale

```bash
.venv/bin/python docs/recherche/secteurs/lot6/audit_lot6.py
.venv/bin/pytest -q tests/test_sector_lot6.py tests/test_sector_lot5.py tests/test_sector_lot4.py tests/test_sector_lot3.py tests/test_sector_data_lot1.py
.venv/bin/ruff check docs/recherche/secteurs/lot6/ tests/test_sector_lot6.py
```
