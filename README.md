# Portfolio Engine V2

Terminal personnel de recherche financière et quantitative. Il vise la richesse fonctionnelle de Fincept Terminal avec une interface moins dense et un code facile à faire évoluer, notamment avec des agents de développement.

## Priorité actuelle
Strategy Lab : construire, simuler, comparer et optimiser des stratégies passives et actives, avec des résultats reproductibles et visualisables. Les modules Markets, Economics, Portfolio, Fixed Income et Valuation arriveront ensuite selon les besoins.

Financial Data Engine est un projet indépendant et la seule source de données financières. Portfolio Engine ne développe pas de connecteurs fournisseurs.

## État du projet
Ce kit constitue le cadrage initial de la V2. Il ne prouve pas que le code, les commandes ou les intégrations existent déjà. La compatibilité du Data Engine et le choix du moteur de backtesting doivent être vérifiés avant implémentation.

## Démarrage
La frontière Python vers Financial Data Engine est disponible. Le dépôt `financial-data-engine-starter` doit être placé à côté de celui-ci ; `uv` l'installe en mode éditable depuis ce chemin local. Python 3.12 ou supérieur est nécessaire.

```bash
uv sync
uv run pytest -q
uv run python
```

```python
from portfolio_engine import data

data.search("VIX")                       # séries enregistrées
data.search_catalog("SPY")              # candidats, pas forcément enregistrés
data.metadata("CBOE_VIX")
data.get("CBOE_VIX", start="2020-01-01")
data.get_prices("CBOE_VIX")             # champs disponibles, parfois manquants

results = data.refresh(due_only=True)    # séries enregistrées à actualiser
failures = [r for r in results if r["status"] != "success"]
```

`refresh()` actualise toutes les séries enregistrées ; `refresh("CBOE_VIX")` limite l'appel à une série, et `refresh([...], full=True)` redemande l'historique disponible. `full=True` et `due_only=True` sont incompatibles. Consulter chaque résultat et `data.status()` : une série peut échouer alors que d'autres réussissent. L'actualisation utilise le réseau et les éventuelles clés configurées dans l'environnement ; elle n'est pas lancée automatiquement. `data.register_catalog(id)` enregistre explicitement un candidat mais ne le télécharge pas.

La base reste celle de Financial Data Engine : `~/.financial_data` par défaut, ou le dossier indiqué par `FINANCIAL_DATA_HOME`. Les lectures utilisent les données présentes ; elles ne garantissent ni leur fraîcheur, ni les droits, ni une performance totale. `data.get(..., as_of="AAAA-MM-JJ")` conserve les limites des clichés FRED décrites dans le contrat de données. Le code local de Financial Data Engine reste indépendant et peut évoluer sans changement de sa version : le fichier de verrouillage ne fige pas son contenu.

### Backtest Python et CLI

```python
from portfolio_engine.strategy_lab.backtest import run_backtest

result = run_backtest(
    {"MSCI_WORLD_NET_USD": 1.0}, "2020-01-01", "2024-12-31",
    currency="USD", benchmark="MSCI_WORLD_NET_USD", allow_index_proxy=True,
    fee_rate=0.0,
)
print(result.nav.tail(), result.transactions)
```

La même configuration peut être enregistrée en JSON et exécutée avec `uv run pe backtest config.json`. Le JSON contient les arguments nommés ci-dessus : `{"initial_weights":{"MSCI_WORLD_NET_USD":1.0},"start":"2020-01-01","end":"2024-12-31","currency":"USD","allow_index_proxy":true}`. La commande renvoie les historiques en JSON et un code non nul en cas d'erreur.

### Stratégies et disponibilité des signaux

`uv run pe strategies list` énumère les familles ; `uv run pe strategies describe sma` affiche ses paramètres et les options communes. Pour exécuter une stratégie, ajouter au JSON du backtest, par exemple :

```json
{
  "initial_weights": {"MSCI_WORLD_NET_USD": 1.0},
  "start": "2020-01-01", "end": "2024-12-31", "currency": "USD",
  "allow_index_proxy": true,
  "availability": "assumed_next_session",
  "strategy": {"name": "sma", "frequency": "monthly", "params": {"window": 50}}
}
```

