# Rotation sectorielle — lot 0, audit de la V2

Étude du 13 décembre 2026 sur Portfolio Engine `457711b`. La reproduction confirme les performances historiques affichées. Elle ne démontre ni l'exactitude des pondérations sectorielles ni la disponibilité historique des informations macroéconomiques. Aucune allocation issue de ce lot ne doit être interprétée comme un ordre.

## Résultat principal

Le [rapprochement cellule par cellule](comparison.csv) couvre les 404 nombres renseignés dans les tableaux 4.1, 4.2, 5.1 et 5.3. Les 403 concordances incluent tous les CAGR. Les écarts sont calculés sur les valeurs arrondies publiées. Seul le turnover annuel américain du composite trimestriel `C_MomMac_CutBot3_CapW_Q` diffère, avec 102 % reproduits contre 105 % publiés. Un second calcul indépendant retrouve 102,4664 %. Sur les 100 cibles, partir de la première clôture, laisser dériver les poids selon les ratios de prix jusqu'à chaque clôture d'exécution suivante, renormaliser, sommer les demi-distances absolues aux nouvelles cibles hors entrée et diviser par la durée ACT/365,25.

La V2 est rejouée sur dix secteurs hors immobilier, en USD pour les USA et en EUR pour l'Europe. Le benchmark européen reste le STOXX Europe 600 de l'expérience initiale. Le World est hors périmètre. Les dates vont du 2 janvier 2002 au 10 décembre 2026, avec préchauffage au 29 décembre 2000. Les frais sont de 10 points de base du montant négocié, sauf indication contraire. Les indices sont des supports simulés.

| Région et signal trimestriel | Indice | Réplique sans signal | Stratégie | Écart vs indice | Écart vs réplique |
|---|---:|---:|---:|---:|---:|
| USA, macro sous −20 puis inclinaison | 8,96 % | 9,10 % | 11,04 % | +2,08 pts | +1,94 pt |
| USA, macro sans les trois derniers | 8,96 % | 9,10 % | 10,54 % | +1,58 pt | +1,44 pt |
| Europe, macro sans les trois derniers | 6,05 % | 6,07 % | 7,56 % | +1,51 pt | +1,49 pt |
| Europe, momentum sans les trois derniers | 6,05 % | 6,07 % | 7,25 % | +1,20 pt | +1,18 pt |

Les écarts sont des différences de CAGR en points par an. La réplique applique les poids estimés tous les trimestres, frais inclus. L'indice officiel ne supporte ici aucun frais de négociation. La différence avec la réplique mesure l'effet combiné du signal, de sa pondération et des frais supplémentaires. La règle sous −20 repondère aussi les survivants selon leur score. Le seul effet de l'exclusion reste à isoler pour cette règle.

## Contrôle de l'hypothèse « éviter les perdants »

Dans le tableau 4 de la V2, les trois derniers sont achetés chaque mois à 45/35/20. Les sept autres sont souvent équipondérés au trimestre. Le diagnostic américain utilise C2 (45 % momentum, 35 % macro, 20 % réversion), tandis que la stratégie mise en avant utilise C3 (50/50 momentum et macro). Les écarts des lignes mensuelles issues de la première simulation utilisent l'équipondéré mensuel, malgré le benchmark trimestriel affiché. Ainsi 6,01 − 8,95 = −2,94 points aux USA, contre −3,01 avec 9,02 comme référence.

J'ai donc repris un seul signal existant, S2 Macro, et les mêmes dates pour les trois paniers. Les dix secteurs, les trois derniers et les sept autres sont équipondérés dans leurs paniers respectifs. Les 24 simulations de contrôle croisent deux fréquences, deux régions, trois paniers et deux niveaux de frais. Le tableau présente les rendements annualisés avec rééquilibrage trimestriel.

| Région | Frais | Dix secteurs | Trois derniers | Sept autres | Gain des sept vs dix |
|---|---:|---:|---:|---:|---:|
| USA | 0 pb | 9,05 % | 6,80 % | 9,80 % | +0,76 pt |
| USA | 10 pb | 9,02 % | 6,29 % | 9,57 % | +0,54 pt |
| Europe | 0 pb | 6,76 % | 5,18 % | 7,25 % | +0,49 pt |
| Europe | 10 pb | 6,74 % | 4,63 % | 7,00 % | +0,26 pt |

Les différences utilisent les chiffres avant arrondi. La V2 soustrait les valeurs déjà arrondies, d'où +0,55 aux USA. En Europe, le gain mensuel net tombe à +0,001 point par an. Les trois derniers sous-performent même sans frais, mais l'avantage de les exclure varie fortement avec la fréquence et la pondération. Ce contrôle n'établit pas de significativité ni de supériorité face à des exclusions aléatoires. [USA](results/US_matched.csv) · [Europe](results/EU_matched.csv).

## Ce qui change l'interprétation

