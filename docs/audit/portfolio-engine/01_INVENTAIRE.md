# Inventaire de Portfolio Engine

**Situation au 18 novembre 2026.** La branche locale est `codex/test-three-passive-profiles`, HEAD `c1e8411b9d889ec738790327f5b9bf925c72e8dc`. Le périmètre inclut 19 fichiers suivis modifiés et 9 nouveaux fichiers préexistants, dont le convertisseur FactSet, son stockage, son script, les tests et deux documents. Un checkout du seul commit ne reproduit donc pas cet audit.

[Diagnostic et preuves](02_PROBLEMES.md) · [Architecture proposée](03_ARCHITECTURE_CIBLE.md) · [Plan de migration](04_PLAN_REFACTORING.md) · [Synthèse](05_SYNTHESE.md) · [Guide pour les prochains changements](06_GUIDE_EVOLUTION.md)

## Méthode et couverture

284 chemins suivis ou nouveaux non ignorés avant la rédaction (`git ls-files -co --exclude-standard`). L’index en fin de document les énumère tous. Analyse syntaxique des 214 sources Python, y compris les tests et exemples, de leurs déclarations, imports et appels. Dans le paquet, 115 modules Python et trois ressources web. Lecture ciblée des corps des fonctions sur les parcours ci-dessous, des routes et de leurs clients JS, des manifestes, workflows, migrations, conventions et tests associés. Les cartes d’imports mesurent le couplage déclaré. Les décorateurs, les routes et les invocations par nom ont été examinés séparément. L’inventaire structurel est exhaustif sur ce périmètre. La validation comportementale concerne les parcours et essais identifiés, sans prétendre vérifier individuellement chaque formule ni chaque vue.

L’empreinte SHA-256 de l’état analysé est `3fcd5273bc39ec743c1236bd2453d57327756ed7835deb219ec19b2721f521f1`. Elle porte sur la concaténation, par chemin trié en octets, de « chemin UTF-8, octet nul, digest SHA-256 binaire du contenu ». Les six rapports sont postérieurs à cette empreinte. Le script de recherche ignoré décrit ci-dessous est hors empreinte.

| Éléments locaux exclus de l’index | Rôle et traitement |
|---|---|
| `data/` (~199 Mio selon du), dont bases principale, secondaire, pilote ALFRED, sauvegarde et WAL | Données privées et de recherche. Noms et organisation inventoriés. Aucune base personnelle ouverte. Le contenu actuel, sa couverture et ses résultats restent hors vérification. |
| `data/research/`, `data/exports/` | Exports FactSet bruts, CSV normalisés et manifeste, résultats de profils, JSONL compressé. Exception importante, le code ignoré `data/research/factset_strategy_comparison_2026-11-16/run_comparison.py` lit les CSV, reconstruit réserves et frais, appelle `build_state_signals` puis `run_backtest`, écrit des NAV et empreintes. Examiné statiquement, sans exécution. Ce code participe à la reproductibilité. |
| `.venv/`, caches Ruff, mypy, pytest, bytecode, `.git/` | Dépendances installées, résultats intermédiaires et historique. Les exécutables existants servent aux contrôles. |
| `.env`, `.vercel/`, `supabase/.temp/` | Secrets et état d’outillage local. Variables identifiées par les lecteurs dans le code, valeurs non consultées. |
| `tmp/pdfs/`, `examples/tearsheet_60_40.html` | Rendus et sorties générés. En revanche les deux arbres web de production sont versionnés, examinés et différents. |

## Points d’entrée et surfaces

| Entrée | Parcours effectif |
|---|---|
| `uv run python -m portfolio_engine.app.cli` ou `uv run portfolio-engine studio` | Uvicorn → `app.api:app` → ressources de `app/static/`. Écoute locale par défaut. Le lanceur AppleScript dépend de chemins absolus propres au Mac. |
| `portfolio-engine live fix` et `live run-daily` | CLI → DataStore → fixing dans `portfolio.managed` ou pipeline EOD dans `portfolio.runner`. Cotations, frais, change, contrôles du mandat, logs et éventuellement factsheets. Ce sont des opérations sur l’état du portefeuille. |
| `portfolio-mcp` et `portfolio-engine mcp` | `mcp.cli` ou CLI générale → `create_mcp_server`. 81 fonctions décorées par `@tool()` dans le fichier actuel. Accès direct au store, ou HTTP → `/api/mcp/invoke` pour utiliser le processus qui détient le verrou DuckDB. Le lanceur dédié propose aussi le transport HTTP. |
| Vercel `api/index.py`, `vercel.json`, `public/` | Réécriture du chemin → `app.light_api` → stockage PostgreSQL en production, macro légère, tâches de fixing et vérification des runs manquants. Les routes de recherche lourde ont des réponses d’indisponibilité explicites. 63 handlers HTTP décorés dans l’API locale et 58 dans l’API légère (un handler cron accepte deux verbes). Inventaire statique, distinct d’un relevé du déploiement. |
| FactSet | `python -m portfolio_engine.data.factset` normalise trois classeurs, `factset_store.import_snapshot` vérifie et importe, `scripts/backtest_factset.py` exécute un buy-and-hold en lecture seule sur un snapshot. Studio et MCP passent aussi par `load_factset_universe`. |
| Rapports et exports | `reporting.tearsheet` assemble puis `reporting.formats` sérialise JSON, Markdown, HTML. `reporting.factsheet` sert les fonds paper. `scripts/export_ai_dataset.py` fusionne par clé des tables sélectionnées de deux bases en JSONL gzip. Les rapports de notification peuvent lire données de marché et calendrier pendant leur génération. |

## Flux financiers et propriétaires

| Parcours | Appels, conventions et consommateurs |
|---|---|
| Prix Yahoo en Studio | `run_studio_analysis → load_aligned_market_and_total_return_prices → data.loaders` télécharge Close et série ajustée séparément, intersecte les dates. Le portefeuille fixe ou optimisé produit des cibles puis `run_backtest`. Le mode par défaut évalue sur la fenêtre d’estimation. En mode OOS le service borne l’optimisation avec une fin exclusive et démarre l’évaluation à la dernière observation d’apprentissage. Benchmark et coûts sont paramétrés distinctement. |
| Prix pour MCP | `run_strategy_backtest → DataStore.get_aligned_prices → ensure_market_data → YahooProvider` puis barres, distributions, splits, reconstruction `compute_total_return_series` et intersection des calendriers. Traitement des splits Yahoo spécifique à leur base de prix. Avec FactSet, prix proxy et niveau brut de rendement total sont deux colonnes distinctes, volumes et week-ends sont traités explicitement. |
| Séries macro | `ensure_macro_series` choisit Cboe, BCE, Shiller ou FRED → `MacroPoint` → `macro_series` (série, observation, publication). `get_macro_series(as_of, provider)` sélectionne la dernière révision disponible pour chaque observation. ALFRED passe par `import_alfred_vintages`, snapshots explicites, disponibilité le lendemain UTC. `attribution.macro_regimes` reconstruit le snapshot **avant** les variations, exige les séries qualifiées, peut ne classer aucune date. |
| Moniteurs | `app.api → app.services → analytics.{regional_equity,commodity_monitor,fixed_income_monitor}`. Le régional assemble sept piliers, les matières premières exploitent notamment prix relatifs, CPI et positions CFTC, l’obligataire suit courbes, crédit et variations en pb. Dataclasses de résultats → DTO Pydantic → JS. Les caches TTL de réponse s’ajoutent aux séries persistées. Les conventions temporelles varient selon le moniteur. |
| Optimisation et stratégies | `estimation.black_litterman`, `risk.covariance` et `optimization.weights` traitent les estimations et solveurs. La stratégie déclarative Pydantic est validée puis compilée en `OptimizationStrategy` ou `SystematicStrategy`. Signaux, régime et ciblage de volatilité transforment les poids. La publication d’une version et l’enregistrement du catalogue de stratégies ont leurs propres responsabilités. |
| Exécution et comptabilité | `Allocation` datée → `run_backtest → orders_for_target → execute_orders` → fills, portefeuille, NAV. Prix de la prochaine observation, délai calendaire pour financement, frais et slippage, ajustement séparé des quantités pour le rendement total. `capital/` fournit apports, entrée progressive, politique tactique, TWR et XIRR. |
| Validation et recherche | Splits chronologiques, simulations et stress → recherche par candidats → métriques → Pareto validation (apprentissage si validation absente) → registre → révélation explicite du holdout. Les modules World ont leurs propres variables d’état et fréquences, puis repassent par le moteur. Le proxy x2 compose quotidiennement après financement et frais. Le rapport World V1 signale que son holdout 2024–2026 a déjà été consulté. |
| Risque et attribution | `analytics.returns` est partagé par le risque, les stratégies et le reporting. `factors/` ajuste modèles et décomposition du risque, `attribution/brinson.py` attribue et lie les contributions sur plusieurs périodes. Une statistique, un signal et une observation de notification ont trois usages distincts. |
| Portefeuilles gérés | API/MCP/CLI → `managed` (ordre manuel, cash, rebalancement, statut) ou `runner.execute_live_eod_run` (exécution planifiée et transaction). `PortfolioStorage` abstrait DuckDB/Postgres. Le runner EOD utilise les poids cibles du fonds. Une stratégie compilée de backtest ne devient pas automatiquement une stratégie paper. |
| Surveillance | `notifications.dispatcher` collecte des `IndicatorObservation`, `rules_engine` évalue des seuils, `storage` conserve règles, événements et livraisons. Les générateurs de briefing/récapitulatif et le fournisseur d’e-mail ont des effets et des besoins distincts. `reporting.monitoring` mesure aussi dérive et limites pour l’analyse. |

