# Lot 1 — Univers sectoriel et qualité des données

Audit du 13 décembre 2026. Le lot 2 peut ouvrir la recherche sur les prix et les classements à dix secteurs. Utiliser l'équipondération des dix secteurs comme portefeuille témoin simulé et le parent complet comme comparaison de marché. Les pondérations officielles et la macro historique complète restent à acquérir. Aucune stratégie n'a été sélectionnée ni réévaluée dans ce lot.

## Périmètre du développement

| Mesure du 29 décembre 2000 au 11 décembre 2026 inclus | USA | Europe |
|---|---:|---:|
| Indice parent MSCI, dividendes nets réinvestis | 984000 en USD | 990500 en EUR |
| Secteurs investissables | 10 | 10 |
| Dates communes aux secteurs et au parent | 6 770 | 6 771 |
| Dates avec contrôle de calendrier supplémentaire | 6 525 | 6 663 |
| Décisions mensuelles, dont trimestrielles | 300 dont 100 | 300 dont 100 |
| Exécutions mensuelles décalées par ce contrôle | 33 | 22 |

Le fichier [series.csv](results/series.csv) référence les 22 identifiants FDE, codes fournisseurs, plus fortes variations absolues entre observations communes et états de qualité. Les parents [MSCI USA](https://www.msci.com/indexes/index/984000/msci-usa-index) et [MSCI Europe](https://www.msci.com/indexes/index/990500/msci-europe-index) couvrent les grandes et moyennes capitalisations. Les dix branches suivent la [nomenclature sectorielle MSCI](https://www.msci.com/indexes/group/sector-indexes). Le terminal conserve ses onze secteurs descriptifs. La vue Europe utilise désormais le parent natif EUR pour la rotation et les ratios de force relative quand il est disponible. L'étude refuse une mauvaise devise ou variante. Aucun change ni remplissage de prix.

Les empreintes de [panels.json](results/panels.json) portent sur les niveaux alignés par région, avant le contrôle de calendrier complémentaire. Les 22 statuts de synchronisation indiquent un succès, sans alerte FDE. L'heure de publication est inconnue. Les séries courantes peuvent être corrigées ou contenir des périodes reconstituées. Le lancement et les éventuels recalculs de chaque historique ne sont pas certifiés.

## Calendriers et exécution

Le 8 décembre 2016 manque pour l'énergie américaine, y compris lors de la relecture du code 119020/NETR/USD par le fournisseur MSCI de FDE. Retirer cette date du panneau US. En Europe, le parent natif couvre toutes les dates sectorielles. Les 108 reports de niveau du STOXX utilisés dans la V2 disparaissent.

Les niveaux MSCI peuvent se répéter quand un marché est fermé. Pour simuler le calendrier, intersecter les dates de valorisation avec les dates observées de SP500_TOTAL_RETURN aux USA et STOXX_EUROPE600_NET_EUR en Europe. Seules les dates de ces séries interviennent. Les rendements restent ceux des MSCI natifs. Les deux calendriers témoins sont des approximations, particulièrement pour les différentes places européennes. Parmi les 245 et 108 dates retirées, le parent est inchangé 244 et 59 fois. Un mouvement existe donc sur une date américaine et 49 dates européennes. Pour conserver les rendements, calculer les rendements entre niveaux retenus, en incluant les variations intermédiaires.

[USA](results/US_dates.csv) et [Europe](results/EU_dates.csv) donnent la dernière observation autorisée, la décision en fin de mois et l'exécution à la clôture commune suivante. Première exécution le 2 janvier 2002. Dernière le 1er décembre 2026. Décembre incomplet ne génère pas de décision. Les calendriers sont reconstitués a posteriori et ne garantissent pas la négociabilité d'un ETF. Pour la suite, appliquer les dates à la grille du moteur avant simulation, vérifier l'exécution réellement obtenue et exclure les horizons futurs incomplets. Ne jamais utiliser un rendement futur pour choisir une date. Respecter le préchauffage de chaque indicateur. Toute la période a déjà été observée en développement.

## Composition des indices

Le catalogue et les tables FDE ne fournissent ni poids sectoriels historiques officiels ni constituants datés pour ces deux parents. Le connecteur MSCI actuel renvoie des niveaux. La recherche textuelle « composition » du paquet installé a rencontré une métadonnée nulle. L'inventaire a été complété en lecture seule dans la base FDE. Le dépôt FDE local contient déjà un traitement de cette valeur nulle.

Une voie documentée est [MSCI Constituent History](https://www.msci.com/www/product-documentation/msci-constituent-history/0163808536). Aucun export historique exploitable n'a été trouvé dans les données accessibles. Pour l'intégrer, il faut un export autorisé par parent, date d'effet, date de disponibilité, code GICS historique et poids, ou ces champs par constituant. Vérifier les doublons, dates et sommes sur l'univers complet, puis renormaliser les dix branches retenues. Conserver séparément le poids retiré pour mesurer le coût de l'exclusion de l'immobilier. Les coefficients de la régression de la V2 restent des estimations exploratoires.

Trois ruptures méritent une analyse séparée.

- [2016](https://app2.msci.com/webapp/index_ann/DocGet?format=html&lang=en&pub_key=mnZOQVh5XHM%3D) — séparation de l'immobilier des financières. L'exclusion de la branche autonome ne garantit pas une exposition immobilière nulle dans le passé.
- [30 novembre 2018](https://app2.msci.com/webapp/index_ann/DocGet?format=html&lang=en&pub_key=A83vYj52YoU%3D) — transformation des télécoms en services de communication. Comparer les périodes de part et d'autre du changement.
- [31 mai 2023](https://www.msci.com/downloads/web/msci-com/indexes/index-resources/market-classification/MSCI_GIMIMethodology_Mar2023.pdf#page=171) — révision GICS, dont le transfert d'activités de traitement des paiements vers les financières. Utiliser les classifications contemporaines.

## Disponibilité des indicateurs de la V2

[macro.csv](results/macro.csv) retrace les onze entrées, leurs dépendances et leur couverture observée. Les bornes sont des dates de période ou de marché. Elles ne prouvent pas la publication. Les taux, le Brent, le VIX, le crédit et le ratio cuivre/or restent exploratoires tant que les horaires, retards et conventions des séries sous-jacentes ne sont pas établis. Le spread Italie–Allemagne est mensuel. Le chômage de la zone euro est une série EA21 dont le périmètre historique doit être vérifié. Ne pas leur attribuer une disponibilité uniforme à trente séances.

La base personnelle ne contenait aucun instantané FRED. Une copie isolée a été créée et vérifiée par SHA-256 avant les écritures. [vintages.csv](results/vintages.csv) inventorie les douze instantanés importés via FDE et relus avec `as_of` à quatre dates de coupure communes aux régions. L'API [FRED](https://fred.stlouisfed.org/docs/api/fred/series_observations.html) fournit un état daté, sans garantie intrajournalière. Les quatre dates ne constituent pas une série complète.

La production industrielle a quatre bases distinctes sur le pilote. FDE a correctement refusé trois lectures sous l'identifiant en base 2017. Les bases 1992, 2002 et 2022 ont reçu des identifiants dédiés. Calculer toute variation à l'intérieur d'un même instantané. Ne pas raccorder les niveaux entre bases. Le pilote du 27 novembre 2026 s'arrête à la période d'octobre pour les trois séries. Une observation manquante doit demeurer manquante. Les instantanés ne remplacent pas automatiquement les lectures courantes du terminal.

## Reproduction locale

La copie locale de travail est dans `~/.financial_data/sector-lot1-lyv3_amm`. La base personnelle et les sources de Financial Data Engine sont inchangées. Aucun fichier DuckDB, secret ou prix brut n'est versionné. Exécuter ces commandes depuis la racine de Portfolio Engine.

```bash
lot=docs/recherche/secteurs/lot1
work=$(mktemp -d)
FINANCIAL_DATA_HOME="$HOME/.financial_data/sector-lot1-lyv3_amm" .venv/bin/python "$lot/audit.py" "$work/results"
diff -rq "$lot/results" "$work/results"
.venv/bin/python -m pytest -q tests/test_sector_data_lot1.py tests/test_terminal.py tests/test_terminal_analytics.py tests/test_backtest_v2.py
```

Pour recréer le pilote sur une autre copie, employer FDE avec les identifiants de [vintages.csv](results/vintages.csv). Pour chaque base INDPRO supplémentaire, enregistrer une série mensuelle FRED de code INDPRO avec son unité exacte et la métadonnée `vintage_only` vraie. Appeler `sync_vintage(series_id, as_of)` sur les douze couples avec la clé FRED configurée. Cette métadonnée est descriptive. Réserver ces identifiants aux instantanés. La lecture de prix par `panel("US")` ou `panel("EU")` fonctionne indépendamment du pilote sur la base personnelle.

Deux exécutions locales ont fourni six fichiers identiques. Les 28 tests du terminal et du backtest et trois tests du lot passent. Ruff valide les fichiers Python modifiés. Le contrôle direct de la vue européenne produit quatre courbes de force relative en EUR sans avertissement.
