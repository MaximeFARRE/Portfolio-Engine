# Références open source et réutilisation

Catalogue de candidats, pas une liste d'installations. Les fonctionnalités et licences ci-dessous sont des indications issues de notre étude préalable ; vérifier le dépôt, la version et la licence exacte avant adoption ou copie. Ne pas confondre la version publique avec les éditions commerciales.

## Douze projets retenus
| Projet | Rôle potentiel | Décision initiale |
|---|---|---|
| [Fincept Terminal](https://github.com/Fincept-Corporation/FinceptTerminal) | Référence produit, architecture modulaire, scripts analytics/stratégies | Inspiration principale ; auditer le code et les licences AGPL/conditions applicables avant copie |
| [Awesome Quant](https://github.com/wilsonfreitas/awesome-quant) | Catalogue de bibliothèques | Recherche ponctuelle, pas une dépendance |
| [Machine Learning for Trading](https://github.com/stefan-jansen/machine-learning-for-trading) | Notebooks, signaux, méthodes, validation | Référence scientifique, exemples ciblés |
| [BT](https://github.com/pmorissette/bt) | Backtest d'allocation, rééquilibrage, stratégies composables | Premier candidat à valider |
| [FFN](https://github.com/pmorissette/ffn) | Statistiques financières, comparaison | Candidat prioritaire avec BT |
| [Skfolio](https://github.com/skfolio/skfolio) | Optimisation de poids, contraintes, validation croisée | Candidat principal pour allocation |
| [ML4T Diagnostic](https://github.com/ml4t/diagnostic) | Diagnostics, walk-forward, biais de sélection | Candidat prioritaire pour robustesse |
| [VectorBT](https://github.com/polakowo/vectorbt) | Backtests vectorisés et grilles de paramètres | Alternative/accélération ; vérifier Commons Clause et fonctions PRO |
| [ML4T Backtest](https://github.com/ml4t/backtest) | Simulation événementielle | Alternative ; vérifier FX, opérations sur titres, coûts |
| [Riskfolio-Lib](https://github.com/dcajasn/Riskfolio-Lib) | Optimisation et mesures de risque avancées | Complément si Skfolio insuffisant |
| [Microsoft Qlib](https://github.com/microsoft/qlib) | Pipeline de recherche ML et expérimentation | Référence future ; éviter doublon de couche données |
| [ML4T Skills](https://github.com/ml4t/skills) | Instructions spécialisées pour agents | Sélectionner et vérifier quelques skills utiles |

## Autres candidats, uniquement sur besoin
[Optuna](https://github.com/optuna/optuna) (recherche de paramètres), [QuantLib](https://github.com/lballabio/QuantLib) (obligations/dérivés), [QuantStats](https://github.com/ranaroussi/quantstats) (rapports), [PyPortfolioOpt](https://github.com/robertmartin8/PyPortfolioOpt) (alternative allocation), [TA-Lib](https://github.com/TA-Lib/ta-lib-python) (indicateurs), [Statsmodels](https://github.com/statsmodels/statsmodels) (économétrie), [ARCH](https://github.com/bashtage/arch) (volatilité), [Alphalens Reloaded](https://github.com/stefan-jansen/alphalens-reloaded) (facteurs). Écosystème ML4T : engineer, models, live et data à examiner si nécessaire ; ne pas intégrer de deuxième collecte.

## Méthode de sélection
1. Définir le besoin et vérifier si les dépendances actuelles le satisfont.
2. Examiner API, code utile, tests, maintenance, dépendances transitives, licence et compatibilité (Python et macOS ARM, notamment).
3. Exécuter les cas de référence indépendants sur les candidats réellement pertinents, puis des historiques issus de Data Engine. Comparer précision, temps, mémoire, simplicité d'intégration et limites. Ne pas inventer de benchmark.
4. Privilégier une API publique existante plutôt qu'un fork ou une copie de code. Si réutilisation directe, conserver attribution, licence, provenance (URL, commit, chemin) et documenter les obligations de redistribution.
5. Choisir une implémentation de référence par capacité. Ne conserver un second moteur que pour un besoin distinct ou une vérification démontrée ; éviter deux chemins de production équivalents.

## Skills pour les agents
Examiner les skills ML4T existants sur backtesting, prévention des fuites, walk-forward, sensibilité, mesures de risque, coûts et correction des essais multiples. Vérifier noms, contenu, licences et mécanisme de découverte de Codex à la version utilisée. Installer uniquement les skills sélectionnés dans l'emplacement supporté (par exemple `.agents/skills/` si confirmé). Ne pas recopier toutes leurs instructions dans AGENTS.md ; les charger sur demande. Appliquer la même démarche aux skills START/RESCUE de Vibe Coding Reference lorsque disponibles et utiles.

## Décisions d'adoption
Consigner ici uniquement les décisions prises après vérification : composant, version/commit, raison, alternative écartée, test effectué, limites et licence. Les versions installées restent dans le manifeste et le fichier de verrouillage ; ne pas les maintenir manuellement en double.

Contrôle du 25 novembre 2026 : BT 1.4.1 et FFN 1.4.1, licences MIT, installés uniquement dans un environnement temporaire Python 3.12 sur macOS ARM. Le test d'audit est conservé dans l'archive locale V1, sous `tests/test_v2_foundations_audit.py` ; son exécution nécessite pytest, bt, ffn et l'installation locale de Financial Data Engine. Buy & Hold 100 → 110 → 99 : -1 % et drawdown -10 % ; allocation 50/50 après hausse de 20 % d'un actif : NAV +10 % et poids 60/110 ; rééquilibrage sans frais : 50/50 ; frais de 1 % à l'achat initial : NAV 1 000 000 / 1,01. L'utilisation de fractions de parts est explicite.

BT est un candidat pour l'allocation, pas encore un moteur adopté : ses algorithmes peuvent exécuter aux prix de la même date, il faut imposer et tester le décalage décision/exécution. Les cas de coûts de rééquilibrage, absence de prix, FX, distributions, levier, disponibilité macro et historiques réels restent à qualifier. FFN donne le bon drawdown sur cet exemple ; ses autres conventions, notamment annualisation et Sharpe, restent à comparer. Sa dépendance transitive et ses fonctions non utilisées doivent être évaluées face à des calculs simples existants.

Skfolio reste candidat à l'optimisation, séparée du moteur : licence BSD-3, dépendances et solveurs supplémentaires, aucun test d'optimisation ici. Les essais complémentaires de moteurs et la décision prise ensuite sont décrits ci-dessous.

### Choix du moteur de backtest — 25 novembre 2026

- **BT 1.4.1, MIT : retenu.** API centrée sur allocations, rééquilibrages et historique des positions. Les cas analytiques du dépôt couvrent notamment dérive, rotation et frais. Sa réallocation standard a produit une trésorerie négative sur une rotation avec commissions : l'intégration calcule les quantités compatibles avec les coûts, vend d'abord, puis délègue transactions et comptabilité à BT. Elle décale les décisions à la prochaine observation. BT installe aussi FFN, SciPy, scikit-learn et Matplotlib.
- **VectorBT 1.2.1, Apache-2.0 avec Commons Clause : non retenu à ce stade.** Le cas 100 → 110 → 99 a reproduit les NAV attendues. Son modèle vectorisé est intéressant pour les grandes grilles, mais sa licence restreint certains usages commerciaux et son intégration n'a pas été qualifiée sur les rotations et frais. Premier appel mesuré à 6,8 s avec compilation ; ce chiffre n'est pas comparable au temps d'un autre scénario.
- **ML4T Backtest 0.2.0, MIT : non retenu à ce stade.** L'exemple officiel synthétique a produit les deux transactions et la NAV finale 100 030 attendues. Son approche événementielle et ses modes d'exécution sont utiles, mais l'intégration des poids nécessite plus de configuration ; FX et opérations sur titres ne sont pas validés ici. Pas de comparaison analytique complète des trois moteurs ni de mesure comparative de mémoire.
- **Fincept Terminal : référence produit, pas de code copié.** Son [adaptateur BT](https://github.com/Fincept-Corporation/FinceptTerminal/blob/main/fincept-qt/scripts/Analytics/backtesting/bt/bt_engine.py) distingue les signaux, simulés par son moteur partagé, des allocations, exécutables par BT à la clôture suivante ; il traite les calendriers et coûts dans une infrastructure plus large. Le guide décrit des environnements de dépendances dédiés ; les conditions de sa licence doivent être examinées avant toute réutilisation. **Machine Learning for Trading :** ses [cas ETF](https://github.com/stefan-jansen/machine-learning-for-trading/blob/main/case_studies/etfs/14_backtest.py) distinguent validation et test final et documentent cadence et coûts ; ils ne remplacent pas les conventions de simulation ici.

La comparaison n'établit pas un classement de performance. L'exemple réel MSCI World 2020–2024 a traité 1 305 observations en environ 0,1 s sur ce Mac, hors comparaison contrôlée ; il s'agit d'un indice proxy, pas d'un ETF négociable.

### Indicateurs de stratégie

Les indicateurs SMA, EMA, momentum et volatilité de Financial Data Engine sont réutilisés directement. BT reste l'unique moteur d'exécution. [ML4T Engineer](https://github.com/ml4t/engineer/blob/main/api.yaml) et [VectorBT](https://vectorbt.dev/api/indicators/basic/) proposent aussi des indicateurs, mais leur ajout dupliquerait ces calculs ; ils ne sont pas installés. Les [exemples Fincept](https://github.com/Fincept-Corporation/FinceptTerminal/blob/main/fincept-qt/scripts/Analytics/backtesting/bt/bt_strategies.py) illustrent notamment Dual Momentum et les allocations périodiques. [Machine Learning for Trading](https://github.com/stefan-jansen/machine-learning-for-trading/blob/main/08_financial_features/01_price_volume_features.py) souligne l'ordre chronologique et les risques de fuite. Aucun code de ces projets n'est copié.

### Analyse de performance

FFN 1.4.1, déjà installé par BT et désormais dépendance explicite, fournit les rendements, drawdowns, Sharpe et Sortino ; les entrées sont contrôlées avant ses fonctions qui peuvent remplir des valeurs manquantes. [QuantStats](https://github.com/ranaroussi/quantstats), [ML4T Diagnostic](https://github.com/ml4t/diagnostic) et les rapports Fincept ont été examinés comme références, sans ajouter des calculs concurrents. Les conventions propres au projet, les comparaisons, les séries glissantes et le turnover sont implémentés dans le module commun et testés indépendamment.

Avec Pandas 3, BT appelle FFN `infer_freq`, qui émet un avertissement sur le type de retour prévu dans une future version de Pandas. Les tests actuels réussissent ; aucun filtre global ni modification de bibliothèque tierce n'est appliqué. La compatibilité avec cette future version doit être vérifiée avant mise à niveau.

### Optimisation de portefeuille

Skfolio 1.12.8, licence BSD-3-Clause, fournit les huit méthodes d'allocation et la frontière efficiente. Sa contrainte native `max_turnover` est par actif ; la limite globale de ce projet utilise CVXPY pour les méthodes convexes compatibles et la demi-somme des changements de poids, avec contrôle du résultat. Riskfolio-Lib et PyPortfolioOpt ne sont pas ajoutés : les méthodes examinées sont déjà disponibles dans Skfolio. Les contributions au risque utilisent la covariance estimée par le modèle ; le résultat inclut les hypothèses et contraintes. CVaR utilise le solveur linéaire SciPy ; les solutions signalées comme imprécises sont refusées. Les réoptimisations historiques délèguent l'exécution à BT et l'analyse à Performance Analytics.

### Recherche de paramètres

[Optuna](https://optuna.readthedocs.io/en/stable/faq.html) 4.9.0 est utilisé pour TPE mono- et multi-objectifs, séquentiel et avec graine explicite ; une grille standard couvre les espaces exhaustifs. VectorBT n'est pas ajouté comme second moteur. Les composants de [Fincept](https://github.com/Fincept-Corporation/FinceptTerminal/blob/main/fincept-qt/scripts/Analytics/backtesting/bt/bt_provider.py) distinguent recherche et walk-forward ; [Machine Learning for Trading](https://github.com/stefan-jansen/machine-learning-for-trading/blob/main/docs/running-notebooks.md) distingue sélection et test final. Le calcul reste délégué à BT et Performance Analytics ; aucun code de ces projets n'est copié.

### Validation scientifique

Les guides ML4T sur [walk-forward](https://github.com/ml4t/skills/blob/main/validation/walk-forward-cv/SKILL.md), [purge et embargo](https://github.com/ml4t/skills/blob/main/validation/purging-embargo/SKILL.md) et [sensibilité](https://github.com/ml4t/skills/blob/main/backtest/sensitivity-analysis/SKILL.md), ainsi que le [chapitre sur les tests multiples](https://github.com/stefan-jansen/machine-learning-for-trading/blob/main/07_defining_the_learning_task/07_multiple_testing.py), ont guidé le protocole. ML4T Diagnostic offre ces diagnostics et des outils plus larges. FFN fournit déjà le DSR et le PBO conformément aux références de [Bailey et López de Prado](https://davidhbailey.com/dhbpapers/deflated-sharpe.pdf) et de [Bailey et al.](https://doi.org/10.21314/JCF.2016.322). Le module utilise ces implémentations existantes et NumPy pour le bootstrap circulaire, sans dépendance supplémentaire.

### Registre des expériences

Le [recorder Qlib](https://qlib.readthedocs.io/en/stable/component/recorder.html) s'appuie sur MLflow pour ses artefacts et métriques. Le [stockage Optuna](https://optuna.readthedocs.io/en/stable/tutorial/20_recipes/001_rdb.html) conserve les essais d'une étude, avec une reprise distincte de l'état du sampler. Le registre local reprend l'idée d'un catalogue SQLite du [run log ML4T](https://github.com/stefan-jansen/machine-learning-for-trading/tree/main/case_studies), pour toutes les sorties des moteurs V2. Les essais réels de taille courante tenaient dans SQLite avec compression JSON. Aucun autre moteur de stockage n'est requis pour ce périmètre.