## Quatre indicateurs suivis jusqu’à leur destination

| Indicateur | Entrées et calcul | Historique, stratégie et affichage actuels |
|---|---|---|
| RSI Wilder 14 du World | `MsciProvider`, symbole `MSCI:990100:NETR`, niveaux Net Total Return USD → `calculate_price_indicators → _wilder_rsi`, sortie `rsi_14d`, points sur 100. | `calculate_market_feature_values → _to_records`, disponibilité conventionnelle 23 h 59 UTC → `market_feature_values`. En parallèle, le service Marchés rappelle le calcul et décrit label, unité, zone RSI. `GET /api/market-indicators → renderMarketIndicators`. Aucun appel du moteur à ce RSI stocké trouvé. |
| Ratio VIX/VIX3M | Cboe → deux clôtures exprimées en points de volatilité → division de niveaux à date commune dans `calculate_vix_curve_indicators`. Zéro au dénominateur → donnée manquante. L’implémentation fait également dépendre l’alignement du VIX9D. | La matérialisation redemande les trois disponibilités. Le service construit la ligne et sa section, le JS affiche le ratio. Le panneau as-of existe pour un consommateur historique. Les stratégies déclaratives actuelles évaluent leurs signaux sur leurs prix. |
| Variation €STR sur cinq observations | `EcbProvider` date la publication suivant le calendrier BCE. `calculate_bce_market_indicators → _basis_point_change` calcule (niveau courant − niveau décalé de cinq observations) × 100 en pb. | Même clé `estr_change_5d_bps` dans le stockage long et dans la boucle de présentation du service. Le taux au jour de décision, son changement historique et sa date de publication sont trois données différentes. L’essai de révision du diagnostic illustre la conséquence. |
| ATR/ADX OHLC | `calculate_adjusted_ohlc_indicators` valide les colonnes OHLC ajustées et calcule les indicateurs Wilder. Tests dédiés dans `test_ohlc_indicators.py`. | Le World fourni par MSCI ne contient que la clôture. Le groupe OHLC du Studio a un motif d’indisponibilité. La matérialisation ne produit pas ces colonnes. Le module est une capacité testée, pas un fichier à supprimer parce qu’un écran n’a pas d’entrées qualifiées. |

Les clés stockées sont aussi consultables via l’outil MCP `get_market_feature_history`, qui interroge directement le store et peut demander une matérialisation. Le script d’export JSONL inclut les valeurs de la table avec leurs dates et leur version. Ces consommateurs existent même lorsqu’une stratégie ne lit pas le panneau.

Le fichier CSV de référence sous `docs/indicators/reference_2026-11-07/` énumère aussi des candidats et des qualifications envisagées. Il ne pilote pas le calcul. La recherche World appelle `calculate_world_state_features` directement. La recherche d’appels à `load_market_feature_panel` trouve sa définition, sa réexportation et le test dédié, sans consommateur de stratégie dans le paquet.

## Dépendances, configuration et automatisation

- Les imports absolus internes directs au niveau module ne forment aucun cycle dans le graphe AST mesuré. En ajoutant imports locaux, conditionnels et de typage, une composante fortement connexe regroupe `data.fx`, `portfolio.managed`, `portfolio.storage` et `strategies.publication`. Cela signale une dépendance de conception. L’analyse ne simule pas les imports implicites des paquets ni les chargements dynamiques. Aucun échec d’import circulaire observé. `analytics.returns` et `data.store` ont chacun 21 modules importateurs directs, tous emplacements confondus. Le premier offre des calculs purs, le second ouvre aussi la persistance et l’ingestion.
- Python ≥3.12, Hatchling, `uv.lock`. NumPy/pandas/SciPy pour le calcul, DuckDB pour le local, yfinance et HTTP pour l’acquisition. FastAPI/Pydantic/Uvicorn pour le Studio, SDK MCP pour les outils, psycopg pour PostgreSQL. scikit-learn est une référence de test pour Ledoit-Wolf. Les usages directs de xlrd et pyarrow ne ressortent pas dans le code Python. Shiller utilise `pd.read_html`, l’export Parquet du store utilise DuckDB. Vérifier les besoins indirects avant tout retrait. La conversion XLSX optionnelle utilise openpyxl via la commande documentée `uv run --with openpyxl`. Il est absent du venv examiné. Aucun changement d’installation.
- `requirements.txt` décrit le runtime cloud réduit, séparé de la résolution locale. `pyproject.toml` configure Ruff, mypy strict, pytest, packaging et publication. Aucune chaîne TypeScript trouvée. Le navigateur exécute du JavaScript sans compilation applicative.
- Local/MCP lisent `PORTFOLIO_ENGINE_DB`, `PORTFOLIO_ENGINE_API_URL`, `PORTFOLIO_MCP_ROLE`. Publication lit `GIT_COMMIT_SHA`. Fournisseurs et envois lisent `FINNHUB_API_KEY`, `RESEND_API_KEY` et le paramètre d’expéditeur. L’API légère lit URL Postgres/Supabase, environnement Vercel, origines CORS, secret cron, paramètres d’authentification Supabase et mode développement. Les valeurs financières sont aussi dans les DTO, dataclasses et configurations de tournoi.
- GitHub Actions CI enchaîne installation verrouillée, Ruff format, Ruff lint, mypy puis pytest sur Ubuntu/Python 3.12. Le workflow release s’exécute sur main ou à la demande. Dependabot suit Actions et pip. Les migrations SQL initialisent tables, politiques, portefeuilles de démo, barres et notifications. Les deux tâches planifiées Vercel ont des endpoints distincts. Aucune opération cloud pendant cet audit.
- Documentation normative à garder près des tests concernés : `FINANCIAL_CONVENTIONS.md`, `STRATEGY_SCHEMA.md`, `docs/DATA_PROVIDERS.md`, guide FactSet. Les historiques, propositions cloud et rapports de recherche décrivent des états datés. La carte AGENTS et les listes MCP sont des guides humains, leur couverture doit être contrôlée sur la version locale.

## Vérification

Dans une copie temporaire des 284 chemins, sans données ni fichier d’environnement, avec le venv existant, `PYTHONPATH=src`, DuckDB mémoire et connexions IP sortantes bloquées par sandbox macOS. Python 3.12.9, pytest 8.4.2, Ruff 0.16.10, mypy 1.20.2, pandas 2.3.3 et DuckDB 1.5.6.

| Contrôle exécuté | Résultat observé |
|---|---|
| `pytest -q tests/test_market_features.py tests/test_factset_integration.py tests/test_backtest.py tests/test_signals.py` | 24 réussis. |
| `pytest -q` | 628 réussis, 12 échoués, 2 erreurs de préparation, 63 avertissements. Les tests ciblés sont inclus dans cette suite. Détail des familles dans le diagnostic. |
| `ruff format --check .` | 94 fichiers à reformater sur la copie, dont des blocs Python en Markdown. |
| `ruff check . --output-format concise` | 2 016 diagnostics. |
| `mypy` | 306 erreurs dans 53 fichiers, 211 fichiers contrôlés par la configuration. |
| JavaScript et runtime léger | Les deux bundles passent `node --check`. Un essai Node avec DOM/fetch simulés confirme la collision des modales de rééquilibrage. L’import de `app.light_api` réussit en rendant inaccessibles NumPy, pandas, SciPy, DuckDB, pyarrow, sklearn, yfinance et MCP dans le processus ; il s’agit d’un test d’import, pas d’une installation serverless. |
| Expériences déterministes hors dépôt | Révision €STR, entrée VVIX tardive, dates de décision inversées, SMA longue, erreur d’écriture sur ordre paper, prix historique sur adaptateur Postgres simulé, poids fixes hors bornes et lancement/révélation d’un tournoi par les services Studio. Valeurs et méthodes dans le diagnostic. |

Ni déploiement, ni essai contre PostgreSQL réel, ni authentification externe, ni session visuelle navigateur, ni mesure de couverture de lignes. Les coûts de maintenance et de contexte sont évalués via les dépendances observées. Aucun gain chiffré projeté.

## Index exhaustif de la copie de travail

Chaque lien désigne le fichier examiné. Les intitulés anglais reprennent les docstrings ou titres du dépôt. Les symboles sont des points d’entrée pour la lecture. Pour les tests, les imports sont une sélection et le compte porte sur les fonctions déclarées avant paramétrage.


### .agents

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [.agents/rules/agent_performance.md](../../../.agents/rules/agent_performance.md) | Agent Performance & Development Guidelines |