Python utilise les mêmes arguments : `run_backtest(..., strategy={"name": "sma", "params": {"window": 50}}, availability="assumed_next_session")`. Les familles sont `buy_hold`, `equal_weight`, `fixed_allocation`, `sma`, `ema`, `absolute_momentum`, `relative_momentum`, `dual_momentum`, `volatility_targeting` et `leveraged_rotation`.

Les décisions sont prises quotidiennement ou à la première observation de chaque semaine, mois ou trimestre. Leurs poids sont exécutés à l'observation suivante, une seule fois. Les stratégies actives restent en espèces pendant l'initialisation. Par défaut, chaque décision utilise uniquement les observations jusqu'à la séance précédente ; `strategy.availability_lag` peut imposer un délai plus long. Cette hypothèse conservatrice **ne prouve pas** la date de publication historique et ne corrige pas les révisions. Les stratégies actives et les décisions manuelles exigent donc `availability="assumed_next_session"` et restent des recherches exploratoires, non point-in-time. Aucune option ne les présente comme historiquement vérifiées.

SMA et EMA comparent le premier actif à sa moyenne ; momentum absolu teste son rendement sur `window` séances ; momentum relatif choisit le meilleur actif ; Dual Momentum n'investit dans ce gagnant que si son rendement absolu dépasse `threshold`, avec `absolute_window` configurable. Volatility Targeting utilise la volatilité échantillonnale annualisée des rendements, plafonne l'allocation avec `max_allocation` et revient en espèces si la volatilité est nulle. Pour la rotation, les deux clés de `initial_weights` définissent dans l'ordre les ETF x1 et x2 ; les deux historiques doivent être réels et distincts. Le premier actif fournit le signal de momentum. La rotation exige les facteurs explicites 1 et 2, ainsi que les métadonnées Financial Data Engine `instrument_type="etf"`, `leverage_factor` et, pour le x2, `leverage_reset="daily"`. Si elles manquent, elle est bloquée : un indice proxy ne prouve pas l'existence d'un ETF à levier. Les facteurs d'exposition passés par `leverage` sont distincts des pondérations du capital.

Dans `strategy`, `max_weights`, `min_exposure` et `max_exposure` contrôlent les allocations cibles ; une contrainte impossible provoque une erreur. Les limites d'exposition exigent des facteurs `leverage` pour chaque actif. Elles s'appliquent aux décisions produites, pas à la phase d'initialisation en espèces des stratégies actives, et ne garantissent pas leur respect entre deux décisions lorsque les poids dérivent. Les paramètres `window`, `threshold`, `allocation`, `target_volatility` et `annualization` sont proposés selon la famille ; les paramètres non applicables sont refusés. Les fenêtres se calculent uniquement sur la période fournie : prévoir assez d'historique pour l'initialisation.

L'allocation initiale d'un backtest sans stratégie active est supposée connue avant la première séance et exécutée à sa clôture. `decisions={"2024-01-03": {"ASSET_A": 0.2, "ASSET_B": 0.8}}` indique des poids décidés à cette clôture, exécutés à la clôture de la séance suivante ; ces décisions manuelles exigent aussi `availability="assumed_next_session"`. Le calcul et la disponibilité du signal restent sous la responsabilité de l'appelant. `rebalance="monthly"`, `"quarterly"` ou `"yearly"` restaure les poids initiaux à la séance suivant la dernière observation de la période ; une collision avec une décision explicite est refusée. Le résidu de poids est de la trésorerie non rémunérée.

`fee_rate` est un coût proportionnel à chaque achat et vente, zéro par défaut ; les parts fractionnaires sont permises. `leverage={"ASSET_A": 1, "ASSET_B": 2}` précise le facteur d'exposition de chaque actif et ne modifie pas ses rendements. Sans facteurs explicites pour tous les actifs, l'exposition n'est pas calculée. Pour une exposition actions, préciser par exemple zéro pour un actif sans exposition actions. Le résultat contient NAV, liquidités, positions, poids effectifs, transactions et commissions, exposition, benchmark et hypothèses. Le benchmark est un indice normalisé sans frais ; il ne constitue pas une simulation de portefeuille investissable.

