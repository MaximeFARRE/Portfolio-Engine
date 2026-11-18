# Trois profils passifs — essai MCP du 15 novembre 2026

Les trois allocations du document `presentation_3_profils.pdf` sont enregistrées
dans le registre local de stratégies, sous forme déclarative. Aucune pondération
du document n'a été ajoutée au code de l'application. Les historiques, créations,
validations, backtests, comparaisons et consultations de résultats ont été effectués
avec les outils MCP Portfolio-Engine.

## Configurations enregistrées

| Actif | Équilibré | Dynamique | Agressif |
|---|---:|---:|---:|
| SPY | 15 % | 15 % | — |
| QQQ | — | 15 % | 20 % |
| MDY | 5 % | 5 % | 10 % |
| EFA | 15 % | 15 % | 20 % |
| EEM | 10 % | 10 % | 15 % |
| SSO | — | — | 20 % |
| GLD | 15 % | 20 % | 10 % |
| IEF | 25 % | 12 % | — |
| TLT | 15 % | 8 % | 5 % |

- Équilibré : `STRAT-00012`, résultat de référence `EXP-00008`.
- Dynamique : `STRAT-00013`, résultat de référence `EXP-00009`.
- Agressif : `STRAT-00014`, résultat de référence `EXP-00010`.
- Témoin 70 % SPY / 30 % EFA : `STRAT-00015`, `EXP-00011`.
- Témoin SPY : `STRAT-00016`, `EXP-00012`.

Allocation `fixed_allocation`, rééquilibrage `annual`, aucun signal, aucun
overlay ni optimisation. Les configurations relues par MCP correspondent aux
pondérations du document et toutes les allocations cibles sauvegardées ont été
vérifiées. Les noms portent explicitement la mention USD.

## Hypothèses et résultats

Historique commun : **21 juin 2006 au 13 novembre 2026**, 5 133 observations.
Premier achat au cours de clôture du 22 juin 2006 ; rééquilibrages après le dernier
cours disponible de chaque année, à la clôture suivante. La borne `end` du MCP
est exclusive : l'appel utilise `2026-11-14`.

Capital initial : **10 000 USD**. Frais de transaction : 5 points de base par
ordre, slippage : 5 points de base supplémentaires. Pas de versements, fiscalité,
frais de gestion additionnels, emprunt du portefeuille ou conversion EUR/USD.
Les frais internes des ETF et le financement du levier SSO restent incorporés
dans leurs cours réels. Dividendes réinvestis ; unités fractionnaires ajustées
des splits. Sharpe calculé avec taux sans risque nul ; volatilité annualisée sur
252 séances ; CAGR sur la durée calendaire.

| Profil / témoin | Capital final USD | CAGR | Volatilité | Baisse maximale | Sharpe |
|---|---:|---:|---:|---:|---:|
| Équilibré | 40 420,03 | 7,09 % | 9,42 % | −23,57 % | 0,7752 |
| Dynamique | 62 111,29 | 9,37 % | 12,44 % | −32,89 % | 0,7832 |
| Agressif | 90 282,78 | 11,39 % | 20,47 % | −56,14 % | 0,6305 |
| 70 % SPY / 30 % EFA | 65 133,44 | 9,62 % | 19,41 % | −56,79 % | 0,5713 |
| SPY | 87 713,68 | 11,23 % | 19,33 % | −55,20 % | 0,6483 |

Il s'agit de résultats historiques descriptifs sur les allocations fournies,
sans sélection de paramètres. La période n'est pas qualifiée de hors échantillon.
Le profil Dynamique réduit les pertes historiques, mais ne dépasse pas le témoin
70/30 en rendement sur cette fenêtre. L'Agressif dépasse légèrement SPY en CAGR,
avec une volatilité et une baisse maximale supérieures.

Sensibilité exécutée par MCP à **25 pb de frais + 25 pb de slippage** : CAGR
Équilibré 7,03 %, Dynamique 9,30 %, Agressif 11,32 % (`EXP-00013` à `EXP-00015`).
Cette faible sensibilité ne prouve pas la robustesse à d'autres périodes ou régimes.

L'épisode de baisse maximale de l'Équilibré commence en mai 2008 ; celui du
Dynamique et de l'Agressif en octobre 2007. Le retour au précédent sommet de
l'Agressif n'intervient qu'en février 2011. L'Équilibré subit également environ
−22,97 % entre son sommet de novembre 2021 et son creux d'octobre 2022.

## Écarts et limites du document