### .github

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [.github/CODEOWNERS](../../../.github/CODEOWNERS) | Configuration du dépôt |
| [.github/ISSUE_TEMPLATE/bug_report.yml](../../../.github/ISSUE_TEMPLATE/bug_report.yml) | Règles GitHub, CI ou modèles de contribution |
| [.github/ISSUE_TEMPLATE/config.yml](../../../.github/ISSUE_TEMPLATE/config.yml) | Règles GitHub, CI ou modèles de contribution |
| [.github/ISSUE_TEMPLATE/feature_request.yml](../../../.github/ISSUE_TEMPLATE/feature_request.yml) | Règles GitHub, CI ou modèles de contribution |
| [.github/dependabot.yml](../../../.github/dependabot.yml) | Règles GitHub, CI ou modèles de contribution |
| [.github/pull_request_template.md](../../../.github/pull_request_template.md) | Summary |
| [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) | Règles GitHub, CI ou modèles de contribution |
| [.github/workflows/release.yml](../../../.github/workflows/release.yml) | Règles GitHub, CI ou modèles de contribution |

### Racine

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [.gitignore](../../../.gitignore) | Exclusions Git |
| [.vercelignore](../../../.vercelignore) | Exclusions du paquet cloud |
| [AGENTS.md](../../../AGENTS.md) | AGENTS.md |
| [CHANGELOG.md](../../../CHANGELOG.md) | CHANGELOG |
| [CONTRIBUTING.md](../../../CONTRIBUTING.md) | Contributing to Portfolio Engine |
| [FINANCIAL_CONVENTIONS.md](../../../FINANCIAL_CONVENTIONS.md) | Financial Conventions |
| [LICENSE](../../../LICENSE) | Licence MIT |
| [MCP.md](../../../MCP.md) | Portfolio Engine Model Context Protocol (MCP) |
| [MCP_TOOLS.md](../../../MCP_TOOLS.md) | Portfolio Engine MCP Tools Reference |
| [PROJECT.md](../../../PROJECT.md) | Portfolio Research Engine |
| [README.md](../../../README.md) | Portfolio Research Engine |
| [ROADMAP.md](../../../ROADMAP.md) | Development Roadmap |
| [SECURITY.md](../../../SECURITY.md) | Security policy |
| [STRATEGY_SCHEMA.md](../../../STRATEGY_SCHEMA.md) | Declarative Strategy Specification Schema |
| [pyproject.toml](../../../pyproject.toml) | Configuration déclarative |
| [requirements.txt](../../../requirements.txt) | Dépendances du runtime léger |
| [uv.lock](../../../uv.lock) | Résolution des dépendances |
| [vercel.json](../../../vercel.json) | Configuration de routage et des tâches planifiées |

### api

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [api/index.py](../../../api/index.py) | Vercel Serverless Function entrypoint for Portfolio Engine Cloud API. `VercelPathFixMiddleware` |

### docs

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [docs/DATA_PROVIDERS.md](../../../docs/DATA_PROVIDERS.md) | Architecture des Fournisseurs de Données (Data Providers) |
| [docs/ETF_LOOKTHROUGH_PROVIDER_BENCHMARK.md](../../../docs/ETF_LOOKTHROUGH_PROVIDER_BENCHMARK.md) | Benchmark des sources de transparisation ETF |
| [docs/FACTSET_HISTORY_IMPORT.md](../../../docs/FACTSET_HISTORY_IMPORT.md) | Données FactSet : import de recherche |
| [docs/LEVERAGED_WORLD_PROXY.md](../../../docs/LEVERAGED_WORLD_PROXY.md) | Proxy MSCI World x2 quotidien |
| [docs/LIVE_OPERATIONS_ORACLE_PLAN.md](../../../docs/LIVE_OPERATIONS_ORACLE_PLAN.md) | Plan d'exploitation live sur Oracle Always Free |
| [docs/MIGRATION_AUDIT_LOT0.md](../../../docs/MIGRATION_AUDIT_LOT0.md) | Audit Exécutable et Contrat de Migration (Lot 0) |
| [docs/RAPPORT_3_PROFILS_MCP_2026-11-15.md](../../../docs/RAPPORT_3_PROFILS_MCP_2026-11-15.md) | Trois profils passifs — essai MCP du 15 novembre 2026 |
| [docs/RAPPORT_BACKTEST_WORLD_DYNAMIQUE_V1.md](../../../docs/RAPPORT_BACKTEST_WORLD_DYNAMIQUE_V1.md) | Backtest dynamique World x1/x2 — V1 |
| [docs/REGIONAL_EQUITY_MONITOR.md](../../../docs/REGIONAL_EQUITY_MONITOR.md) | Moniteur Multi-Régional d'Actions (Equity Market Monitor) |
| [docs/RUNBOOK_CRON_RECOVERY.md](../../../docs/RUNBOOK_CRON_RECOVERY.md) | Runbook d'Ordonnancement, Surveillance et Reprise (Lot 6) |
| [docs/STRATEGIE_AGRESSIVE_ETF.md](../../../docs/STRATEGIE_AGRESSIVE_ETF.md) | Stratégie agressive ETF — cadrage projet |
| [docs/VERCEL_SUPABASE_MIGRATION_PLAN.md](../../../docs/VERCEL_SUPABASE_MIGRATION_PLAN.md) | Plan de migration : Vercel, Supabase et moteur quantitatif local |
| [docs/WORLD_X1_X2_BENCHMARKS.md](../../../docs/WORLD_X1_X2_BENCHMARKS.md) | Benchmarks USD — MSCI World x1 / x2 / T-Bills 3 mois |
| [docs/archive/AUDIT_REPORT_PRE_PHASE_7.md](../../../docs/archive/AUDIT_REPORT_PRE_PHASE_7.md) | Pre-Phase-7 Audit Report — Remediation Rerun |
| [docs/indicators/BCE_MARCHE_P1.md](../../../docs/indicators/BCE_MARCHE_P1.md) | Contrat BCE — indicateurs de marché P1 |
| [docs/indicators/CBOE_VOLATILITE_P1.md](../../../docs/indicators/CBOE_VOLATILITE_P1.md) | Contrat Cboe — volatilité implicite P1 |
| [docs/indicators/ETAT_DES_LIEUX_MACRO.md](../../../docs/indicators/ETAT_DES_LIEUX_MACRO.md) | État des lieux — indicateurs macro existants |
| [docs/indicators/OHLC_AJUSTE_P1.md](../../../docs/indicators/OHLC_AJUSTE_P1.md) | Contrat OHLC ajusté — ADX et ATR P1 |
| [docs/indicators/PRIX_USD_P0.md](../../../docs/indicators/PRIX_USD_P0.md) | Contrat de prix — indicateurs P0 en USD |
| [docs/indicators/PRIX_USD_P1.md](../../../docs/indicators/PRIX_USD_P1.md) | Contrat prix — indicateurs locaux P1 en USD |
| [docs/indicators/README.md](../../../docs/indicators/README.md) | Indicateurs — handoff compact pour agents |
| [docs/indicators/SOURCES_ET_QUALITE_MACRO.md](../../../docs/indicators/SOURCES_ET_QUALITE_MACRO.md) | Sources, qualité et consommateurs — macro locale |
| [docs/indicators/ZONES_MARCHE.md](../../../docs/indicators/ZONES_MARCHE.md) | Contrat — zones descriptives de marché |
| [docs/indicators/reference_2026-11-07/01_INDICATEURS_SPECIFICATIONS.md](../../../docs/indicators/reference_2026-11-07/01_INDICATEURS_SPECIFICATIONS.md) | Catalogue technique des indicateurs — conventions et calculs |
| [docs/indicators/reference_2026-11-07/02_SOURCES_ET_UNIVERS.md](../../../docs/indicators/reference_2026-11-07/02_SOURCES_ET_UNIVERS.md) | Fournisseurs gratuits, séries à rechercher et univers d'ETF |
| [docs/indicators/reference_2026-11-07/03_INDICATEURS_DIFFERES.md](../../../docs/indicators/reference_2026-11-07/03_INDICATEURS_DIFFERES.md) | Registre de données différées : documenter, ne pas intégrer aux signaux |
| [docs/indicators/reference_2026-11-07/04_TESTS_ET_LIVRABLES.md](../../../docs/indicators/reference_2026-11-07/04_TESTS_ET_LIVRABLES.md) | Critères d'acceptation, plans de test et livrables attendus de Codex |
| [docs/indicators/reference_2026-11-07/README.md](../../../docs/indicators/reference_2026-11-07/README.md) | Référence importée — registre des indicateurs ETF (2026-11-07) |
| [docs/indicators/reference_2026-11-07/indicators_registry.csv](../../../docs/indicators/reference_2026-11-07/indicators_registry.csv) | Spécification documentaire des indicateurs |
| [docs/ui-ux-phase-0-product-contract.md](../../../docs/ui-ux-phase-0-product-contract.md) | Phase 0 — Contrat produit du Portfolio Studio |