Les données doivent avoir la même devise, des niveaux quotidiens en rendement total documentés et des dates strictement communes ; tout trou est refusé. Les transactions sur ces niveaux et leurs quantités sont des simulations : des niveaux ajustés ne sont pas nécessairement des prix ou des nombres de parts négociables. Aucun change, distribution séparée, spread, slippage, impôt ou financement n'est calculé. Les indices ne sont admis qu'avec `allow_index_proxy=True` et restent des proxys non négociables, pas des prix d'exécution réels. Les lectures courantes peuvent être révisées ; aucun traitement point-in-time des signaux n'est fourni. L'empreinte des entrées permet de détecter un changement dans le même environnement, mais ne sauvegarde pas un instantané reproductible.

### Performance Analytics

```python
from portfolio_engine.strategy_lab.analytics import analyze, compare

analysis = analyze(result, risk_free=0.0, annualization=252, rolling_window=63)
print(analysis.metrics, analysis.monthly_returns)
comparison = compare({"strategie_a": result, "strategie_b": another_result})
```

`analyze` fournit métriques, base 100, drawdown, rendements par mois et année, volatilité et Sharpe glissants, allocations, exposition et benchmark éventuel. Les statistiques relatives incluent tracking error, information ratio, bêta et alpha arithmétique annualisé. `compare(..., benchmark_runs={"reference": benchmark_result})` compare aussi chaque stratégie aux références fournies, en conservant leurs métadonnées respectives. Les séries doivent avoir exactement les mêmes dates de séance et la même devise ; aucun remplissage ni alignement implicite n'est effectué. Deux copies d'un benchmark de même identifiant doivent être identiques.

Depuis la CLI, `uv run pe analytics comparaison.json` accepte `{"runs":{"nom":{...configuration du backtest...}},"benchmarks":{"nom":{...configuration du backtest...}},"risk_free":0.0,"annualization":252,"rolling_window":63}`. `benchmarks` est facultatif ; chaque configuration utilise les mêmes arguments que `pe backtest`. La sortie JSON inclut les métriques, séries et provenances de chaque run.

Les frais initiaux sont inclus dans la performance totale, le CAGR, le drawdown et les rendements calendaires. Les ratios de risque périodiques commencent entre la première et la deuxième valorisation : le coût initial, survenu sans période de rendement observée, n'y est pas ajouté comme fausse séance. CAGR utilise ACT/365,25 ; volatilité et Sharpe utilisent l'écart-type échantillonnal et le facteur d'annualisation indiqué. Sortino emploie la racine de la moyenne des carrés des rendements excédentaires négatifs, annualisée. Le taux sans risque annuel est composé à la fréquence déclarée. Une mesure indéfinie est `null`, sans arrondi silencieux.

Le turnover est la demi-somme des variations absolues de poids avant/après transaction, trésorerie incluse. Le premier jour de transactions est compté séparément comme initialisation et exclu du turnover et des dates d'arbitrage. Les commissions sont celles du moteur et ne sont pas déduites une seconde fois. Les métadonnées et avertissements du backtest sont propagés. Les dates communes et l'absence de valeurs nulles sont vérifiées ; faute de calendrier boursier fiable dans la source, une séance entièrement absente de tous les runs ne peut pas être détectée automatiquement.

### Portfolio Optimizer

```python
from portfolio_engine.strategy_lab.optimization import optimize, historical_backtest
from portfolio_engine.strategy_lab.analytics import analyze

assets = ["MSCI_WORLD_NET_USD", "MSCI_WORLD_VALUE_NET_USD", "MSCI_WORLD_GROWTH_NET_USD"]
allocation = optimize(assets, "2020-01-01", "2024-12-31", currency="USD",
                      method="min_variance", allow_index_proxy=True)
history = historical_backtest(assets, "2020-01-01", "2024-12-31", currency="USD",
                              method="min_variance", lookback=126,
                              availability="assumed_next_session", allow_index_proxy=True)
print(allocation.weights, allocation.risk_contributions, analyze(history).metrics)
```

`uv run pe optimize config.json` utilise les mêmes arguments, avec `"mode":"single"` ou `"mode":"historical"`. Exemple de fichier :

