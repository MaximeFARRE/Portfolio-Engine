# Contrat Financial Data Engine

## Frontière
Portfolio Engine lit les données de Financial Data Engine via son interface publique `financial_data`. Ne pas accéder directement aux tables internes si une interface stable existe. Ne pas ajouter de fournisseurs ou dupliquer son catalogue. Utiliser des jeux synthétiques uniquement pour les tests.

## Contrôle local du 25 novembre 2026
- Dépôt voisin `financial-data-engine-starter`, commit `991b4b6` avec modifications locales non commitées ; paquet `financial-data-engine` 0.0.1, module `financial_data`. Cette version seule ne distingue pas les modifications locales.
- `search` cherche les séries enregistrées ; `search_catalog` cherche les candidats, sans garantir leur enregistrement ni leurs données. `metadata`, `get` et `get_prices` lisent la base locale DuckDB en lecture seule. `get` renvoie la dernière clôture pour le marché, ou la valeur courante pour une série macro ; les bornes sont inclusives et les dates de plusieurs séries sont réunies sans remplissage. `get_prices` expose OHLCV et `adjusted_close`, parfois vides.
- Lecture effective de `CBOE_VIX` : 9 322 observations, du 2 janvier 1990 au 23 novembre 2026 ; c'est un indice de volatilité, pas un actif négociable. Le test synthétique d'audit est conservé dans l'archive locale V1, sous `tests/test_v2_foundations_audit.py`. Exemple de lecture : `import financial_data as fd; print(fd.metadata("CBOE_VIX")); print(fd.get("CBOE_VIX").tail())`.
- Base locale : 53 séries enregistrées, sans historique enregistré des ETF ou indices World, S&P 500 et Nasdaq prioritaires, ni ETF à levier. Le catalogue compte 637 candidats ; notamment la NAV SPY y figure mais n'était pas enregistrée. Les NAV State Street sont non ajustées des distributions et splits : elles ne démontrent pas une performance totale.
- `as_of` exige un cliché FRED collecté à la date exacte et avertit que la disponibilité publique et l'heure ne sont pas garanties. Il ne reconstruit pas automatiquement les données connues à une date arbitraire. Les séries courantes peuvent être révisées. Aucun historique réel de vintages FRED n'a été vérifié ici.
- Des métadonnées sont absentes selon les séries ; calendrier, fuseau, FX, droits et ajustements doivent être vérifiés pour chaque usage. Pas d'API publique identifiée pour rejouer l'état passé des prix : conserver les entrées nécessaires ou déclarer la limite de reproductibilité.

## Intégration locale
`portfolio_engine.data` réexporte les fonctions publiques de recherche, lecture, métadonnées, enregistrement du catalogue, statut et vintages ; `refresh` est un alias de `financial_data.sync`. Les résultats, avertissements et erreurs restent ceux de Financial Data Engine. La synchronisation peut réussir pour certaines séries et échouer pour d'autres : chaque statut doit être examiné. L'enregistrement d'un candidat ne le télécharge pas.

Contrôle ultérieur du 25 novembre 2026 : le dépôt voisin est au commit `e9a6744` avec modifications locales ; la base contient 730 séries enregistrées. Les lectures ont notamment renvoyé MSCI World Net USD depuis le 29 décembre 2000, S&P 500 Total Return depuis le 4 janvier 1988 et Nasdaq-100 via FRED depuis le 4 mars 1999, jusqu'au 24 novembre 2026. Les métadonnées de la variante Nasdaq restent à vérifier. Ces niveaux d'indice ne sont pas des prix d'exécution d'ETF et leur disponibilité ne valide pas les historiques x1/x2. La donnée actuelle peut être révisée ; ces observations ne constituent pas un état figé reproductible.

## Vérifications avant développement
- Identifier le dépôt, sa version, son installation locale, son interface de lecture et les permissions.
- Vérifier la recherche de séries, la récupération d'historiques et la couverture réelle des actifs prioritaires.
- Vérifier l'accès aux séries macro point-in-time, aux révisions, aux devises, aux indices total return et aux instruments à levier.
- Identifier les champs disponibles, les calendriers, fuseaux, unités, conventions de prix et les limites de l'historisation.
- Écrire un test d'intégration de lecture et un petit exemple ; consigner les limitations réelles ici après vérification.

## Informations requises selon l'usage
| Donnée | Attendu |
|---|---|
| Identité | Identifiant stable, nom, type d'actif, source |
| Observation | Date/période, valeur, unité, fréquence, devise si pertinente |
| Disponibilité | Date/heure de publication ou de disponibilité à la décision |
| Révisions | Version/vintage ou état historique connu à la date considérée |
| Prix | Price Return, Total Return, NAV, prix négociable, ajustements |
| Levier | Facteur, reset, frais déjà inclus, réel ou proxy |
| Calendrier | Jours de cotation, fuseau et traitement des jours non ouvrés |
| Traçabilité | Version source, instantané ou empreinte des données utilisées |

Ces champs constituent des exigences métier, pas une description vérifiée du schéma existant. Les champs non applicables peuvent être absents ; les métadonnées indispensables à un calcul ne doivent jamais être inventées.

## Temporalité et qualité
La date d'observation ne vaut pas date de disponibilité. Pour une décision à t, seules les valeurs connues à t sont autorisées, dans leur version disponible à t. Un PIB révisé n'est pas une valeur historiquement connue. En l'absence de vintages ou de dates fiables, bloquer la validation rigoureuse concernée ou signaler explicitement une expérience exploratoire non point-in-time. Un décalage supposé ne constitue pas une reconstruction des révisions.

Ne pas remplir silencieusement les trous, extrapoler les prix ni mélanger les devises. Distinguer calendrier d'observation, de décision, d'exécution et de valorisation. Reporter une valeur connue pour un signal est possible sous une règle explicite de fraîcheur ; cela ne crée pas un prix exécutable. Signaler doublons, valeurs non finies, données périmées et couverture insuffisante.

## Reproductibilité
Pour chaque run, enregistrer identifiants de séries, requêtes, période, métadonnées, version du fournisseur interne, instantané ou empreinte, et règles de transformation. Si l'application de données ne permet pas de relire exactement un état ancien, conserver les entrées nécessaires dans les artefacts de recherche lorsque les droits le permettent, ou déclarer le résultat non reproductible à l'identique. Ne pas répliquer toute la base.

## Données prioritaires pour les premiers cas
MSCI World, S&P 500, Nasdaq-100 ; ETF x1/x2 et indices de référence ; obligations court terme, monétaire, or, taux et devises nécessaires. Les historiques FactSet peuvent servir si leur présence et leurs droits d'usage sont confirmés. Le moteur ne doit pas supposer que toutes les séries existent ni que leur période commune couvre 2008.

`portfolio_engine.data.ensure(identifier, provider=None, full=False)` délègue à Financial Data Engine la résolution, la synchronisation et le stockage ; le résultat indique les données effectivement chargées et la convention d’ajustement. Les identifiants ambigus ou indisponibles échouent explicitement.