### examples

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [examples/_audit_utils.py](../../../examples/_audit_utils.py) | Shared reporting utilities for the executable audit examples. `print_performance`, `reference_performance`, `print_data_assumptions` |
| [examples/black_litterman.py](../../../examples/black_litterman.py) | Run a small, manually verifiable Black-Litterman estimation example. `main` |
| [examples/buy_and_hold.py](../../../examples/buy_and_hold.py) | Audit a SPY buy-and-hold portfolio against direct price normalization. `main` |
| [examples/compare_optimizers.py](../../../examples/compare_optimizers.py) | Compare the currently implemented optimizers on a fixed out-of-sample period. `main`, `fixed_weight_nav` |
| [examples/factor_models_and_attribution.py](../../../examples/factor_models_and_attribution.py) | Demonstration of Phase 8: Factor Models and Brinson Attribution. `main` |
| [examples/portfolio_60_40.py](../../../examples/portfolio_60_40.py) | Audit a 60% SPY / 40% TLT portfolio with annual rebalancing. `main`, `validate_execution`, `annual_signals` |
| [examples/portfolio_reporting_and_monitoring.py](../../../examples/portfolio_reporting_and_monitoring.py) | Demonstration of Phase 9: Portfolio Reporting & Health Monitoring. `main` |
| [examples/spy_summary.py](../../../examples/spy_summary.py) | Download SPY adjusted prices and print the currently available metrics. `main` |
| [examples/stress_and_simulation.py](../../../examples/stress_and_simulation.py) | Demonstration of Phase 7: Stress Testing, Simulation, and Cost Sensitivity. `main` |

### public

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [public/css/app.css](../../../public/css/app.css) | Présentation, composants et états responsifs |
| [public/index.html](../../../public/index.html) | Structure des vues Studio |
| [public/js/app.js](../../../public/js/app.js) | Navigation, appels API et rendu navigateur |

### scripts

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [scripts/backtest_factset.py](../../../scripts/backtest_factset.py) | Run a single-series FactSet buy-and-hold research backtest. `main` |
| [scripts/export_ai_dataset.py](../../../scripts/export_ai_dataset.py) | Export public research data from Portfolio Engine as one AI-friendly JSONL.gz. `export_ai_dataset`, `_secondary_query`, `main` |
| [scripts/portfolio_engine_launcher.applescript](../../../scripts/portfolio_engine_launcher.applescript) | Lancement / arrêt du Studio sur macOS |

### src

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [src/portfolio_engine/__init__.py](../../../src/portfolio_engine/__init__.py) | Portfolio Research Engine package.  |
| [src/portfolio_engine/cli.py](../../../src/portfolio_engine/cli.py) | Unified Command-Line Interface (CLI) for Portfolio Engine. `build_parser`, `_cmd_live_run_daily`, `_cmd_live_fix` |

### src/portfolio_engine/analytics

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [src/portfolio_engine/analytics/__init__.py](../../../src/portfolio_engine/analytics/__init__.py) | Financial returns, risk-adjusted performance, and regional equity analytics.  |
| [src/portfolio_engine/analytics/bce_market_indicators.py](../../../src/portfolio_engine/analytics/bce_market_indicators.py) | Point-in-time local indicators derived from qualified BCE series. `calculate_bce_market_indicators`, `_validate_nonempty`, `_basis_point_change` |
| [src/portfolio_engine/analytics/commodity_monitor.py](../../../src/portfolio_engine/analytics/commodity_monitor.py) | Commodity Market Monitor and Multi-Pillar Quantitative Analytics. `compute_commodity_profile`, `compute_relative_ratios`, `compute_commodity_market_monitor` |
| [src/portfolio_engine/analytics/fixed_income_monitor.py](../../../src/portfolio_engine/analytics/fixed_income_monitor.py) | Fixed Income, Credit and Inflation Monitor. `compute_fixed_income_monitor`, `expanding_zscore`, `_get_change_bps` |
| [src/portfolio_engine/analytics/market_feature_store.py](../../../src/portfolio_engine/analytics/market_feature_store.py) | Materialization and point-in-time retrieval helpers for market features. `load_market_feature_panel`, `materialize_market_features`, `_macro_series` |
| [src/portfolio_engine/analytics/market_features.py](../../../src/portfolio_engine/analytics/market_features.py) | Point-in-time historical features used by the market monitor and research. `calculate_market_feature_values`, `_unit_for_feature`, `_to_records` |
| [src/portfolio_engine/analytics/market_zones.py](../../../src/portfolio_engine/analytics/market_zones.py) | Descriptive, non-actionable ranges for the market monitor. `classify_market_zone`, `MarketZone`, `_rule_key` |
| [src/portfolio_engine/analytics/ohlc_indicators.py](../../../src/portfolio_engine/analytics/ohlc_indicators.py) | Indicators requiring OHLC bars coherent with a total-return close. `calculate_adjusted_ohlc_indicators`, `_wilder_average`, `_validate_ohlc` |
| [src/portfolio_engine/analytics/price_indicators.py](../../../src/portfolio_engine/analytics/price_indicators.py) | Point-in-time local indicators derived from qualified price levels. `calculate_price_indicators`, `_add_p1_indicators`, `_wilder_rsi` |
| [src/portfolio_engine/analytics/regional_equity.py](../../../src/portfolio_engine/analytics/regional_equity.py) | Regional Equity Market Monitor and relative valuation analytics. `build_regional_equity_profile`, `compute_regional_equity_monitor`, `compute_relative_spreads` |
| [src/portfolio_engine/analytics/returns.py](../../../src/portfolio_engine/analytics/returns.py) | Canonical return calculations for supplied timestamped price levels. `cagr`, `cumulative_returns`, `annualized_arithmetic_return` |
| [src/portfolio_engine/analytics/vix_indicators.py](../../../src/portfolio_engine/analytics/vix_indicators.py) | Point-in-time derivatives of the Cboe VIX closing series. `calculate_vix_indicators`, `calculate_vix_curve_indicators`, `_validate_nonempty` |

### src/portfolio_engine/app

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [src/portfolio_engine/app/__init__.py](../../../src/portfolio_engine/app/__init__.py) | Portfolio Engine Web Application and Studio.  |
| [src/portfolio_engine/app/api.py](../../../src/portfolio_engine/app/api.py) | FastAPI application for Portfolio Engine Studio. `api_get_managed_fund_status`, `api_rebalance_managed_fund`, `api_execute_fund_trade` |
| [src/portfolio_engine/app/assets_data.py](../../../src/portfolio_engine/app/assets_data.py) | Static assets and preset portfolios database for Portfolio Engine. `_get_asset_name` |
| [src/portfolio_engine/app/cli.py](../../../src/portfolio_engine/app/cli.py) | CLI entrypoint to launch the Portfolio Engine Studio application. `main` |
| [src/portfolio_engine/app/light_api.py](../../../src/portfolio_engine/app/light_api.py) | Lightweight FastAPI application for Vercel Serverless and Cloud Live Operations. `api_cron_daily_runner`, `api_macro_regimes`, `api_yield_curve_history` |
| [src/portfolio_engine/app/light_macro.py](../../../src/portfolio_engine/app/light_macro.py) | Lightweight FRED-backed macro helpers for the Vercel runtime. `simple_indicator`, `fetch_fred_series`, `period_points` |
| [src/portfolio_engine/app/schemas.py](../../../src/portfolio_engine/app/schemas.py) | Pydantic schemas for the Portfolio Engine Application API. `AssetUniverseRequest`, `BacktestRequest`, `ValidationSimulationRequest` |
| [src/portfolio_engine/app/services.py](../../../src/portfolio_engine/app/services.py) | Service layer integrating Portfolio Engine modules for the application. `get_market_indicators_service`, `run_studio_analysis`, `compute_macro_regimes` |
| [src/portfolio_engine/app/static/css/app.css](../../../src/portfolio_engine/app/static/css/app.css) | Présentation, composants et états responsifs |
| [src/portfolio_engine/app/static/index.html](../../../src/portfolio_engine/app/static/index.html) | Structure des vues Studio |
| [src/portfolio_engine/app/static/js/app.js](../../../src/portfolio_engine/app/static/js/app.js) | Navigation, appels API et rendu navigateur |

### src/portfolio_engine/attribution

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [src/portfolio_engine/attribution/__init__.py](../../../src/portfolio_engine/attribution/__init__.py) | Performance and risk attribution engine (Brinson-Fachler, BHB, Macro Regimes).  |
| [src/portfolio_engine/attribution/brinson.py](../../../src/portfolio_engine/attribution/brinson.py) | Brinson-Fachler, Brinson-Hood-Beebower, and multi-period attribution. `multi_period_brinson_attribution`, `_compute_brinson`, `brinson_fachler_attribution` |
| [src/portfolio_engine/attribution/macro_regimes.py](../../../src/portfolio_engine/attribution/macro_regimes.py) | Point-in-Time Macroeconomic Regime Classification and Portfolio Attribution Engine. `classify_historical_macro_regimes`, `compute_macro_regime_attribution`, `MacroRegimePerformanceItem` |