```json
{"mode":"single", "assets":["MSCI_WORLD_NET_USD", "MSCI_WORLD_VALUE_NET_USD"],
 "start":"2020-01-01", "end":"2024-12-31", "currency":"USD",
 "method":"min_variance", "allow_index_proxy":true, "frontier_size":3}
```

Les méthodes sont `equal_weight`, `min_variance`, `markowitz`, `max_sharpe`, `risk_parity`, `hrp`, `max_diversification` et `min_cvar`. `frontier_size` (minimum variance seulement) renvoie les points de la frontière ; les contributions au risque sont annualisées et leur somme vaut la volatilité estimée. Les estimations utilisent rendements simples, moyenne arithmétique et covariance empirique Skfolio ; annualisation configurable, 252 par défaut. Markowitz maximise moyenne moins `risk_aversion` fois variance ; CVaR utilise `cvar_confidence` (0,95 par défaut). Le taux sans risque est annuel et converti pour maximum Sharpe. Les estimations ponctuelles sont descriptives **en échantillon**.

Les bornes `min_weights` et `max_weights` sont des scalaires ou dictionnaires par actif ; elles s'appliquent aux parts de capital, avec budget total 100 % et sans vente à découvert. `exposure_factors`, `min_exposure` et `max_exposure` définissent une exposition économique théorique, distincte des poids ; dans un backtest historique, `leverage` fournit les mêmes facteurs au moteur BT. Aucune dette ni position courte n'est simulée. Pour l'optimisation ponctuelle, `previous_weights` et `max_turnover` limitent la demi-somme des changements de poids pour minimum variance, Markowitz et CVaR. Les autres méthodes refusent cette combinaison ; équipondération et HRP vérifient les contraintes d'exposition après calcul et échouent si elles ne sont pas satisfaites. Une frontière avec limite de turnover est refusée. Les solutions signalées comme imprécises par le solveur sont refusées.

En mode historique, la première allocation attend `lookback` rendements ; à chaque décision mensuelle, trimestrielle ou annuelle, l'estimation s'arrête à la séance précédente et BT exécute à la séance suivante. La trésorerie reste non investie pendant l'initialisation. Les contraintes de turnover historique sont refusées : le moteur devrait connaître les poids effectifs avant chaque transaction, et non réutiliser les dernières cibles. Le mode historique exige `availability="assumed_next_session"` et reste exploratoire, non point-in-time. Les données sont vérifiées avant et après optimisation pour détecter une modification pendant le run, mais aucun instantané des données n'est sauvegardé. Les résultats historiques ne prouvent ni robustesse ni performance hors échantillon.

### Recherche de paramètres de stratégie

`search_strategies` utilise les backtests BT et Performance Analytics existants. La grille évalue toutes les combinaisons ; `method="optuna"`, avec `n_trials` et `seed`, utilise un échantillonneur TPE séquentiel. Exemple de fichier `recherche.json` pour `uv run pe strategy-search recherche.json` :

```json
{
  "base_config": {"initial_weights":{"MSCI_WORLD_NET_USD":1}, "currency":"USD",
    "allow_index_proxy":true, "availability":"assumed_next_session",
    "strategy":{"name":"sma", "frequency":"monthly"}},
  "space": {"strategy.params.window":[20,40,80]},
  "periods": {"research":["2020-01-01","2021-12-31"],
    "validation":["2022-01-01","2023-12-31"], "test":["2024-01-01","2024-12-31"]},
  "objectives":["sharpe","max_drawdown"]
}
```

En Python : `search_strategies(base_config, space, periods, objectives=[...])`. Les clés de l'espace peuvent viser `strategy.name`, `strategy.frequency`, `strategy.params.<paramètre>`, `initial_weights.<actif>` ou `rebalance`, avec une liste de valeurs scalaires par clé. L'univers et les périodes ne sont pas des paramètres de recherche. Les combinaisons impossibles sont conservées comme échecs, sans correction silencieuse.