1. Un historique réel complet commençant début 2004 est impossible avec ces ETF :
   [GLD débute le 18 novembre 2004](https://www.spdrgoldshares.com/usa/gld/) et
   [SSO est lancé en juin 2006](https://www.proshares.com/our-etfs/leveraged-and-inverse/sso).
   Le document ne décrit pas ses éventuelles séries de substitution. Aucun
   historique synthétique n'a été inventé ici.
2. Le mélange 70 % SPY / 30 % EFA est un témoin composite, pas l'indice MSCI World.
3. Les résultats obtenus sont en USD. Les euros affichés dans le document ne sont
   pas reproductibles sans préciser le change et son traitement.
4. La fin exacte de la période, les frais et la convention d'exécution du PDF ne
   sont pas documentés. Les chiffres ci-dessus ne constituent donc pas une
   reproduction à l'identique de ses performances.
5. Les projections d'épargne de la page 3 sont des extrapolations à rendement
   constant, pas des prévisions validées. Le texte affirme que le Dynamique
   dépasse un million à 40 ans avec 100/mois, alors que son propre tableau affiche
   923 313. Ces projections n'ont pas été intégrées comme résultats de backtest.

## Corrections génériques réalisées

- **Entrée initiale retardée** : un portefeuille annuel attendait le premier
  changement d'année pour investir. Les allocations fixes sans overlay prennent
  désormais leur première position à l'observation suivant le début du test.
  La règle d'exécution t+1 est conservée.
- **Splits Yahoo comptés deux fois** : Yahoo fournit des cours déjà ajustés des
  splits, même avec `auto_adjust=False`, comme le précise la
  [documentation yfinance](https://github.com/ranaroussi/yfinance/blob/main/doc/source/advanced/price_adjustment.rst).
  La reconstruction des rendements ne réapplique plus les splits aux historiques
  Yahoo. Les opérations sur titres stockées restent intactes ; les historiques
  mêlant Yahoo et d'autres bases de prix sont rejetés explicitement.
- **Isolation des tests** : quatre tests API/MCP pouvaient télécharger de vrais
  cours dans leurs jeux synthétiques. Leur acquisition réseau est maintenant
  simulée, sans assouplir les assertions.

**Ne pas utiliser `EXP-00007`** : c'est l'essai de diagnostic antérieur aux
corrections, enregistré par le MCP. Il reste dans l'historique car le connecteur
ne propose pas d'invalidation d'expérience. Les expériences plus anciennes sur
des instruments ayant subi des splits Yahoo doivent également être réévaluées
avant réutilisation ; elles n'ont pas été modifiées ou relancées automatiquement.

## Frictions MCP et fonctionnalités manquantes

- `search_instruments` trouve un ticker mais ne renvoie pas son ISIN ; l'ajout
  exige ensuite un ISIN. L'appel `refresh_instrument(MDY)` est rejeté tant que
  l'instrument n'a pas été ajouté. Un ajout par ticker validé simplifierait le flux.
- Le catalogue des capacités ne fournit pas le schéma complet des définitions.
  Il a fallu lire le modèle Python pour construire la configuration correctement.
- Le backtest MCP n'expose ni devise de référence/FX ni calendrier DCA, alors que
  le moteur possède une infrastructure de flux de capital. Leur ajout dépasse les
  corrections ponctuelles effectuées ici.
- Le registre de stratégies et les fonds paper gérés sont distincts. Le MCP de
  création de fonds ne prend pas de `strategy_id` ni de calendrier annuel de la
  stratégie. Les profils sont prêts pour la recherche et le backtest, mais ne sont
  pas activés dans une boucle de transactions paper automatique.
- Pas d'outil d'invalidation des expériences ni d'export versionné complet des
  données d'entrée. La reproductibilité exacte exige aussi de figer le cache.
- L'export HTML natif d'une expérience récupère le benchmark en cours de clôture
  sans reconstruction total return et avec des timestamps susceptibles de ne pas
  coïncider avec ceux de la NAV. Les HTML diagnostiques ne sont pas utilisés pour
  les conclusions relatives ; le tableau repose sur cinq backtests distincts.
- Une trajectoire sans rendement négatif peut faire échouer le rapport complet
  sur un Sortino indéfini. Ce cas a été observé avec un jeu de test monotone ;
  il n'affecte pas les expériences réelles ci-dessus et reste à traiter.

## Vérification et traces

Les tests ciblés couvrent l'entrée initiale annuelle/mensuelle/sans rééquilibrage,
une NAV à deux actifs calculable à la main, les splits et reverse splits avec
dividendes, et le rejet des bases de prix mélangées. Les configurations, calendriers
et premiers achats ont aussi été vérifiés sur les résultats MCP persistés.

Validation finale : **627 tests réussis** (`uv run pytest -q`, 97,46 s), après
46 tests ciblés puis 5 tests de régression API/MCP. La suite signale 64 avertissements
de dépréciation pandas/NumPy. `git diff --check` passe. Ruff signale des problèmes
préexistants dans les fichiers touchés, mais aucun sur les lignes modifiées.

Un contrôle externe de SPY avec `Adj Close` Yahoo donne 87 661,98 USD contre
87 713,68 USD dans le moteur, soit un écart final de 0,059 %. C'est un contrôle
de cohérence, pas une égalité exacte ni une validation indépendante de toutes les
sources : la convention de réinvestissement et les données fournisseur peuvent
différer. Les tests déterministes utilisent des références analytiques.

Les résultats complets et les configurations sont conservés localement dans
`data/research/three_profiles_2026-11-15/mcp_results.json` et
`data/research/three_profiles_2026-11-15/strategy_definitions.json`.
Ces fichiers sont exclus de Git, comme les bases et données générées.
Base de code : `c1e8411b9d889ec738790327f5b9bf925c72e8dc` avec les modifications
locales de la branche `codex/test-three-passive-profiles`. Aucun commit ni
déploiement cloud n'a été effectué.