### src/portfolio_engine/backtest

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [src/portfolio_engine/backtest/__init__.py](../../../src/portfolio_engine/backtest/__init__.py) | Deterministic backtesting engine, execution models, and order generation.  |
| [src/portfolio_engine/backtest/engine.py](../../../src/portfolio_engine/backtest/engine.py) | Deterministic, next-observation execution backtesting. `run_backtest`, `_adapt_signal`, `_validate_prices` |
| [src/portfolio_engine/backtest/execution.py](../../../src/portfolio_engine/backtest/execution.py) | Market-order execution, transaction costs, slippage, and financing. `execute_orders`, `ExecutionConfig`, `apply_financing` |
| [src/portfolio_engine/backtest/orders.py](../../../src/portfolio_engine/backtest/orders.py) | Order generation from target allocations. `orders_for_target`, `Order`, `_price_for` |
| [src/portfolio_engine/backtest/types.py](../../../src/portfolio_engine/backtest/types.py) | Public result types for deterministic backtests. `BacktestResult`, `ExecutedFill` |

### src/portfolio_engine/capital

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [src/portfolio_engine/capital/__init__.py](../../../src/portfolio_engine/capital/__init__.py) | Capital flows, staged entry, and tactical savings deployment models.  |
| [src/portfolio_engine/capital/metrics.py](../../../src/portfolio_engine/capital/metrics.py) | Performance and capital metrics under external cash flows (TWR, MWR/XIRR, MoIC). `calculate_xirr`, `evaluate_capital_performance`, `calculate_twr_series` |
| [src/portfolio_engine/capital/schedule.py](../../../src/portfolio_engine/capital/schedule.py) | Models for capital flows, periodic savings plans, and staged market entry. `CapitalFlowSchedule`, `SavingsPlanConfig`, `StagedEntryConfig` |
| [src/portfolio_engine/capital/tactical.py](../../../src/portfolio_engine/capital/tactical.py) | Tactical market valuation indicators and opportunistic cash deployment policies. `TacticalDeploymentPolicy`, `TrendExtensionIndicator`, `DrawdownDipIndicator` |

### src/portfolio_engine/core

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [src/portfolio_engine/core/__init__.py](../../../src/portfolio_engine/core/__init__.py) | Core foundational instruments and logging configuration.  |
| [src/portfolio_engine/core/instruments.py](../../../src/portfolio_engine/core/instruments.py) | Canonical instrument representation for portfolio analytics. `Instrument` |
| [src/portfolio_engine/core/logging.py](../../../src/portfolio_engine/core/logging.py) | Structured logging configuration for application entry points. `JsonFormatter`, `configure_logging` |

### src/portfolio_engine/data

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [src/portfolio_engine/data/__init__.py](../../../src/portfolio_engine/data/__init__.py) | Data storage, ingestion providers, and total return calculation.  |
| [src/portfolio_engine/data/backup.py](../../../src/portfolio_engine/data/backup.py) | Portfolio Data Export, Backup Archive and Disaster Recovery Services. `restore_portfolio_bundle`, `export_portfolio_bundle`, `compute_bundle_checksum` |
| [src/portfolio_engine/data/factset.py](../../../src/portfolio_engine/data/factset.py) | Convert supplied FactSet Price History exports to isolated research snapshots. `normalize_rows`, `convert`, `main` |
| [src/portfolio_engine/data/factset_store.py](../../../src/portfolio_engine/data/factset_store.py) | Isolated FactSet snapshot storage and explicitly qualified research inputs. `import_snapshot`, `research_prices`, `load_factset_universe` |
| [src/portfolio_engine/data/fx.py](../../../src/portfolio_engine/data/fx.py) | Foreign exchange rate resolution, currency normalization, and multi-currency valuation helpers. `get_fx_rate`, `get_instrument_currency`, `MissingFxRateError` |
| [src/portfolio_engine/data/live_market.py](../../../src/portfolio_engine/data/live_market.py) | Lightweight live market data fetcher for cloud EOD execution. `fetch_live_quote`, `LiveQuote`, `fetch_live_quotes_batch` |
| [src/portfolio_engine/data/loaders.py](../../../src/portfolio_engine/data/loaders.py) | Minimal external market-data loading utilities. `_load_yahoo_close`, `load_yahoo_adjusted_close`, `_validate_prices` |
| [src/portfolio_engine/data/providers.py](../../../src/portfolio_engine/data/providers.py) | Data provider adapters for external financial and macroeconomic sources. `EcbProvider`, `CFTCProvider`, `FredProvider` |
| [src/portfolio_engine/data/resolver.py](../../../src/portfolio_engine/data/resolver.py) | Financial instrument resolver from ISIN and search queries to provider listings. `InstrumentResolver`, `validate_isin`, `ResolvedListing` |
| [src/portfolio_engine/data/store.py](../../../src/portfolio_engine/data/store.py) | DuckDB-backed persistent storage for financial market data and macro series. `DataStore`, `get_default_datastore`, `reset_default_datastore` |
| [src/portfolio_engine/data/total_return.py](../../../src/portfolio_engine/data/total_return.py) | Deterministic Total Return reconstruction from raw prices and corporate actions. `compute_total_return_series`, `adjust_ohlc_to_total_return` |
| [src/portfolio_engine/data/types.py](../../../src/portfolio_engine/data/types.py) | Canonical data types for data ingestion and storage. `COTReportPoint`, `MarketBar`, `InstrumentRecord` |

### src/portfolio_engine/estimation

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [src/portfolio_engine/estimation/__init__.py](../../../src/portfolio_engine/estimation/__init__.py) | Parameter estimation and prior-view blending models.  |
| [src/portfolio_engine/estimation/black_litterman.py](../../../src/portfolio_engine/estimation/black_litterman.py) | Black-Litterman return estimation from explicit priors and investor views. `black_litterman_posterior`, `view_uncertainty_from_confidences`, `_validate_view_uncertainty` |

### src/portfolio_engine/factors

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [src/portfolio_engine/factors/__init__.py](../../../src/portfolio_engine/factors/__init__.py) | Factor models, factor risk decomposition, and regression analysis.  |
| [src/portfolio_engine/factors/models.py](../../../src/portfolio_engine/factors/models.py) | Factor regression models and exposure estimation (CAPM, multi-factor). `fit_factor_model`, `capm_regression`, `_validate_factor_inputs` |
| [src/portfolio_engine/factors/risk.py](../../../src/portfolio_engine/factors/risk.py) | Factor risk decomposition (systematic vs. idiosyncratic risk). `factor_risk_decomposition`, `_validate_inputs`, `FactorRiskDecomposition` |

### src/portfolio_engine/mcp

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [src/portfolio_engine/mcp/__init__.py](../../../src/portfolio_engine/mcp/__init__.py) | Portfolio Engine Model Context Protocol (MCP) server package.  |
| [src/portfolio_engine/mcp/audit.py](../../../src/portfolio_engine/mcp/audit.py) | Audit trail logging for tool calls executed through Portfolio Engine MCP. `AuditTrail`, `AuditRecord`, `get_default_audit_trail` |
| [src/portfolio_engine/mcp/backtest_runner.py](../../../src/portfolio_engine/mcp/backtest_runner.py) | Backtest runner and granular query engine for MCP. `run_strategy_backtest`, `get_backtest_record`, `_compute_drawdowns` |
| [src/portfolio_engine/mcp/bridge.py](../../../src/portfolio_engine/mcp/bridge.py) | HTTP Bridge allowing stdio MCP servers to delegate to a running FastAPI owner. `call_remote_mcp`, `detect_api_url` |
| [src/portfolio_engine/mcp/cli.py](../../../src/portfolio_engine/mcp/cli.py) | CLI entrypoint to run the Portfolio Engine MCP server in stdio mode. `main` |
| [src/portfolio_engine/mcp/errors.py](../../../src/portfolio_engine/mcp/errors.py) | Semantic, structured errors for the Portfolio Engine MCP server. `McpError`, `McpErrorCode` |
| [src/portfolio_engine/mcp/permissions.py](../../../src/portfolio_engine/mcp/permissions.py) | Role-based access control for Portfolio Engine MCP server. `McpRole`, `check_permission` |
| [src/portfolio_engine/mcp/research_runner.py](../../../src/portfolio_engine/mcp/research_runner.py) | Research tournament orchestrator and Pareto frontier tools for MCP. `run_tournament_research`, `save_candidate_as_strategy`, `get_pareto_frontier` |
| [src/portfolio_engine/mcp/server.py](../../../src/portfolio_engine/mcp/server.py) | Portfolio Engine MCP server definition and tool registry. `create_mcp_server`, `_LazyProxy` |