1. **Chronologie.** Les 300 fins de mois vont de décembre 2001 à novembre 2026. La première initialise le portefeuille. Le filtrage de 2002 à 2026 laisse 299 dates, 298 paires à un mois et 296 à trois mois. Le dernier rendement à un mois part de la décision d'octobre. Les signaux de marché sont décalés d'une séance avant la décision, exécutée à la clôture suivante. Le premier jour de chaque sous-période réinitialise la cible antérieure sans reprendre sa dérive.
2. **Poids estimés.** La régression contrainte sur 126 séances s'arrête avant la décision. Le contrôle ultérieur calcule une corrélation au carré, avec des poids maintenus constants chaque jour. Il donne 0,99923 et 0,99791. Les tracking errors correspondantes de 0,54 % et 0,84 % diffèrent des 0,28 % et 0,77 % des répliques réellement simulées avec dérive. Aucun de ces tests ne vérifie les poids officiels. Le code historique ne contrôle pas le statut de convergence du solveur.
3. **Calendriers.** Sur toute la fenêtre préchauffage inclus, le code reporte le dernier niveau observé du STOXX sur 108 dates sectorielles absentes du parent. Aux USA, le panneau sectoriel perd le 8 décembre 2016, absent de l'énergie. Les deux univers excluent l'immobilier autonome alors que les indices parents peuvent en contenir. La régression peut en répartir l'exposition sur les autres secteurs.
4. **Macro.** Le décalage se mesure en séances après alignement, dont 30 pour les séries mensuelles. Les lectures courantes de production industrielle et de prix américains ne demandent aucun millésime historique. Ces séries alimentent aussi l'Europe. Les moyennes peuvent ignorer des composantes manquantes. La causalité des données demeure à qualifier.
5. **Statistiques.** Le t à trois mois remplace le nombre d'observations par son tiers. Ce calcul ne mesure pas les autocovariances. L'IC mensuel du momentum européen est bien de 0,0414 (t = 1,76), celui de la macro américaine de 0,0242 (t = 0,95). Le spread est composé tandis que les quintiles sont des moyennes annualisées. Les diagnostics sectoriels publiés en section 4.3 correspondent à C2, avec seuils ±25. Le momentum change de référence entre les simulations équipondérées et celles face aux indices parents.
6. **Sortino.** Le script historique prend l'écart-type des seuls rendements négatifs pour les parents. Portfolio Engine utilise via ffn la racine de la moyenne des carrés des rendements négatifs, jours positifs ramenés à zéro. À taux nul, sur les mêmes séries de la V2, les Sortino comparables des parents passent de 0,66 à 0,76 aux USA et de 0,52 à 0,57 en Europe. Les stratégies restent respectivement à 0,91 et 0,68 pour les deux cas phares.
7. **Signal affiché.** La technologie européenne a un score brut de −20,490911 le 30 novembre. Le seuil strict inférieur à −20 produit bien 0 %. Le dernier objectif trimestriel du composite au 30 septembre était de 7,41 % en Europe et de 50,53 % aux USA pour la technologie. Ce sont des cibles avant dérive. Le tableau de novembre simule une nouvelle décision hors calendrier trimestriel.
8. **Sélection.** La mention OOS désigne uniquement le découpage historique 2021–2026. La comparaison de variantes a déjà utilisé cette période. Les deux régions partagent plusieurs facteurs et crises. Leurs résultats ne constituent pas deux validations indépendantes.

## Reproduction et conservation

Les trois scripts d'origine et le document sont archivés localement dans `~/Downloads/sector_v2_lot0_sources.zip`, hors dépôt. Empreinte SHA-256 du document `e112a649ced89f33f7562254a06bb59330b728716848ab2b9a15c7890cc2199a`. Le lanceur vérifie les trois empreintes de code, extrait les blocs de calcul dans un dossier temporaire et omet graphiques, World et lecture/écriture des archives pickle. Les libellés historiques des journaux restent ceux de la V2. Python 3.12.9, FDE 0.1.0, pandas 3.1.1, NumPy 2.5.5, SciPy 1.18.1, ffn 1.4.1.

Depuis la racine avec le même environnement et FDE local disponible en lecture :

```bash
audit=docs/recherche/secteurs/lot0
work=$(mktemp -d)
unzip -q ~/Downloads/sector_v2_lot0_sources.zip -d "$work"
bash "$audit/replay.sh" "$work" "$work/results"
.venv/bin/python "$audit/compare.py" "$work/sector_indicator_study_v2.md" "$work/results" > "$work/comparison.csv"
diff -u "$audit/comparison.csv" "$work/comparison.csv"
```

[Résultats](results/) par région. Les CSV `ew1` et `ew2` conservent les simulations équipondérées initiales et affinées, `accuracy` et `refinement` les statistiques, `sectors` le détail C2, `cap` les poids estimés et stratégies associées sous forme de métriques, `snapshot` les cibles et scores, `matched` les contrôles. Les journaux conservent les tableaux détaillés. Les lignes finales de chaque région dans `cap.log` consignent la qualité de réplication, le calendrier (séances, absences parent, absences secteurs, paires 1M et 3M), le Sortino harmonisé et les empreintes des prix alignés et scores. Les données brutes FDE peuvent évoluer. Les empreintes détectent les écarts sans permettre une restauration.

## Vérifications exécutées

Les 27 tests de `tests/test_backtest_v2.py`, `tests/test_terminal_analytics.py` et `tests/test_terminal.py` passent. Ruff valide `compare.py`. Deux exécutions donnent le même rapprochement des 404 cellules. Contrôles supplémentaires sur les CSV des deux régions, la somme des cibles de septembre, la présence des CAGR et la baisse du rendement après frais sur les douze paires.

## Passage au lot 1

Conserver dix secteurs investissables. Qualifier le MSCI Europe net EUR natif, les pondérations historiques, les changements de classification et les millésimes macro. Distinguer une allocation neutre hors immobilier renormalisée du parent intégral pour isoler l'effet de cette exclusion structurelle. Aligner les calendriers sans remplissage implicite. Comparer les règles à fréquence et frais identiques sur un historique de développement déclaré. Aucun changement de fonction du moteur requis pour ce lot.