Objectifs : `cagr`, `sharpe`, `sortino`, `calmar`, `max_drawdown` (négatif, maximisé), `turnover`, `turnover_annualized`, `rebalance_dates` et `rebalance_dates_annualized` (minimisés). `constraints` accepte des règles comme `{"metric":"max_drawdown","op":">=","value":-0.3}` ; elles sont vérifiées en recherche et validation. Les expositions minimales ou maximales réalisées peuvent aussi être contraintes avec `min_exposure` / `max_exposure` lorsque les facteurs sont renseignés.

Chaque période redémarre en trésorerie, sans historique préalable pour initialiser les indicateurs. Parmi les essais admissibles, le front de Pareto est établi sur la validation ; la sélection privilégie ensuite le meilleur pire rang entre objectifs et périodes de recherche/validation, avec l'identifiant pour départager. Optuna utilise aussi la validation pour proposer les essais : elle sert donc à la sélection, pas à une estimation indépendante. Le test final est exécuté une seule fois après la sélection et ne modifie jamais celle-ci. Les résultats comprennent tous les essais et erreurs, les paramètres, métriques, avertissements et empreintes, les rangs, le front, les cellules pour heatmaps et les médianes de sensibilité. Les contraintes du test final sont rapportées sans nouvelle sélection. Rediriger le JSON dans un fichier pour conserver l'étude ; le système ne met pas le test final en quarantaine entre études répétées.

Les données courantes restent exploratoires, non point-in-time, et une étude ne devient pas robuste simplement parce qu'elle obtient le meilleur rang. Sur ce Mac, une grille réelle de trois fenêtres SMA et sept backtests a pris environ 0,7 s ; quatre essais Optuna ont pris environ 0,9 s sur les mêmes périodes. Il s'agit d'une mesure ponctuelle, pas d'un benchmark comparatif ; Optuna peut répéter une combinaison et ses premiers essais servent à l'initialisation du modèle.

## Documentation
| Document | Usage |
|---|---|
| [AGENTS.md](AGENTS.md) | Instructions générales pour les agents ; à lire en premier |
| [Architecture](docs/architecture.md) | Frontières techniques, interfaces, organisation du code |
| [Conventions financières](docs/financial-conventions.md) | Règles de calcul, simulation et validation |
| [Contrat de données](docs/data-contract.md) | Intégration et vérification du Financial Data Engine |
| [Roadmap](docs/roadmap.md) | Vision, priorités et critères de livraison |
| [Références](docs/references.md) | Projets open source et critères de réutilisation |

Les exemples exécutables et les schémas générés compléteront ces documents au fur et à mesure. Ne pas créer de documentation redondante.

### Validation et robustesse

`uv run pe validate validation.json` ou `validation.validate_strategy(**config)` accepte les mêmes `base_config`, `space` et `periods` que `strategy-search`. Ajouter ces options au niveau supérieur selon l'étude :

| Option | Exemple et usage |
|---|---|
| `search` | `{"objectives":["cagr","max_drawdown"]}` transmet les options au Strategy Optimizer. |
| `walk_forward` | `{"train_size":252,"validation_size":126,"test_size":63,"expanding":true}` fixe les tailles en séances. Chaque fenêtre sélectionne sur deux segments passés, puis évalue sur un segment suivant dans la période de validation. Les fenêtres fixes utilisent `expanding:false`. |
| `label_horizon`, `embargo` | Suppriment respectivement les observations terminales potentiellement chevauchantes et ajoutent un tampon, en séances. Les deux sont nuls par défaut. En walk-forward, le tampon espace aussi les évaluations. Chaque entraînement est exclusivement antérieur à son évaluation. |
| `stress_periods`, `subperiods` | Dictionnaires `{"nom":["AAAA-MM-JJ","AAAA-MM-JJ"]}` à l'intérieur d'une période de développement, pour rejouer la règle retenue et produire métriques, base 100 et drawdown. |
| `sensitivity` | `{"fee_rates":[0,0.001],"frequencies":["monthly","quarterly"]}` rejoue le produit des scénarios sur la validation. L'étude fournit également les médianes par valeur et les essais qui diffèrent du choix par un seul paramètre. |
| `bootstrap` | `{"block_size":10,"simulations":500,"seed":0}` simule des trajectoires en rééchantillonnant des blocs circulaires de rendements réalisés. Renvoie quantiles par horizon et distribution terminale. Les blocs conservent une dépendance locale et supposent un historique représentatif. |
| `selection_diagnostics` | `{"complete_cohort":true,"n_blocks":8}` demande le PBO CSCV si la grille entière, préétablie, fournit des séries distinctes et synchronisées. DSR exige aussi `dsr_assumptions:true`, réservé à des rendements approximativement indépendants et un nombre d'essais défendable. FFN utilise le nombre brut de variantes et le gagnant par Sharpe en recherche. Les diagnostics indéfinis indiquent leur motif. |
| `evaluate_final` | `true` évalue une seule fois la configuration retenue après les diagnostics. Par défaut, la période finale reste intacte. |