### src/portfolio_engine/notifications

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [src/portfolio_engine/notifications/__init__.py](../../../src/portfolio_engine/notifications/__init__.py) | Notification, alerting, surveillance, and automated dispatch system.  |
| [src/portfolio_engine/notifications/dispatcher.py](../../../src/portfolio_engine/notifications/dispatcher.py) | Notification dispatcher, schedule evaluator, and idempotent outbox delivery manager. `dispatch_scheduled_notifications`, `collect_latest_indicator_observations`, `send_test_notification` |
| [src/portfolio_engine/notifications/email_provider.py](../../../src/portfolio_engine/notifications/email_provider.py) | Email transport providers for Portfolio Engine notifications. `ResendEmailProvider`, `ConsoleMockEmailProvider`, `EmailProvider` |
| [src/portfolio_engine/notifications/models.py](../../../src/portfolio_engine/notifications/models.py) | Data models and schemas for the Portfolio Engine notification and alerting subsystem. `AlertRule`, `NotificationRecipient`, `NotificationSchedule` |
| [src/portfolio_engine/notifications/reports.py](../../../src/portfolio_engine/notifications/reports.py) | Report generators and financial performance calculation for automated notifications. `generate_morning_briefing`, `generate_evening_eod_recap`, `compute_portfolio_twr_performance` |
| [src/portfolio_engine/notifications/rules_engine.py](../../../src/portfolio_engine/notifications/rules_engine.py) | Alert rules surveillance, hysteresis re-arming, cooldown tracking, and catalogue manager. `evaluate_single_rule`, `evaluate_all_rules`, `seed_default_alert_rules` |
| [src/portfolio_engine/notifications/storage.py](../../../src/portfolio_engine/notifications/storage.py) | Unified storage adapter for notification recipients, schedules, alert rules, and audit logs. `NotificationStore` |

### src/portfolio_engine/optimization

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [src/portfolio_engine/optimization/__init__.py](../../../src/portfolio_engine/optimization/__init__.py) | Constrained portfolio construction and mathematical optimizers.  |
| [src/portfolio_engine/optimization/weights.py](../../../src/portfolio_engine/optimization/weights.py) | Constrained portfolio construction from separately estimated inputs. `minimum_cvar`, `mean_variance`, `hierarchical_risk_parity` |

### src/portfolio_engine/portfolio

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [src/portfolio_engine/portfolio/__init__.py](../../../src/portfolio_engine/portfolio/__init__.py) | Portfolio accounting, positions, rebalancing, and valuation.  |
| [src/portfolio_engine/portfolio/benchmark.py](../../../src/portfolio_engine/portfolio/benchmark.py) | Blended and Composite Benchmark Construction & Relative Performance Analytics. `build_composite_benchmark_nav`, `compute_benchmark_comparison_metrics`, `CompositeBenchmarkSpec` |
| [src/portfolio_engine/portfolio/managed.py](../../../src/portfolio_engine/portfolio/managed.py) | Persistent Managed Portfolios, Live Shadow Accounting and Rebalancing Engine. `execute_portfolio_rebalance`, `execute_fund_trade`, `get_portfolio_live_status` |
| [src/portfolio_engine/portfolio/mandate.py](../../../src/portfolio_engine/portfolio/mandate.py) | Institutional Mandate, UCITS (OPCVM) Compliance and Drift Analytics. `check_mandate_compliance`, `check_ucits_compliance`, `compute_portfolio_drift` |
| [src/portfolio_engine/portfolio/runner.py](../../../src/portfolio_engine/portfolio/runner.py) | Automated End-Of-Day (EOD) Paper Live Runner and Orchestration Pipeline. `execute_live_eod_run`, `run_daily_eod_pipeline`, `LiveRunResult` |
| [src/portfolio_engine/portfolio/state.py](../../../src/portfolio_engine/portfolio/state.py) | Long-only, single-currency portfolio accounting primitives. `Portfolio`, `Allocation`, `rebalance` |
| [src/portfolio_engine/portfolio/storage.py](../../../src/portfolio_engine/portfolio/storage.py) | Persistent storage abstraction layer for managed portfolios, positions, and live operations. `PostgresPortfolioStore`, `DuckDBPortfolioStore`, `PortfolioStorage` |
| [src/portfolio_engine/portfolio/valuation.py](../../../src/portfolio_engine/portfolio/valuation.py) | Time-series valuation for static portfolios. `portfolio_nav_series`, `_validate_price_history` |

### src/portfolio_engine/reporting

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [src/portfolio_engine/reporting/__init__.py](../../../src/portfolio_engine/reporting/__init__.py) | Reporting, automated tearsheet generation, and portfolio monitoring.  |
| [src/portfolio_engine/reporting/factsheet.py](../../../src/portfolio_engine/reporting/factsheet.py) | Institutional Monthly Factsheet Generator for Managed Funds & Risk Profiles. `render_factsheet_html`, `generate_fund_factsheet`, `FundFactsheet` |
| [src/portfolio_engine/reporting/formats.py](../../../src/portfolio_engine/reporting/formats.py) | Exporters for PortfolioTearsheet: Markdown, JSON, and HTML with SVG. `tearsheet_to_html`, `tearsheet_to_markdown`, `_generate_nav_svg` |
| [src/portfolio_engine/reporting/monitoring.py](../../../src/portfolio_engine/reporting/monitoring.py) | Portfolio health monitoring, allocation drift detection, and risk alerts. `check_portfolio_health`, `check_allocation_drift`, `_to_weights_dict` |
| [src/portfolio_engine/reporting/tearsheet.py](../../../src/portfolio_engine/reporting/tearsheet.py) | Comprehensive quantitative portfolio performance and risk tearsheet. `generate_tearsheet`, `_build_monthly_returns_table`, `PortfolioTearsheet` |

### src/portfolio_engine/research

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [src/portfolio_engine/research/__init__.py](../../../src/portfolio_engine/research/__init__.py) | Research Tournament Engine, Pareto dominance, and Experiment Registry.  |
| [src/portfolio_engine/research/leveraged_world.py](../../../src/portfolio_engine/research/leveraged_world.py) | Reproducible research helpers for a daily-reset World x2 proxy. `daily_reset_leveraged_proxy`, `monthly_rotation_backtest`, `implied_financing_rates` |
| [src/portfolio_engine/research/pareto.py](../../../src/portfolio_engine/research/pareto.py) | Multi-objective Pareto dominance and non-dominated sorting. `non_dominated_sort`, `ParetoObjective` |
| [src/portfolio_engine/research/registry.py](../../../src/portfolio_engine/research/registry.py) | Reproducible DuckDB-backed storage for research experiments and candidates. `ExperimentRegistry`, `ExperimentRecord`, `CandidateRecord` |
| [src/portfolio_engine/research/tournament.py](../../../src/portfolio_engine/research/tournament.py) | Research Tournament Engine for Train/Val/OOS validation and Pareto ranking. `ResearchTournament`, `compute_evaluation_metrics`, `get_default_candidate_pool` |
| [src/portfolio_engine/research/world_state_signals.py](../../../src/portfolio_engine/research/world_state_signals.py) | Scheduled portfolio signals for World state strategies. `build_state_signals` |
| [src/portfolio_engine/research/world_state_strategies.py](../../../src/portfolio_engine/research/world_state_strategies.py) | Discrete D/M/O/A signals for the USD World x1/x2 research universe. `state_for_date`, `default_world_state_candidates`, `calculate_world_state_features` |
| [src/portfolio_engine/research/world_strategy_metrics.py](../../../src/portfolio_engine/research/world_strategy_metrics.py) | Performance summary for World state-strategy research. `world_strategy_metrics`, `WorldStrategyMetrics` |
| [src/portfolio_engine/research/world_walk_forward.py](../../../src/portfolio_engine/research/world_walk_forward.py) | Strict rolling selection and holdout evaluation for World state strategies. `run_world_walk_forward`, `run_world_holdout`, `select_world_config` |
| [src/portfolio_engine/research/world_x1_x2_benchmarks.py](../../../src/portfolio_engine/research/world_x1_x2_benchmarks.py) | Strategy-compatible USD benchmarks for the World x1/x2 research universe. `build_world_x1_x2_benchmarks`, `rolling_three_month_treasury_bill_levels`, `_align_discount_rates_asof` |

### src/portfolio_engine/risk

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [src/portfolio_engine/risk/__init__.py](../../../src/portfolio_engine/risk/__init__.py) | Covariance estimation, downside risk (VaR/CVaR), and risk contributions.  |
| [src/portfolio_engine/risk/covariance.py](../../../src/portfolio_engine/risk/covariance.py) | Covariance estimators for synchronized asset simple returns. `_validate_returns_frame`, `ledoit_wolf_covariance`, `ewma_covariance` |
| [src/portfolio_engine/risk/metrics.py](../../../src/portfolio_engine/risk/metrics.py) | Historical loss and covariance-based portfolio risk metrics. `compute_portfolio_correlation_analytics`, `effective_number_of_bets`, `_validated_weights_and_covariance` |

