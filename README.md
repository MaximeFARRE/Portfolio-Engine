<div align="center">

# Portfolio Engine V2

<p align="center"><strong>Un terminal local pour construire, tester et comparer des stratégies de portefeuille.</strong></p>

![Python](https://img.shields.io/badge/Python-3.12%2B-blue?style=for-the-badge&logo=python&logoColor=white)
![React](https://img.shields.io/badge/React-19-087ea4?style=for-the-badge&logo=react&logoColor=white)
![Version](https://img.shields.io/badge/version-2.0.0-green?style=for-the-badge)

[En un coup d’œil](#-en-un-coup-dœil) · [Architecture](#-architecture) · [Démarrage](#-démarrage) · [Commandes](#-commandes-et-usage) · [Documentation](#-documentation)

</div>

---

## 🔎 En un coup d’œil

- **Terminal Macro & Marchés** : vues `Overview`, `Markets` et `Economics` pilotées par le backend, recherche rapide (`⌘K`), inspecteur d’indicateurs et rafraîchissement de Financial Data Engine.
- **Strategy Lab** : backtests long-only et stratégies actives, optimisation (Skfolio & grilles/Optuna), validation chronologique (walk-forward, bootstrap, DSR/PBO, test final scellé) et registre SQLite.
- **Portefeuilles Live** : suivi quotidien DAG (fonds FDE et poches internes), rattrapage J-1/J-2, look-through récursif, comparateur multi-portefeuilles, signaux et workflow de propositions/approbation.
- **Données** : séries et indicateurs de Financial Data Engine (avec conversion de devises via les taux quotidiens BCE documentés lorsque disponibles), sans téléchargement pendant les simulations.

> [!WARNING]
> La disponibilité historique, les révisions et la couverture des données limitent l’interprétation des résultats. Voir le [contrat de données](docs/data-contract.md) et les [conventions financières](docs/financial-conventions.md).

---

## 🧭 Architecture

```mermaid
flowchart LR
    FDE[Financial Data Engine] --> Engine[Strategy Lab Python]
    Engine --> DB[(Registre SQLite)]
    CLI[CLI] --> Engine
    UI[Interface React] --> API[API locale FastAPI]
    API --> Engine
```

Les interfaces partagent le même moteur métier Python. Les détails du découpage figurent dans [l’architecture](docs/architecture.md).

---

## 🚀 Démarrage

**Prérequis :** Python 3.12, [uv](https://docs.astral.sh/uv/), Node.js 22 avec npm et accès Git au dépôt privé Financial Data Engine.

> [!IMPORTANT]
> `uv sync` installe Financial Data Engine `v0.1.0` depuis son dépôt privé. Sa base DuckDB doit déjà contenir les données nécessaires ; les simulations ne les téléchargent pas.

Depuis la racine du dépôt :

```bash
uv sync --locked --python 3.12
uv run --locked python -m portfolio_engine.api
```

Dans un second terminal :

```bash
cd frontend
npm ci
npm run dev
```

Ouvrir [l’interface locale](http://127.0.0.1:5173) ou la [documentation API](http://127.0.0.1:8000/docs). Le proxy Vite vers l’API sur le port 8000 est destiné au développement local.

---

## 🛠️ Commandes et usage

| Besoin | Commande ou accès |
|---|---|
| Aide CLI | `uv run --locked pe --help` |
| Tests Python | `uv run --locked pytest -q` |
| Tests, lint et build frontend | Dans `frontend` : `npm test`, `npm run lint`, `npm run build` |
| API | `http://127.0.0.1:8000/api/v1` ; OpenAPI : `/openapi.json` |
| Registre | `~/.portfolio_engine/experiments.db` ou `PORTFOLIO_ENGINE_EXPERIMENTS_DB` |
| Données | `~/.financial_data/financial_data.duckdb` ou `FINANCIAL_DATA_HOME` |

<details>
<summary>Installation et tests</summary>

Installer Python 3.12, [uv](https://docs.astral.sh/uv/) et Node.js 22 avec npm. `uv sync` installe la version stable `v0.1.0` de Financial Data Engine depuis son dépôt Git privé : les droits et l'authentification Git sont nécessaires. Les données restent dans sa base DuckDB existante, par défaut `~/.financial_data/financial_data.duckdb` ; définir `FINANCIAL_DATA_HOME` si elle se trouve ailleurs. Consulter sa documentation pour la configuration et la collecte. Les simulations ne téléchargent pas de données.

```bash
uv sync --locked --python 3.12
uv run --locked pytest -q
uv run --locked pe --help
```

Les commandes frontend sont à exécuter depuis le dossier `frontend`, notamment `npm ci`. Le registre d’expériences utilise par défaut `~/.portfolio_engine/experiments.db` ; définir `PORTFOLIO_ENGINE_EXPERIMENTS_DB` avant de lancer la CLI et l’API pour partager un autre registre.

Sur GitHub, le workflow utilise la clé de déploiement SSH en lecture seule stockée dans le secret `FINANCIAL_DATA_ENGINE_READ_SSH_KEY` pour installer la version verrouillée. La clé publique doit être enregistrée sur le dépôt Financial Data Engine.

</details>

<details>
<summary>API locale</summary>

```bash
uv run --locked python -m portfolio_engine.api
```

Swagger et OpenAPI sont disponibles sur `http://127.0.0.1:8000/docs` et `/openapi.json`.
Les endpoints métier sont sous `/api/v1`.

| Endpoint | Usage |
|---|---|
| `GET /series`, `GET /series/{series_id}` | Recherche des séries enregistrées et métadonnées. `q`, `limit`, `offset` pour la recherche. |
| `POST /series/coverage` | Couverture commune disponible, devise détectée et découpage Train / Test automatique (70 / 30). |
| `GET /strategy-families`, `GET /optimizers` | Familles, paramètres par défaut, cadences et méthodes d’allocation. |
| `POST /optimize/compare` | Compare les 8 méthodes Skfolio sur Train et les évalue hors échantillon sur Test. |
| `POST /strategies`, `POST /strategies/{id}/versions` | Brouillons immuables. Corps `{"name":"Mon signal","config":{"name":"sma","params":{"window":35}}}`. Réutiliser la configuration dans le champ `strategy` d’un backtest. |
| `POST /strategies/{id}/backtest`, `/benchmark`, `/robustness` | Backtest, comparaison benchmark et diagnostic robustesse / walk-forward en lecture seule sur la couverture commune. |
| `POST /runs` | `kind` vaut `backtest`, `analytics`, `optimize`, `strategy-search` ou `validate`. `config` utilise le JSON de la CLI. |
| `GET /experiments`, `GET /experiments/{id}`, `DELETE /experiments/{id}` | Liste filtrable, consultation et suppression. Les stratégies sont listées avec `kind=strategy`. |
| `POST /experiments/compare`, `POST /experiments/{id}/rerun`, `POST /experiments/{id}/final` | Comparaison, relance contrôlée et ouverture du candidat d’une validation enregistrée. |
| `GET /terminal/catalog`, `GET /terminal/view`, `GET /terminal/indicators/{id}` | Navigation Terminal (`overview`, `markets`, `economics`), panneaux calculés et inspecteur. |
| `GET/POST /data/refresh` | Statut et rafraîchissement asynchrone local de Financial Data Engine. |
| `GET/POST/PATCH/DELETE /live/portfolios`, `POST /live/refresh`, `POST /live/compare` | Gestion des portefeuilles Live, valorisation DAG et comparaison multi-portefeuilles. |
| `GET /live/portfolios/{id}/composition`, `/signals`, `POST .../signals/evaluate`, `.../decide` | Look-through récursif, signaux/indicateurs Terminal et approbation de propositions. |

Les calculs HTTP enregistrent leurs résultats dans le même SQLite que Python et la CLI.
Ajouter `?details=true` au lancement, à la consultation ou à la relance pour obtenir les séries, les essais et la provenance détaillée. Pour un backtest, le frontend peut tracer `result.nav`, `result.weights` et `result.analytics.drawdown`. Les métriques sont dans `summary.metrics` et les avertissements dans `warnings`.
Les statuts `422`, `404` et `409` indiquent respectivement une entrée ou charge invalide, une ressource inconnue et un conflit de test final.

Un seul calcul s’exécute à la fois. Une requête concurrente de calcul reçoit `429` avec `Retry-After`. Les lectures et brouillons restent accessibles. L’API borne notamment les univers à 20 actifs, la période avec préchauffage à 9 150 jours et les recherches sur espace de paramètres à 64 essais (jusqu’à 100 000 candidats vectoriels en `method: "auto"` sur grille d’allocations), avec un budget cumulé pour simulations, réoptimisations et bootstrap.

</details>

<details>
<summary>Exécuter un backtest</summary>

L’exemple suppose que `MSCI_WORLD_NET_USD` est déjà disponible localement.

```bash
cat > /tmp/pe-backtest.json <<'JSON'
{
  "initial_weights": {"MSCI_WORLD_NET_USD": 1},
  "start": "2020-01-01",
  "end": "2024-12-31",
  "currency": "USD",
  "allow_index_proxy": true,
  "availability": "assumed_next_session",
  "strategy": {"name": "sma", "frequency": "monthly", "params": {"window": 50}},
  "fee_rate": 0.001
}
JSON
uv run pe backtest /tmp/pe-backtest.json
uv run pe backtest /tmp/pe-backtest.json --details
uv run pe backtest /tmp/pe-backtest.json --save --name "SMA mensuelle"
uv run pe strategies describe sma
```

```python
import json
from pathlib import Path
from portfolio_engine.strategy_lab.analytics import analyze
from portfolio_engine.strategy_lab.backtest import run_backtest

config = json.loads(Path("/tmp/pe-backtest.json").read_text())
result = run_backtest(**config)
print(analyze(result).metrics)
```

Lancer le même backtest via HTTP après création du fichier ci-dessus :

```bash
jq '{kind:"backtest",config:.}' /tmp/pe-backtest.json |
  curl --fail-with-body -sS http://127.0.0.1:8000/api/v1/runs \
    -H 'Content-Type: application/json' --data-binary @-
```

</details>

<details>
<summary>Points d’entrée</summary>

| CLI | Python | Configuration |
|---|---|---|
| `backtest` | `backtest.run_backtest` | Univers, dates, devise, stratégie ou décisions, frais et benchmark |
| `analytics` | `analytics.compare` | `runs` et, en option, `benchmarks`. Chacun est un dictionnaire de configurations de backtest |
| `optimize` | `optimization.optimize`, `historical_backtest` | `mode` valant `single` ou `historical`, actifs, méthode et contraintes |
| `strategy-search` | `strategy_optimization.search_strategies` | `base_config`, `space`, `periods`, objectifs et contraintes |
| `validate` | `validation.validate_strategy` | Même étude, avec options de walk-forward, stress, sensibilité, bootstrap, DSR et PBO |
| `experiments` | `runs.ExperimentStore` | `list`, `show`, `compare`, `export`, `rerun`, `delete` |

Les fonctions métier sont dans `portfolio_engine.strategy_lab`. Les commandes de calcul renvoient un résumé JSON. `--details` renvoie les séries et les essais. `--save` stocke les résultats complets et renvoie un identifiant. Utiliser `pe experiments show ID` pour récupérer les résultats stockés. `pe strategy config.json` enregistre un brouillon.

</details>

<details>
<summary>Étude chronologique</summary>

En Python, à la suite du backtest ci-dessus :

```python
from portfolio_engine.strategy_lab.strategy_optimization import search_strategies

base = {key: value for key, value in config.items() if key not in {"start", "end"}}
periods = {
    "research": ["2020-01-01", "2021-12-31"],
    "validation": ["2022-01-01", "2023-12-31"],
    "test": ["2024-01-01", "2024-12-31"],
}
study = search_strategies(base, {"strategy.params.window": [20, 50, 100]},
                          periods, protocol="world-sma")
print(study["selected"])
```

Enregistrer une validation de développement avant d’ouvrir son test avec `pe experiments open-final ID` ou `POST /api/v1/experiments/ID/final`. Le candidat, les données de développement et les versions sont vérifiés avant consommation. Le registre utilise `PORTFOLIO_ENGINE_EXPERIMENTS_DB` ou `~/.portfolio_engine/experiments.db`. Les études libres et les autres registres ne garantissent pas l’indépendance. Voir les [conventions financières](docs/financial-conventions.md).

</details>

<details>
<summary>Interface locale</summary>

Dans deux terminaux, lancer l’API puis le frontend :

```bash
uv run --locked python -m portfolio_engine.api
cd frontend
npm ci
npm run dev
```

Ouvrir `http://127.0.0.1:5173`. Vite transmet `/api` à l’API locale sur le port 8000 ; ce proxy est destiné au développement local. La bibliothèque recherche dans tout le registre et affiche jusqu’à 100 résultats. Les URL `#experiences/ID`, `#optimizer/ID`, `#strategy-search/ID` et `#robustness/ID` ouvrent un résultat précis. Un benchmark absent, une mesure indéfinie ou une série indisponible sont signalés. La consultation ne lance pas de calcul.

Après une modification du contrat API, démarrer l’API et exécuter `npm run api:types` depuis `frontend` pour régénérer les types OpenAPI, puis `npm test`, `npm run lint` et `npm run build`. Les détails de résultats sont des objets JSON génériques dans le contrat actuel : le frontend contrôle leur forme avant affichage, sans recalculer les mesures financières.

Les parcours navigateur utilisent `npm run test:e2e` depuis `frontend`, après `npx playwright install chromium`. Ils démarrent une API sur des données synthétiques et un registre temporaire, sur les ports 8000 et 5173.

Le design utilise des fonds vert-noir, des surfaces bordées, une échelle d’espacement de 4 px et une typographie sans empattement complétée par une monospace pour les repères. Le vert distingue le portefeuille, le bleu le benchmark et le rouge le drawdown ; les courbes utilisent les séries base 100 et les poids fournis par l’API. Les écrans sont regroupés par fonctionnalité dans `frontend/src/modules` et partagent les composants de `frontend/src/ui`.

Le bouton « Nouvelle stratégie » ouvre le Strategy Builder. Il recherche les séries enregistrées dans Financial Data Engine et propose les familles et paramètres exposés par l’API. Dans le formulaire, les poids et les frais sont saisis en pourcentage ; l’API conserve des fractions (`1` représente 100 %). Les indices nécessitent l’autorisation explicite des proxies ; les stratégies actives nécessitent l’acceptation de l’hypothèse de disponibilité. La validité et la couverture des données restent contrôlées au lancement par le moteur.

L’enregistrement conserve le signal et, pour les nouveaux brouillons, la configuration complète du backtest. Modifier une stratégie enregistrée crée une version liée ; la duplication crée un nouveau brouillon. Les anciens brouillons restent modifiables, mais leurs actifs et dates n’avaient pas été enregistrés. Le lancement effectue une requête synchrone : l’interface indique que le calcul est en cours jusqu’à la réponse. Les graphiques de séries utilisent Lightweight Charts.

L’écran d’analyse compare jusqu’à 12 backtests enregistrés, sans relancer les calculs. Il utilise les rendements, statistiques et transactions enregistrés ; la trésorerie est rapportée à la NAV dans le backend. La corrélation de Pearson exige la même devise et des séances et rendements observés identiques ; aucune intersection ni donnée manquante n’est remplie. En cas d’incompatibilité, les superpositions sont désactivées. Les résultats restent descriptifs : dates, frais, provenance et benchmarks doivent être vérifiés.

</details>

<details>
<summary>Portfolio Optimizer</summary>

Depuis la navigation du Strategy Lab, le Portfolio Optimizer lance et enregistre les méthodes choisies séparément dans le registre. Les estimations ponctuelles utilisent l’échantillon indiqué et exposent les poids, la volatilité, le rendement arithmétique annualisé et les contributions au risque ; la frontière est disponible pour Minimum Variance sans limite de turnover. La comparaison graphique exige le même échantillon, la même devise et la même annualisation. Les estimations ne représentent pas des performances réalisées.

Le mode historique réoptimise sur une fenêtre glissante, exécute les décisions à la séance suivante et affiche les résultats simulés dans Performance Analytics. Il ne prend pas en charge la contrainte de turnover. Pour tester une allocation ponctuelle figée, choisir une période débutant après la fin de l’estimation ; le backtest est enregistré séparément. Réutiliser cette période dans plusieurs essais ne garantit pas son indépendance. Les limites des données et les conventions financières restent celles du moteur.

</details>

<details>
<summary>Strategy Optimizer</summary>

Le Strategy Optimizer reprend une stratégie enregistrée ou une configuration simple et explore des valeurs discrètes par grille ou des plages de paramètres avec Optuna. Les objectifs, contraintes et périodes sont contrôlés par le moteur. La recherche lancée depuis l’interface laisse toujours le test final fermé ; son ouverture reste soumise au protocole existant. Une recherche enregistrée, y compris depuis la CLI, est consultable sans relance.

Les nouvelles recherches conservent les courbes base 100 et les allocations des essais sur les périodes de recherche et de validation. Les anciennes recherches qui ne contiennent pas ces séries restent consultables, mais ne peuvent pas afficher ces graphiques. Les courbes augmentent la taille des résultats enregistrés, particulièrement pour les grandes grilles. La carte à deux paramètres n’affiche une case que si elle correspond à un seul essai admissible ; la vue à un paramètre utilise la médiane calculée par le moteur.

</details>

<details>
<summary>Robustness Lab</summary>

Le Robustness Lab reprend une stratégie complète ou une recherche enregistrée pour lancer les diagnostics de validation : walk-forward sur les données de développement, purge et embargo, sous-périodes, stress, sensibilité aux frais et fréquences, bootstrap et diagnostics de sélection. Les validations sauvegardées peuvent être consultées et comparées sans relance. Les graphiques de bootstrap montrent les quantiles et la distribution terminale fournis par le moteur ; les trajectoires individuelles ne sont pas enregistrées.

La validation exploratoire ne lit jamais le test final. Son ouverture depuis une validation enregistrée vérifie l’empreinte et les versions, puis consomme le protocole avant la lecture finale. Le candidat enregistré et son préchauffage sont conservés. Les validations anciennes sans empreinte restent consultables. Les résultats walk-forward restent des diagnostics de développement et le DSR ou le PBO sont signalés non applicables lorsque leurs conditions ne sont pas satisfaites.

</details>

---

## 📚 Documentation

| Document | Contenu |
|---|---|
| [Utilisation par un agent](docs/agent.md) | Découverte des données, études et consultation du registre |
| [Architecture](docs/architecture.md) | Moteur, interfaces et organisation des modules |
| [Contrat de données](docs/data-contract.md) | Qualification, calendrier et limites des séries |
| [Conventions financières](docs/financial-conventions.md) | Calculs, optimisation et protection du test final |
| [Feuille de route](docs/roadmap.md) | Périmètre et priorités |
| [Références](docs/references.md) | Bibliothèques et publications |
| [Instructions agents](AGENTS.md) | Règles de travail du dépôt |