Pour une allocation réoptimisée avec Skfolio, utiliser `base_config.allocation_optimizer`, par exemple `{"method":"min_variance","lookback":63,"frequency":"monthly"}`, et scinder l'espace par `allocation_optimizer.method`, `allocation_optimizer.lookback` ou `allocation_optimizer.frequency`. Les clés de `initial_weights` fixent alors l'univers, tandis que Skfolio calcule les poids. Les options usuelles de devise, coûts, disponibilité et proxys s'appliquent.

Chaque simulation redémarre en trésorerie et traite son initialisation dans sa propre fenêtre. Les fenêtres walk-forward utilisent la chronologie des séances de développement, y compris les éventuelles séances intermédiaires entre recherche et validation. Un PBO CSCV mesure le biais de sélection et ne constitue pas un walk-forward. Les diagnostics de sélection sont refusés avec des labels chevauchants, une recherche adaptative ou une grille incomplète. Les sous-périodes, stress et variantes de frais restent descriptifs. Le module préserve les avertissements sur les données révisées ou les proxys et ne déclare aucun résultat scientifiquement validé. La protection du test final entre plusieurs appels dépend du protocole de recherche.

### Registre des expériences

Ajouter `--save --name "Étude SMA"` à `pe backtest`, `pe analytics`, `pe optimize`, `pe strategy-search` ou `pe validate` pour conserver le résultat et obtenir son identifiant. `pe strategy config.json --name "SMA mensuelle"` conserve une configuration à réutiliser. Les commandes usuelles de calcul gardent leur sortie sans enregistrement lorsqu'on omet `--save`.

```bash
uv run pe experiments list --kind validate --query SMA --since 2026-11-01
uv run pe experiments show ID
uv run pe experiments compare ID_A ID_B
uv run pe experiments export ID --output experience.json
uv run pe experiments rerun ID
uv run pe experiments delete ID
```

En Python, utiliser `ExperimentStore` depuis `portfolio_engine.strategy_lab.runs`. `store.run(kind, config, name=...)` exécute et enregistre. `store.save(kind, config, result, name=...)` conserve une sortie du moteur déjà calculée, avec les versions du processus qui l'enregistre. `list`, `get`, `compare`, `export`, `rerun` et `delete` partagent le même registre avec la CLI. Une comparaison restitue les résumés stockés et leur contexte, sans classement entre périodes. `get` restitue aussi les séries et les essais rejetés sans recalcul.

Le fichier par défaut est `~/.portfolio_engine/experiments.db`. `PORTFOLIO_ENGINE_EXPERIMENTS_DB` permet de choisir un autre fichier commun à Python et à la CLI. Les résultats dérivés sont compressés dans SQLite et supprimés avec leur enregistrement. Les exports JSON restent des copies distinctes. Un échec fatal du moteur ne crée pas de ligne de résultat, tandis que les essais rejetés retournés par un moteur restent dans l'expérience.

Une relance crée un nouveau résultat lié à l'original et utilise les données actuellement accessibles. Les versions des paquets, empreintes du code local et empreintes d'entrée disponibles accompagnent le résultat. Le contrôle distingue les entrées observées, les versions et la sortie enregistrée, en ignorant le temps d'exécution pour cette dernière. Le registre ne conserve aucun instantané des prix et une concordance ne garantit pas de retrouver les mêmes données plus tard. Relancer une étude peut réévaluer son test final si sa configuration le demande.