### src/portfolio_engine/strategies

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [src/portfolio_engine/strategies/__init__.py](../../../src/portfolio_engine/strategies/__init__.py) | Façade du paquet  |
| [src/portfolio_engine/strategies/composite.py](../../../src/portfolio_engine/strategies/composite.py) | Systematic strategy pipeline combining signals, allocation, and risk overlays. `SystematicStrategy` |
| [src/portfolio_engine/strategies/definition.py](../../../src/portfolio_engine/strategies/definition.py) | Declarative strategy definitions, constraints validation, and compilation. `compile_strategy`, `validate_strategy_definition`, `StrategyDefinition` |
| [src/portfolio_engine/strategies/publication.py](../../../src/portfolio_engine/strategies/publication.py) | Controlled Strategy Publication and Immutable Versioning Service. `publish_strategy`, `PublishedStrategyVersion`, `get_git_commit_sha` |
| [src/portfolio_engine/strategies/regimes.py](../../../src/portfolio_engine/strategies/regimes.py) | Regime-switching overlays and dynamic market condition detection. `detect_volatility_regime`, `detect_drawdown_regime`, `apply_regime_overlay` |
| [src/portfolio_engine/strategies/registry.py](../../../src/portfolio_engine/strategies/registry.py) | DuckDB-backed strategy registry for persisting and loading StrategyDefinitions. `StrategyRegistry` |
| [src/portfolio_engine/strategies/signals.py](../../../src/portfolio_engine/strategies/signals.py) | Systematic alpha and trend signals for quantitative portfolio strategies. `evaluate_signal_point_in_time`, `compute_cross_sectional_momentum_signal`, `compute_sma_crossover_signal` |
| [src/portfolio_engine/strategies/strategy.py](../../../src/portfolio_engine/strategies/strategy.py) | Systematic portfolio allocation strategy abstractions. `OptimizationStrategy`, `PortfolioStrategy` |
| [src/portfolio_engine/strategies/volatility_targeting.py](../../../src/portfolio_engine/strategies/volatility_targeting.py) | Volatility targeting overlay for risk-managed systematic portfolio strategies. `apply_volatility_targeting`, `compute_realized_volatility` |

### src/portfolio_engine/validation

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [src/portfolio_engine/validation/__init__.py](../../../src/portfolio_engine/validation/__init__.py) | Validation splits, walk-forward, stress testing, and simulations.  |
| [src/portfolio_engine/validation/analysis.py](../../../src/portfolio_engine/validation/analysis.py) | Parameter robustness and benchmark comparison for simple returns. `parameter_sensitivity`, `compare_to_benchmark`, `_validate_returns` |
| [src/portfolio_engine/validation/cost_sensitivity.py](../../../src/portfolio_engine/validation/cost_sensitivity.py) | Transaction cost sensitivity analysis and breakeven cost estimation. `evaluate_cost_sensitivity`, `find_breakeven_cost` |
| [src/portfolio_engine/validation/simulation.py](../../../src/portfolio_engine/validation/simulation.py) | Monte Carlo multivariate simulation and stationary block bootstrap. `monte_carlo_multivariate_returns`, `monte_carlo_portfolio_trajectories`, `bootstrap_portfolio_metrics` |
| [src/portfolio_engine/validation/splits.py](../../../src/portfolio_engine/validation/splits.py) | Strict chronological splits for train/test and out-of-sample validation. `walk_forward_splits`, `TimeSplit`, `_validate_index` |
| [src/portfolio_engine/validation/stress.py](../../../src/portfolio_engine/validation/stress.py) | Historical and hypothetical stress testing for portfolios and return series. `historical_stress_test`, `factor_stress_test`, `hypothetical_stress_test` |
| [src/portfolio_engine/validation/types.py](../../../src/portfolio_engine/validation/types.py) | Result types for validation analysis. `RobustnessReport`, `BenchmarkComparison` |
| [src/portfolio_engine/validation/walk_forward.py](../../../src/portfolio_engine/validation/walk_forward.py) | Generic walk-forward fitting and out-of-sample evaluation. `walk_forward_backtest`, `walk_forward_evaluate`, `_validate_data` |

### supabase

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [supabase/.gitignore](../../../supabase/.gitignore) | Exclusions Git |
| [supabase/config.toml](../../../supabase/config.toml) | Configuration déclarative |
| [supabase/migrations/20261016212952_portfolio_engine_foundation.sql](../../../supabase/migrations/20261016212952_portfolio_engine_foundation.sql) | Migration SQL · portfolio_strategies, portfolio_strategy_versions, managed_portfolios, managed_portfolio_positions |
| [supabase/migrations/20261016213500_seed_demo_portfolios.sql](../../../supabase/migrations/20261016213500_seed_demo_portfolios.sql) | Migration SQL ·  |
| [supabase/migrations/20261017022000_live_market_bars.sql](../../../supabase/migrations/20261017022000_live_market_bars.sql) | Migration SQL · live_market_bars |
| [supabase/migrations/20261017030000_notifications_and_alerts.sql](../../../supabase/migrations/20261017030000_notifications_and_alerts.sql) | Migration SQL · live_notification_recipients, live_notification_schedules, live_alert_rules, live_indicator_observations |

### tests

