# Conventions financières et validation

Ces conventions s'appliquent à toutes les interfaces. Une nouvelle convention explicite doit être testée et enregistrée dans les paramètres du run.

## Simulation
- Le signal utilise uniquement les informations disponibles à sa date de décision. Exécuter au premier prix admissible après disponibilité du signal (par défaut prochaine séance/prix disponible selon les données). Ne pas utiliser la clôture qui vient de produire le signal comme prix d'exécution sans justification temporelle.
- Distinguer allocation cible et allocation effective. Entre rééquilibrages, les poids dérivent avec les actifs. Comptabiliser trésorerie, frais et transactions ; ne pas rééquilibrer implicitement tous les jours.
- V1 : allocation long-only d'actifs et ETF, y compris ETF à levier. Vente à découvert, marge, options et ordres intraday hors périmètre initial. Ne pas traiter une exposition économique de 200 % comme un poids du capital de 200 %.
- Exemple : 20 % en ETF x1 et 80 % en ETF x2 donnent une exposition actions théorique de 180 %, pour 100 % de capital investi. Levier quotidien, dépendance au chemin et frais réels doivent être respectés. Ne pas multiplier simplement le rendement de toute une période par deux.
- Frais de transaction, slippage, financement et frais de gestion sont paramétrables lorsqu'applicables ; ne pas déduire deux fois un coût déjà incorporé dans une série. Un run à coûts nuls doit l'afficher.
- Préciser devise de référence, conversions FX, nature des séries (prix, total return, NAV), distributions et calendriers. Comparer stratégie et benchmark sur une période et une base cohérentes.
- Si une contrainte est impossible à satisfaire, signaler l'infaisabilité. Ne pas corriger silencieusement les poids. Les contraintes de décision ne garantissent pas leur respect entre décisions ; afficher les expositions effectives.

## Statistiques
| Mesure | Convention |
|---|---|
| CAGR | `(NAV_fin / NAV_début) ** (1 / années) - 1`, durée calendaire explicite |
| Volatilité | Écart-type échantillonnal des rendements périodiques × racine du facteur d'annualisation |
| Sharpe | Moyenne des rendements excédentaires périodiques / écart-type × racine du facteur d'annualisation ; taux sans risque annuel configurable, 0 % par défaut pour nos recherches |
| Drawdown | `NAV / max_historique(NAV) - 1` ; max drawdown = minimum, signe négatif |
| Calmar | CAGR / valeur absolue du max drawdown |
| Arbitrages | Nombre de dates avec transactions effectives, annualisé sur la durée ; distinguer initialisation, nombre d'ordres et turnover |
| Turnover | Demi-somme des variations absolues des poids exécutés par rapport aux poids avant échange, trésorerie incluse et convention indiquée |

Facteur d'annualisation déclaré (ex. 252 quotidien de marché, 12 mensuel), taux sans risque converti à la fréquence ; pas de ratio défini si dénominateur nul ou données insuffisantes. Préciser les conventions de Sortino, VaR/CVaR, alpha et bêta lors de leur implémentation. Les bibliothèques doivent être vérifiées contre des calculs indépendants : leurs valeurs par défaut ne font pas foi.

## Recherche et optimisation
- Distinguer optimisation d'allocation (poids) et de paramètres (fenêtres, seuils, règles). Autoriser objectifs et contraintes configurables, y compris CAGR, Sharpe, drawdown, exposition et turnover.
- Préenregistrer univers, hypothèses, espace de recherche et critère de sélection pour toute étude revendiquant une validation hors échantillon.
- Séparer apprentissage, sélection/validation et test final. Walk-forward avec entraînement exclusivement passé, purge/embargo lorsqu'il existe des observations ou cibles qui se chevauchent. Le test final n'est pas réutilisé pour ajuster la stratégie ; après consultation et retuning, il ne s'agit plus d'un test indépendant.
- Conserver tous les essais pertinents, pas seulement les gagnants. Examiner sensibilité, stabilité des paramètres, sous-périodes, crises, coûts et comparaison aux benchmarks simples. Deflated Sharpe Ratio/PBO et autres diagnostics seulement si les hypothèses et données nécessaires sont satisfaites.
- Les résultats historiques sont des simulations, pas des prévisions. Distinguer exploration, validation et suivi réel ; pas de label « robuste » sans preuves ni limites.

## Cas d'usage initial (non global)
Études ETF World/S&P/Nasdaq x1/x2 : exposition actions économique minimale 70 %, plafond jusqu'à 200 % selon profil, viser 10–15 dates d'arbitrage par an en moyenne, benchmark adapté et Sharpe à taux zéro. Ces valeurs sont des configurations de recherche, pas des contraintes universelles de l'application. Les portefeuilles prudents et passifs doivent rester possibles. Pas de délai minimum artificiel entre transactions.

## Tests de référence indispensables
| Test | Résultat/contrôle attendu |
|---|---|
| Buy & Hold, prix 100 → 110 → 99 | Rendement total -1 % sans coûts, max drawdown -10 % |
| Allocation fixe 50/50, A +20 %, B 0 % | NAV +10 %, poids dérivés 60/110 et 50/110 avant arbitrage |
| Rééquilibrage 50/50 sur ces actifs | Poids restaurés, transaction et coût correctement comptabilisés |
| ETF x1/x2 | Exposition distincte du capital ; respect du reset et des séries réelles |
| Signal à la clôture / macro publié après t | Impossible d'exécuter ou d'utiliser l'information avant disponibilité |
| Calendriers, prix absents et FX | Pas de prix inventé ; politique et conversions vérifiables |
| Coûts et trésorerie | NAV nette et positions réconciliées, aucune double déduction |
| Walk-forward | Pas de données futures, test final isolé, essais historisés |

Comparer les cas analytiques à chaque moteur candidat, puis des séries historiques réelles. Les résultats V1 ne sont qu'un repère, jamais une vérité de référence. Tester également les entrées invalides et l'identité des résultats obtenus via les différentes interfaces.
