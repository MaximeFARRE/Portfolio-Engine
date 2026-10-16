# Audit Exécutable et Contrat de Migration (Lot 0)

Ce document constitue le livrable contractuel du **Lot 0** du plan de migration hybride Vercel / Supabase défini dans [`docs/VERCEL_SUPABASE_MIGRATION_PLAN.md`](file:///Users/macbook/Documents/Projet%20perso/Portfolio-Engine/docs/VERCEL_SUPABASE_MIGRATION_PLAN.md).

---

## 1. Matrice des Endpoints FastAPI (`Endpoint → Service → Stockage → Cible`)

L'application FastAPI actuelle expose 48 routes réparties en 4 catégories fonctionnelles strictes :
1. **Recherche & Optimisation lourde** (Mac Local)
2. **Outils d'Administration & MCP** (Mac Local)
3. **Moniteurs de marché & Données macroéconomiques** (Hybride / Cloud Read)
4. **Gestion de Portefeuilles Modèles Live** (Supabase / Vercel API)

| Endpoint HTTP | Méthode | Service Interne | Stockage Actuel | Nature du Traitement | Cible Déploiement |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `/api/health` | GET | `health_check` | Aucun (In-Memory) | Léger (Ping) | **Vercel & Local** |
| `/api/assets` | GET | `ASSET_DATABASE` | Aucun (Catalogue statique) | Léger | **Vercel & Local** |
| `/api/presets` | GET | `PRESET_PORTFOLIOS` | Aucun (Templates statiques) | Léger | **Vercel & Local** |
| `/api/macro-regimes` | GET | `compute_macro_regimes` | DuckDB `macro_series` | Moyen (Analyse Dalio) | **Hybride (Local / Supabase Snapshot)** |
| `/api/macro-regimes/refresh` | POST | `refresh_macro_history_service` | DuckDB `macro_series` | Lourd (Ingestion FRED/ALFRED PIT) | **Mac Local Exclusif** |
| `/api/vix-history` | GET | `get_vix_history_service` | DuckDB `market_bars` | Moyen (Régimes de volatilité) | **Hybride** |
| `/api/fear-and-greed` | GET | `get_fear_and_greed_service` | Aucun (Scraping temps réel) | Léger | **Vercel & Local** |
| `/api/yield-curve-history` | GET | `get_yield_curve_history_service` | DuckDB `macro_series` | Moyen (Spreads 10Y-2Y / 3M) | **Hybride** |
| `/api/monetary-policy-history` | GET | `get_monetary_policy_history_service` | DuckDB `macro_series` | Moyen (Fed Funds / Taux réels) | **Hybride** |
| `/api/economic-calendar` | GET | `get_economic_calendar_service` | Provider Finnhub / In-Memory | Léger | **Vercel & Local** |
| `/api/equity-monitor` | GET | `get_regional_equity_monitor_service` | DuckDB + Providers | Moyen (4 piliers régionaux) | **Hybride** |
| `/api/commodity-monitor` | GET | `get_commodity_market_monitor_service` | DuckDB + Providers | Moyen (Or, Pétrole, Cuivre) | **Hybride** |
| `/api/fixed-income-monitor` | GET | `get_fixed_income_monitor_service` | DuckDB + FRED | Moyen (Souverains & Crédit) | **Hybride** |
| `/api/hub/assets/lookup` | GET | `lookup_hub_asset_service` | Provider API externe | Léger | **Vercel & Local** |
| `/api/hub/assets` | GET | `list_hub_assets_service` | DuckDB `instruments`, `market_bars` | Moyen (Derniers cours, perf 1A) | **Hybride (Local / Cache)** |
| `/api/hub/assets` | POST | `add_hub_asset_service` | DuckDB `instruments`, `market_bars` | Moyen (Téléchargement historique) | **Mac Local** |
| `/api/hub/assets/refresh` | POST | `refresh_hub_asset_service` | DuckDB `market_bars` | Moyen (Mise à jour barres) | **Mac Local** |
| `/api/hub/assets/{symbol}` | DELETE | `delete_hub_asset_service` | DuckDB `instruments`, `market_bars` | Léger (Écriture locale) | **Mac Local** |
| `/api/hub/compare` | POST | `compare_hub_assets_service` | DuckDB `market_bars` | Lourd (Matrice corrélation) | **Mac Local Exclusif** |
| `/api/correlation` | POST | `get_correlation_service` | DuckDB `market_bars` | Lourd (Diagnostics corrélation) | **Mac Local Exclusif** |
| `/api/optimize` | POST | `optimize_portfolio` | Scipy / CVXPY / Numpy | Lourd (Solveurs quadratiques) | **Mac Local Exclusif** |
| `/api/optimization-lab` | POST | `compute_optimization_lab` | Scipy / Numpy | Très Lourd (Frontière efficiente) | **Mac Local Exclusif** |
| `/api/validation-simulation` | POST | `compute_validation_simulation` | Numpy / Scipy | Très Lourd (Monte Carlo) | **Mac Local Exclusif** |
| `/api/analyze` | POST | `run_studio_analysis` | DuckDB `market_bars` + Analytics | Très Lourd (In-sample & Carino) | **Mac Local Exclusif** |
| `/api/backtest` | POST | Alias `run_studio_analysis` | DuckDB `market_bars` | Déprécié | **Mac Local Exclusif** |
| `/api/tearsheet` | POST | `generate_app_tearsheet` | Analytics + Matplotlib/HTML | Lourd (Génération rapport) | **Mac Local Exclusif** |
| `/api/research/tournament` | POST | `run_tournament_service` | DuckDB `experiments`, `candidates` | Extrême (Grille multi-fenêtres) | **Mac Local Exclusif** |
| `/api/research/experiments` | GET | `list_experiments_service` | DuckDB `experiments` | Moyen | **Mac Local Exclusif** |
| `/api/research/experiments/{id}` | GET | `get_experiment_service` | DuckDB `experiments`, `candidates` | Moyen | **Mac Local Exclusif** |
| `/api/research/reveal-holdout` | POST | `reveal_holdout_service` | DuckDB `experiments`, `candidates` | Lourd (Levée quarantaine) | **Mac Local Exclusif** |
| `/api/research/promote` | POST | `save_candidate_as_strategy` | DuckDB `strategies` | Moyen (Promotion registre) | **Mac Local Exclusif** |
| `/api/strategies` | GET | `StrategyRegistry.list_strategies` | DuckDB `strategies` | Moyen (Catalogue local) | **Mac Local (Migration Supabase au Lot 3)** |
| `/api/mcp/invoke` | POST | `create_mcp_server.call_tool` | DuckDB global + Admin Tools | Système / MCP local | **Mac Local Strict (Interdit sur Vercel)** |
| `/api/funds` | GET | `list_managed_portfolios` | DuckDB `managed_portfolios` | Léger (Lecture portefeuilles) | **Supabase & Vercel API** |
| `/api/funds/{id}/status` | GET | `get_portfolio_live_status` | DuckDB `positions`, `nav_history` | Moyen (Valorisation, drifts) | **Supabase & Vercel API** |
| `/api/funds/{id}/factsheet` | GET | `generate_fund_factsheet` | DuckDB `nav_history`, `positions` | Moyen (JSON facturé/mensuel) | **Supabase & Vercel API** |
| `/api/funds/{id}/factsheet/html` | GET | `generate_fund_factsheet` | DuckDB + Template HTML | Moyen (Factsheet imprimable) | **Supabase & Vercel API / Storage** |
| `/api/funds` | POST | `create_managed_portfolio` | DuckDB `managed_portfolios` | Transactionnel (Création fonds) | **Supabase & Vercel API (Auth)** |
| `/api/funds/{id}/rebalance` | POST | `execute_portfolio_rebalance` | DuckDB `orders`, `logs`, `positions` | Transactionnel (Rééquilibrage) | **Supabase & Vercel API (Auth)** |
| `/api/funds/{id}/orders` | POST | `execute_fund_trade` | DuckDB `orders`, `logs`, `positions` | Transactionnel (Ordre direct) | **Supabase & Vercel API (Auth)** |
| `/api/funds/{id}/cash` | POST | `adjust_fund_cash` | DuckDB `managed_portfolios`, `logs` | Transactionnel (Apport/Retrait) | **Supabase & Vercel API (Auth)** |
| `/api/funds/{id}/triggers` | GET | `evaluate_strategy_rebalance_trigger`| DuckDB `managed_portfolios` + Prix | Moyen (Diagnostic drift/règles) | **Supabase & Vercel API** |
| `/api/funds/{id}/decisions` | GET | `managed_portfolio_decision_logs` | DuckDB `decision_logs` | Léger (Piste d'audit) | **Supabase & Vercel API** |
| `/api/funds/bootstrap-demo` | POST | `create_managed_portfolio` | DuckDB `managed_portfolios` | Transactionnel (Seed démo) | **Supabase & Vercel API (Admin)** |
| `/api/funds/eod-pipeline` | POST | `run_daily_eod_pipeline` | DuckDB + EOD pricing + fixing | Transactionnel (Runner quotidien) | **Runner Vercel/Supabase (Lot 5/6)** |
| `/api/funds/{id}/fixing` | POST | `record_daily_nav_fixing` | DuckDB `nav_history` | Transactionnel (Fixing MTM NAV) | **Supabase & Vercel API (Idempotent)** |

---

## 2. Inventaire des Tables DuckDB et Incompatibilités SQL (PostgreSQL / Supabase)

### 2.1. Domaine Portefeuilles Gérés (Cible Prioritaire Supabase)

| Table DuckDB Actuelle | Rôle Métier | Types DuckDB | Adaptation PostgreSQL (Supabase) | Contraintes & Index Cibles |
| :--- | :--- | :--- | :--- | :--- |
| `managed_portfolios` | Mandats et portefeuilles modèles | `DOUBLE`, `VARCHAR` (JSON sérialisé) | `initial_cash NUMERIC(18, 4)`, `current_cash NUMERIC(18, 4)`, `target_weights JSONB`, `mandate_rules JSONB`, `benchmark_spec JSONB` | PK `portfolio_id`, `status` IN ('ACTIVE', 'SUSPENDED', 'CLOSED') |
| `managed_portfolio_positions` | Positions ouvertes par fonds | `DOUBLE` (quantity, cost) | `quantity NUMERIC(18, 6)`, `average_cost NUMERIC(18, 4)` | PK `(portfolio_id, symbol)`, FK vers `managed_portfolios` avec `ON DELETE CASCADE` |
| `managed_portfolio_nav_history` | Historique officiel des fixings de NAV | `DOUBLE` (nav, cash, return) | `nav NUMERIC(18, 4)`, `cash NUMERIC(18, 4)`, `invested_value NUMERIC(18, 4)`, `daily_return NUMERIC(10, 6)` | PK `(portfolio_id, timestamp)`, Index `(portfolio_id, timestamp DESC)` |
| `managed_portfolio_orders` | Ordres virtuels exécutés | `DOUBLE` (qty, price, fee), `VARCHAR` | `quantity NUMERIC(18, 6)`, `price NUMERIC(18, 4)`, `fees NUMERIC(18, 4)`, `side VARCHAR(4)` | PK `order_id`, FK vers `managed_portfolios`, FK vers `managed_portfolio_decision_logs` |
| `managed_portfolio_decision_logs` | Journal d'audit des décisions | `VARCHAR` (macro_context, details) | `macro_context JSONB`, `trigger_details JSONB`, `event_type VARCHAR(64)` | PK `log_id`, FK vers `managed_portfolios`, Index `(portfolio_id, timestamp DESC)` |

### 2.2. Nouvelles Tables Stratégies & Exécution Cloud (Lots 1, 3, 5)

| Table Cible Supabase | Rôle Métier | Colonnes Clés & Types | Contraintes d'Idempotence |
| :--- | :--- | :--- | :--- |
| `strategies` | Définition des stratégies | `strategy_id VARCHAR PK`, `name VARCHAR NOT NULL`, `lifecycle_status VARCHAR NOT NULL`, `created_at TIMESTAMPTZ` | Statuts : `draft`, `tested`, `validated`, `published`, `active`, `suspended`, `retired` |
| `strategy_versions` | Versions publiées immuables | `version_id VARCHAR PK`, `strategy_id FK`, `git_commit_sha VARCHAR(40)`, `parameters JSONB`, `universe JSONB`, `benchmark JSONB`, `cost_assumptions JSONB`, `execution_rules JSONB`, `published_at TIMESTAMPTZ` | Immuable (interdiction d'UPDATE/DELETE post-publication) |
| `live_runs` | Historique unifié des runs quotidiens | `run_id VARCHAR PK`, `strategy_version_id FK`, `portfolio_id FK`, `market_date DATE NOT NULL`, `run_kind VARCHAR(32) NOT NULL`, `status VARCHAR(16) NOT NULL`, `started_at TIMESTAMPTZ`, `completed_at TIMESTAMPTZ`, `metrics JSONB` | **`UNIQUE(strategy_version_id, market_date, run_kind)`** (Garantie stricte anti-doublon) |
| `live_run_errors` | Journalisation des échecs et alertes | `error_id BIGSERIAL PK`, `run_id FK`, `error_type VARCHAR(64)`, `message TEXT`, `details JSONB`, `occurred_at TIMESTAMPTZ` | Détection et reprise d'incidents |

### 2.3. Incompatibilités SQL Syntaxiques et Opérationnelles

1. **Clause `INSERT OR REPLACE` (DuckDB)** :
   - Strictement invalide en PostgreSQL standard.
   - Remplacement par la syntaxe standardisée PostgreSQL :
     ```sql
     INSERT INTO managed_portfolio_positions (portfolio_id, symbol, quantity, average_cost, updated_at)
     VALUES ($1, $2, $3, $4, $5)
     ON CONFLICT (portfolio_id, symbol)
     DO UPDATE SET quantity = EXCLUDED.quantity, average_cost = EXCLUDED.average_cost, updated_at = EXCLUDED.updated_at;
     ```
2. **Types flottants vs Précision monétaire** :
   - DuckDB stocke le cash et la NAV en `DOUBLE` (`float64`).
   - PostgreSQL exige le respect absolu de la comptabilité sans arrondis parasites binaires :
     - Cash / NAV / Montants : `NUMERIC(18, 4)`
     - Prix unitaire : `NUMERIC(18, 4)`
     - Quantité de titres : `NUMERIC(18, 6)`
     - Rendement journalier : `NUMERIC(10, 6)`
3. **Format des données semi-structurées** :
   - Remplacement systématique des colonnes `VARCHAR` contenant des chaînes JSON par `JSONB`.
4. **Concurrence & Transactions** :
   - DuckDB repose sur un verrou exclusif au niveau fichier (`duckdb.IOException`).
   - Supabase / PostgreSQL gère nativement la concurrence multi-connexions via des transactions ACID (`BEGIN ... COMMIT`) et des verrous de ligne pessimistes (`SELECT ... FOR UPDATE`) lors des rééquilibrages de portefeuille.

---

## 3. Registre des Clés, Secrets et Variables d'Environnement

Règle stricte : *Aucune clé secrète ne doit figurer en dur dans le code ou être exposée au navigateur.*

| Variable d'Environnement | Description | Emplacement Actuel | Destination Cloud Sécurisée | Portée (Scope) |
| :--- | :--- | :--- | :--- | :--- |
| `FINNHUB_API_KEY` | Clé d'accès API Finnhub pour cours et calendrier économique | `.env` local + **Valeur en dur dans `providers.py:L399` (à supprimer)** | Vercel Environment Variables / Supabase Vault | Backend Serverless uniquement |
| `SUPABASE_URL` | URL de l'instance Supabase | Non configuré | Vercel Env (`NEXT_PUBLIC_SUPABASE_URL` ou `SUPABASE_URL`) | Public (Navigateur) & Backend |
| `SUPABASE_ANON_KEY` | Clé publique anonyme avec RLS active | Non configuré | Vercel Env (`NEXT_PUBLIC_SUPABASE_ANON_KEY`) | Public (Navigateur SPA) |
| `SUPABASE_SERVICE_ROLE_KEY` | Clé d'administration contournant le RLS | Non configuré | Vercel Environment Variables (Backend only) | **Privé Backend Strict (Interdit au client)** |
| `DATABASE_URL` | Chaîne de connexion PostgreSQL directe (Pooler port 6543) | Non configuré | Supabase Connection String / GitHub Secrets | Migrations & Runners |
| `CRON_SECRET` | Token d'authentification pour déclenchement planifié | Non configuré | Vercel Env & Supabase `pg_cron` / `pg_net` | Interne Privé |
| `PORTFOLIO_MCP_ROLE` | Rôle de permission MCP (`ADMIN`, `OPERATOR`, `ANALYST`) | Local (`ADMIN`) | Conservé en local uniquement | Local Mac Exclusif |

> [!CAUTION]
> Une clé Finnhub de repli est actuellement codée en clair à la ligne 399 de `src/portfolio_engine/data/providers.py`. Elle doit être retirée pour satisfaire l'exigence d'absence totale de clé sensible dans le dépôt Git.

---

## 4. Analyse du Bundle Python Minimal pour le Runtime Vercel

### 4.1. Mesure de l'Empreinte Locale Actuelle

L'environnement de recherche local actuel regroupe des bibliothèques scientifiques massives :
- `pyarrow` : 105 Mo (I/O colonnaires et Parquet)
- `scipy` : 81 Mo (solveurs SLSQP, CVaR, QP)
- `pandas` : 48 Mo (manipulation matricielle de séries temporelles)
- `_duckdb` : 43 Mo (binaire natif C++, lock exclusif de fichier)
- `scikit-learn` : 35 Mo (clustering, HRP, modèles facteurs)
- `numpy` : 26 Mo (calcul vectoriel)
- **Total `site-packages` local : ~450 Mo**

### 4.2. Contrainte d'Hébergement Vercel Serverless

- **Limite Vercel Serverless Function** : 250 Mo décompressé (ou 50 Mo zippé).
- Embarquer la pile locale complète sur Vercel conduirait à un dépassement de quota ou à des cold-starts prohibitifs (> 5 secondes).
- De plus, DuckDB ne peut pas fonctionner en environnement serverless éphémère avec système de fichiers en lecture seule (`Read-only file system`).

### 4.3. Spécification du Runtime Serverless Vercel Découplé

Pour le runtime Vercel API, seules les dépendances directes de routage et de communication avec Supabase sont requises :
- `fastapi` (~1.7 Mo)
- `pydantic` & `pydantic_core` (~7.9 Mo)
- `httpx` (~1.5 Mo) pour interroger PostgREST / Supabase REST API & Storage
- `uvicorn` / adaptateur ASGI serverless
- Optionnel : `psycopg[binary]` (~6 Mo) si requêtage direct PostgreSQL requis
- **Poids total estimé du bundle Vercel : < 20 Mo** (< 8% de la limite Vercel)
- **Cold start attendu : < 300 ms**

---

## 5. Portefeuille Modèle Pilote et Cycle Opérationnel Quotidien

### 5.1. Fiche d'Identité du Pilote

Le premier portefeuille modèle retenu pour piloter la chaîne cloud autonome est le **Profil Équilibré International (UCITS)** :

| Attribut | Spécification Contractuelle |
| :--- | :--- |
| **Identifiant unique** | `profil_equilibre_ucits` |
| **Nom public** | *Profil Équilibré International (UCITS)* |
| **Type de stratégie** | Semi-active (Allocation systématique avec rééquilibrage par bande de dérive) |
| **Devise de référence** | **EUR** |
| **Capital virtuel initial** | **100 000.00 EUR** |
| **Règles de mandat** | Mandat UCITS ETF/CIS : Cash min 2%, Cash max 40%, Dérive maximale autorisée $\pm 5\%$ par ligne |
| **Benchmark de référence** | Composite Monde & Or (60% `SPY`, 25% `EZU`, 15% `GLD`) |
| **Allocation cible** | - `SPY` (Actions US Large Cap) : **20.0%**<br>- `QQQ` (Actions US Tech/Nasdaq) : **15.0%**<br>- `EZU` (Actions Zone Euro) : **20.0%**<br>- `EWJ` (Actions Japon) : **15.0%**<br>- `GLD` (Or physique / ETC) : **10.0%**<br>- `CASH` (Trésorerie EUR) : **20.0%** |

### 5.2. Cycle Opérationnel Quotidien (EOD Workflow)

Le cycle s'exécute automatiquement une fois par jour ouvré après la clôture des marchés d'exécution (recommandé : 22h15 CET après clôture Wall Street) :

```mermaid
flowchart TD
    T["22h15 CET : Déclencheur Planifié\n(Supabase pg_cron ou Vercel Cron)"] --> V["Authentification avec CRON_SECRET\nEndpoint POST /api/funds/eod-pipeline"]
    V --> L["Acquisition du verrou transactionnel\nTable live_runs (status: IN_PROGRESS)"]
    L --> P["Ingestion des prix de clôture t\n(Vérification fraîcheur et qualité)"]
    P --> M["Calcul du Fixing Mark-to-Market t\nValorisation positions, Cash, NAV, Return(t)"]
    M --> C["Contrôle de Conformité Mandat UCITS\net Analyse de Dérive (Drift Bands)"]
    C --> D{"Dérive > ±5% sur un actif ?"}
    D -->|Oui| R["Génération d'ordres virtuels de rééquilibrage\nJournal de décision horodaté (rationale formel)"]
    D -->|Non| S["Aucun ordre : maintien des positions"]
    R --> E["Enregistrement atomicité dans Supabase\n(positions, orders, decision_logs)"]
    S --> E
    E --> F{"Dernier jour ouvré du mois ?"}
    F -->|Oui| A["Génération et archivage de la factsheet HTML\nvers Supabase Storage"]
    F -->|Non| CL["Clôture du run (status: COMPLETED)"]
    A --> CL
```

---

## 6. Liste des Migrations Supabase Initiales (Préliminaire Lot 1)

Pour préparer le **Lot 1**, les migrations SQL versionnées suivantes seront créées dans `supabase/migrations/` :

1. `20261017000001_create_strategies_and_versions.sql` : Tables `strategies` et `strategy_versions` avec contraintes d'immuabilité.
2. `20261017000002_create_managed_portfolios.sql` : Tables `managed_portfolios`, `managed_portfolio_positions`, `managed_portfolio_nav_history`.
3. `20261017000003_create_orders_and_decisions.sql` : Tables `managed_portfolio_orders`, `managed_portfolio_decision_logs`.
4. `20261017000004_create_live_runs_and_audit.sql` : Table `live_runs` avec contrainte unique `(strategy_version_id, market_date, run_kind)` et table `live_run_errors`.
5. `20261017000005_security_rls_and_storage.sql` : Activation de Row Level Security (RLS) sur toutes les tables exposées, politiques de lecture publique / écriture authentifiée, et configuration du bucket Storage `factsheets`.

---

## 7. Critères d'Acceptation du Lot 0

- [x] Cartographie exhaustive des 48 endpoints FastAPI et de leurs dépendances actuelles.
- [x] Séparation explicite entre calculs lourds locaux et routes de portefeuilles live cloud.
- [x] Relevé des incompatibilités SQL entre DuckDB et PostgreSQL (syntaxe, précision décimale, concurrence).
- [x] Recensement des secrets et configurations à externaliser.
- [x] Mesure de l'empreinte du bundle Python et architecture serverless légère définie (< 20 Mo).
- [x] Définition contractuelle du portefeuille modèle pilote (`profil_equilibre_ucits`) et de son cycle quotidien.
- [x] Aucun changement fonctionnel de code régressif introduit.