| Fichier | Responsabilité ou points de lecture |
|---|---|
| [tests/conftest.py](../../../tests/conftest.py) | Fixtures · setup_test_datastore |
| [tests/fixtures.py](../../../tests/fixtures.py) | Fixtures · create_fixture_datastore |
| [tests/test_app.py](../../../tests/test_app.py) |  `app.api` /  `app.services` /  `data` · 37 fonctions de test |
| [tests/test_app_asset_constraint_services.py](../../../tests/test_app_asset_constraint_services.py) |  `app` /  `app.api` /  `app.services` · 12 fonctions de test |
| [tests/test_app_asset_constraints.py](../../../tests/test_app_asset_constraints.py) |  `app.schemas` · 11 fonctions de test |
| [tests/test_attribution.py](../../../tests/test_attribution.py) |  `attribution.brinson` · 3 fonctions de test |
| [tests/test_audit_regressions.py](../../../tests/test_audit_regressions.py) |  `analytics` /  `optimization` /  `risk` · 4 fonctions de test |
| [tests/test_backtest.py](../../../tests/test_backtest.py) |  `backtest` /  `core` /  `portfolio` · 9 fonctions de test |
| [tests/test_backtest_capital_flows.py](../../../tests/test_backtest_capital_flows.py) |  `backtest.engine` /  `capital.schedule` /  `capital.tactical` /  `core.instruments` · 5 fonctions de test |
| [tests/test_backup_and_reporting.py](../../../tests/test_backup_and_reporting.py) |  `app.light_api` /  `data.backup` /  `data.store` /  `data.types` · 3 fonctions de test |
| [tests/test_bce_market_indicators.py](../../../tests/test_bce_market_indicators.py) |  `analytics` · 4 fonctions de test |
| [tests/test_black_litterman.py](../../../tests/test_black_litterman.py) |  `estimation` /  `optimization` · 5 fonctions de test |
| [tests/test_capital_metrics.py](../../../tests/test_capital_metrics.py) |  `capital.metrics` · 4 fonctions de test |
| [tests/test_capital_schedule.py](../../../tests/test_capital_schedule.py) |  `capital.schedule` · 4 fonctions de test |
| [tests/test_capital_tactical.py](../../../tests/test_capital_tactical.py) |  `backtest.engine` /  `capital.tactical` /  `core` /  `portfolio` · 5 fonctions de test |
| [tests/test_commodity_monitor.py](../../../tests/test_commodity_monitor.py) |  `analytics.commodity_monitor` /  `data.store` /  `data.types` · 6 fonctions de test |
| [tests/test_composite_benchmark.py](../../../tests/test_composite_benchmark.py) |  `portfolio.benchmark` · 3 fonctions de test |
| [tests/test_cost_sensitivity.py](../../../tests/test_cost_sensitivity.py) |  `core.instruments` /  `portfolio.state` /  `validation.cost_sensitivity` · 3 fonctions de test |
| [tests/test_cron_orchestration.py](../../../tests/test_cron_orchestration.py) |  `app.light_api` /  `data.store` /  `data.types` /  `portfolio.managed` · 6 fonctions de test |
| [tests/test_data.py](../../../tests/test_data.py) |  `analytics` /  `data` · 4 fonctions de test |
| [tests/test_data_providers.py](../../../tests/test_data_providers.py) |  `data` · 25 fonctions de test |
| [tests/test_data_store.py](../../../tests/test_data_store.py) |  `data` /  `data.providers` /  `data.store` · 27 fonctions de test |
| [tests/test_execution.py](../../../tests/test_execution.py) |  `backtest` /  `core` /  `portfolio` · 7 fonctions de test |
| [tests/test_factor_models.py](../../../tests/test_factor_models.py) |  `factors.models` · 5 fonctions de test |
| [tests/test_factor_risk.py](../../../tests/test_factor_risk.py) |  `factors.risk` · 2 fonctions de test |
| [tests/test_factset_history_import.py](../../../tests/test_factset_history_import.py) |  `data.factset` · 4 fonctions de test |
| [tests/test_factset_integration.py](../../../tests/test_factset_integration.py) |  `app.api` /  `data.factset_store` /  `data.store` /  `mcp.backtest_runner` · 8 fonctions de test |
| [tests/test_factset_store.py](../../../tests/test_factset_store.py) |  `backtest` /  `core` /  `data.factset_store` /  `portfolio` · 2 fonctions de test |
| [tests/test_factsheet.py](../../../tests/test_factsheet.py) |  `app.api` /  `data.store` /  `data.types` /  `portfolio.managed` · 2 fonctions de test |
| [tests/test_fixed_income_monitor.py](../../../tests/test_fixed_income_monitor.py) |  `analytics.fixed_income_monitor` /  `data.store` · 3 fonctions de test |
| [tests/test_hub_api.py](../../../tests/test_hub_api.py) |  `app.api` /  `app.schemas` /  `app.services` /  `data` · 10 fonctions de test |
| [tests/test_instruments.py](../../../tests/test_instruments.py) |  `core` · 3 fonctions de test |
| [tests/test_leveraged_world.py](../../../tests/test_leveraged_world.py) |  `research.leveraged_world` · 8 fonctions de test |
| [tests/test_light_api.py](../../../tests/test_light_api.py) |  `app.light_api` /  `data.store` /  `portfolio.storage` · 18 fonctions de test |
| [tests/test_live_market.py](../../../tests/test_live_market.py) |  `data.live_market` · 4 fonctions de test |
| [tests/test_live_runner.py](../../../tests/test_live_runner.py) |  `data.store` /  `data.types` /  `portfolio.managed` /  `portfolio.mandate` · 8 fonctions de test |
| [tests/test_logging.py](../../../tests/test_logging.py) |  `core` · 2 fonctions de test |
| [tests/test_macro_regimes_attribution.py](../../../tests/test_macro_regimes_attribution.py) |  `attribution.macro_regimes` /  `data.providers` /  `data.store` /  `data.types` · 9 fonctions de test |
| [tests/test_managed_portfolio.py](../../../tests/test_managed_portfolio.py) |  `app.api` /  `data.store` /  `data.types` /  `portfolio.managed` · 8 fonctions de test |
| [tests/test_mandate_compliance.py](../../../tests/test_mandate_compliance.py) |  `portfolio.mandate` · 7 fonctions de test |
| [tests/test_market_features.py](../../../tests/test_market_features.py) |  `analytics.market_feature_store` /  `analytics.market_features` /  `data.store` /  `data.types` · 2 fonctions de test |
| [tests/test_market_zones.py](../../../tests/test_market_zones.py) |  `analytics.market_zones` · 3 fonctions de test |
| [tests/test_mcp.py](../../../tests/test_mcp.py) |  `data.providers` /  `data.store` /  `data.types` /  `mcp.audit` · 15 fonctions de test |
| [tests/test_mcp_backtest.py](../../../tests/test_mcp_backtest.py) |  `data.store` /  `data.types` /  `mcp.errors` /  `mcp.permissions` · 4 fonctions de test |
| [tests/test_mcp_bridge.py](../../../tests/test_mcp_bridge.py) |  `app.api` /  `mcp.bridge` /  `mcp.server` · 7 fonctions de test |
| [tests/test_mcp_cli.py](../../../tests/test_mcp_cli.py) |  `mcp` /  `mcp.cli` · 2 fonctions de test |
| [tests/test_mcp_e2e.py](../../../tests/test_mcp_e2e.py) |  `data.resolver` /  `data.store` /  `data.types` /  `mcp.permissions` · 1 fonctions de test |
| [tests/test_mcp_extended_tools.py](../../../tests/test_mcp_extended_tools.py) |  `data.store` /  `data.types` /  `mcp.permissions` /  `mcp.server` · 5 fonctions de test |
| [tests/test_mcp_instruments.py](../../../tests/test_mcp_instruments.py) |  `data.providers` /  `data.resolver` /  `data.store` /  `data.types` · 6 fonctions de test |
| [tests/test_mcp_managed.py](../../../tests/test_mcp_managed.py) |  `data.store` /  `data.types` /  `mcp.audit` /  `mcp.permissions` · 1 fonctions de test |
| [tests/test_mcp_notifications.py](../../../tests/test_mcp_notifications.py) |  `data.store` /  `mcp.permissions` /  `mcp.server` · 1 fonctions de test |
| [tests/test_mcp_research.py](../../../tests/test_mcp_research.py) |  `data.store` /  `data.types` /  `mcp.errors` /  `mcp.permissions` · 2 fonctions de test |
| [tests/test_mcp_strategies.py](../../../tests/test_mcp_strategies.py) |  `data.store` /  `data.types` /  `mcp.errors` /  `mcp.permissions` · 4 fonctions de test |
| [tests/test_monitoring.py](../../../tests/test_monitoring.py) |  `core.instruments` /  `portfolio.state` /  `reporting.monitoring` · 3 fonctions de test |
| [tests/test_multi_currency_and_staleness.py](../../../tests/test_multi_currency_and_staleness.py) |  `data.fx` /  `data.store` /  `data.types` /  `portfolio.managed` · 6 fonctions de test |
| [tests/test_notifications.py](../../../tests/test_notifications.py) |  `data.store` /  `data.types` /  `notifications.dispatcher` /  `notifications.email_provider` · 14 fonctions de test |
| [tests/test_ohlc_indicators.py](../../../tests/test_ohlc_indicators.py) |  `analytics` · 3 fonctions de test |
| [tests/test_optimization_weights.py](../../../tests/test_optimization_weights.py) |  `optimization` /  `risk` · 27 fonctions de test |
| [tests/test_orders.py](../../../tests/test_orders.py) |  `backtest` /  `core` /  `portfolio` · 3 fonctions de test |
| [tests/test_paper_runner.py](../../../tests/test_paper_runner.py) |  `app.api` /  `data` /  `data.store` /  `data.types` · 6 fonctions de test |
| [tests/test_paper_ui_api.py](../../../tests/test_paper_ui_api.py) |  `app.api` /  `data` /  `portfolio.managed` /  `portfolio.mandate` · 1 fonctions de test |
| [tests/test_portfolio.py](../../../tests/test_portfolio.py) |  `core` /  `portfolio` · 9 fonctions de test |
| [tests/test_portfolio_storage.py](../../../tests/test_portfolio_storage.py) |  `data.store` /  `portfolio.benchmark` /  `portfolio.managed` /  `portfolio.storage` · 8 fonctions de test |
| [tests/test_price_indicators.py](../../../tests/test_price_indicators.py) |  `analytics` · 7 fonctions de test |
| [tests/test_price_indicators_p1.py](../../../tests/test_price_indicators_p1.py) |  `analytics` · 4 fonctions de test |
| [tests/test_regional_equity.py](../../../tests/test_regional_equity.py) |  `analytics.regional_equity` /  `data.store` /  `data.types` · 14 fonctions de test |
| [tests/test_reporting.py](../../../tests/test_reporting.py) |  `reporting.formats` /  `reporting.tearsheet` · 4 fonctions de test |
| [tests/test_research_tournament.py](../../../tests/test_research_tournament.py) |  `data.store` /  `research.pareto` /  `research.registry` /  `research.tournament` · 5 fonctions de test |
| [tests/test_returns.py](../../../tests/test_returns.py) |  `analytics` · 39 fonctions de test |
| [tests/test_risk_covariance.py](../../../tests/test_risk_covariance.py) |  `risk` · 5 fonctions de test |
| [tests/test_risk_metrics.py](../../../tests/test_risk_metrics.py) |  `risk` · 6 fonctions de test |
| [tests/test_signals.py](../../../tests/test_signals.py) |  `strategies.signals` · 5 fonctions de test |
| [tests/test_simulation.py](../../../tests/test_simulation.py) |  `validation.simulation` · 6 fonctions de test |
| [tests/test_strategies.py](../../../tests/test_strategies.py) |  `portfolio.state` /  `strategies` · 5 fonctions de test |
| [tests/test_strategy_publication.py](../../../tests/test_strategy_publication.py) |  `data.store` /  `portfolio.benchmark` /  `portfolio.managed` /  `portfolio.storage` · 6 fonctions de test |
| [tests/test_stress.py](../../../tests/test_stress.py) |  `validation.stress` · 8 fonctions de test |
| [tests/test_supabase_schema.py](../../../tests/test_supabase_schema.py) | Contrats / fixtures · 8 fonctions de test |
| [tests/test_systematic_strategies.py](../../../tests/test_systematic_strategies.py) |  `backtest.engine` /  `backtest.execution` /  `strategies.composite` /  `strategies.definition` · 3 fonctions de test |
| [tests/test_total_return.py](../../../tests/test_total_return.py) |  `data` · 5 fonctions de test |
| [tests/test_validation_analysis.py](../../../tests/test_validation_analysis.py) |  `validation` · 4 fonctions de test |
| [tests/test_validation_splits.py](../../../tests/test_validation_splits.py) |  `validation` · 5 fonctions de test |
| [tests/test_valuation.py](../../../tests/test_valuation.py) |  `core` /  `portfolio` · 4 fonctions de test |
| [tests/test_vix_indicators.py](../../../tests/test_vix_indicators.py) |  `analytics` · 6 fonctions de test |
| [tests/test_volatility_targeting.py](../../../tests/test_volatility_targeting.py) |  `strategies.volatility_targeting` · 3 fonctions de test |
| [tests/test_walk_forward.py](../../../tests/test_walk_forward.py) |  `backtest.execution` /  `strategies` /  `validation` · 7 fonctions de test |
| [tests/test_world_state_strategies.py](../../../tests/test_world_state_strategies.py) |  `backtest` /  `research.world_state_signals` /  `research.world_state_strategies` /  `research.world_walk_forward` · 8 fonctions de test |
| [tests/test_world_x1_x2_benchmarks.py](../../../tests/test_world_x1_x2_benchmarks.py) |  `backtest` /  `research.world_x1_x2_benchmarks` · 5 fonctions de test |
