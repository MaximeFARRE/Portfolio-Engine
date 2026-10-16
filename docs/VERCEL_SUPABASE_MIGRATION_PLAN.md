# Plan de migration : Vercel, Supabase et moteur quantitatif local

## Décision d'architecture

La plateforme devient une architecture hybride :

- **Mac local** : recherche, récupération historique exhaustive, backtests, optimisations, MCP locaux et génération lourde de rapports ;
- **Supabase** : source de vérité de l'exploitation live (PostgreSQL, Auth, Storage) ;
- **Vercel** : hébergement de l'interface actuelle et d'une API Python légère, sans serveur permanent ;
- **GitHub** : code, migrations, tests et publication contrôlée ;
- **portefeuilles modèles uniquement** : aucune API broker ni ordre réel dans ce programme.

L'interface existante est une SPA HTML/CSS/JavaScript servie actuellement par FastAPI. Elle est conservée : ce programme ne comprend pas de réécriture en Next.js.

## Cible fonctionnelle

Une stratégie validée localement peut être publiée explicitement. Lorsqu'une tâche cloud planifiée s'exécute, elle actualise les données minimales nécessaires, vérifie leur qualité, calcule les signaux et les transactions virtuelles, puis enregistre de manière durable les décisions, positions, NAV et erreurs. L'ordinateur local peut être éteint.

Les backtests restent distincts du suivi live. Une performance ne peut être présentée comme *simulated live* que si elle est issue de décisions journalisées au fil de l'eau, avec la version de stratégie et les données disponibles à la date considérée.

## Architecture cible

```mermaid
flowchart LR
    L["Mac local\nRecherche et backtests"]
    G["GitHub\nCode, tests et migrations"]
    S[("Supabase\nPostgreSQL, Auth, Storage")]
    V["Vercel\nSPA existante + API Python légère"]
    C["Planificateur\nSupabase Cron ou Vercel Cron"]
    P["Fournisseurs de données"]

    L -->|"publication explicite"| S
    G --> V
    V <--> S
    C --> V
    V --> P
```

## Règles non négociables pour l'agent

1. Ne pas recréer l'interface en Next.js ou React sans décision séparée.
2. Ne pas faire cohabiter deux sources de vérité pour le live : Supabase remplace DuckDB pour l'état opérationnel cloud.
3. Conserver DuckDB local pour la recherche et les caches historiques ; ne pas synchroniser les fichiers DuckDB.
4. Ne pas porter les optimisations, recherches de paramètres ou gros historiques sur Vercel.
5. Ne pas exposer de secret, de clé fournisseur, de clé Supabase `service_role` ou de route MCP d'administration au navigateur.
6. Toute exécution live doit être idempotente, transactionnelle et auditée.
7. Un signal disponible après la clôture de *t* ne peut pas capter la clôture de *t* : l'heure de décision et la règle d'exécution sont obligatoires.
8. Travailler sur la branche existante ; ne pas créer de branche sans demande explicite.
9. Un seul lot à la fois : l'agent rend son audit, ses tests et son diff avant de commencer le suivant.

## Mandat de l'agent unique

L'agent est responsable de l'implémentation technique, des tests et de la documentation. Il n'est pas autorisé à :

- choisir silencieusement une convention financière ambiguë ;
- activer une stratégie ou une tâche en production sans validation explicite ;
- modifier les résultats historiques live ;
- remplacer l'UI existante par un nouveau framework ;
- déployer, supprimer ou modifier des ressources Vercel/Supabase sans accord explicite.

À la fin de chaque lot, il fournit : les fichiers modifiés, les tests exécutés, les hypothèses, les limites, le schéma de données touché et les décisions attendues du responsable produit.

## Lots d'exécution

### Lot 0 — Audit exécutable et contrat de migration

**Objectif :** transformer ce plan en inventaire concret, sans changement de comportement.

**Travail de l'agent :**

- cartographier les endpoints FastAPI et leurs dépendances DuckDB ;
- distinguer les routes de recherche lourde, les routes de lecture UI, les écritures de portefeuille et les routes MCP ;
- identifier les tables DuckDB et les opérations SQL incompatibles avec PostgreSQL ;
- recenser les clés et configurations à déplacer hors du dépôt, sans afficher leurs valeurs ;
- mesurer le poids du bundle Python minimal nécessaire au runtime Vercel ;
- proposer le premier portefeuille modèle et son cycle quotidien comme cas pilote.

**Livrable :** une matrice `endpoint → service → stockage → cible cloud/local` et une liste des migrations nécessaires.

**Acceptation :** aucun changement fonctionnel ; les dépendances de production sont connues et chaque donnée live a un futur propriétaire identifié.

### Lot 1 — Socle Supabase et sécurité minimale

**Objectif :** créer le contrat de persistance cloud avant de déplacer les services.

**Travail de l'agent :**

- initialiser les migrations SQL Supabase versionnées ;
- créer les tables live : stratégies, versions publiées, portefeuilles, mandats, positions, NAV, ordres virtuels, décisions, exécutions, erreurs et rapports ;
- ajouter les contraintes d'unicité nécessaires à l'idempotence, notamment `(strategy_version_id, market_date, run_kind)` ;
- utiliser des montants décimaux ou des unités entières quand la précision comptable l'exige ; ne pas stocker les montants monétaires critiques en `float` sans justification ;
- activer RLS et définir une politique explicite pour chaque table exposée ;
- préparer Supabase Auth pour l'accès à l'interface ;
- définir les buckets Storage pour factsheets et exports, avec accès privé par défaut.

**Tests :** migrations sur une base vierge, contraintes d'unicité, RLS pour visiteur/non-authentifié/utilisateur autorisé, restauration sur environnement de test.

**Acceptation :** aucun client navigateur ne peut écrire l'état live sans autorisation ; le backend seul peut utiliser les secrets d'administration.

### Lot 2 — Couche de persistance PostgreSQL

**Objectif :** découpler l'état opérationnel live de `DataStore`/DuckDB sans casser la recherche locale.

**Travail de l'agent :**

- introduire une interface de stockage limitée au domaine des portefeuilles gérés et des exécutions ;
- conserver l'implémentation DuckDB locale existante pour les fonctionnalités de recherche ;
- créer l'implémentation PostgreSQL pour le live, avec transactions, verrous et requêtes paramétrées ;
- migrer d'abord le portefeuille géré, le journal de décision, les ordres, les positions et la NAV ;
- ajouter une migration importable de données de démonstration, distincte des données officielles ;
- ne pas migrer les gros historiques `market_bars` et `macro_series` à ce stade.

**Tests :** mêmes scénarios métier sur DuckDB de test et PostgreSQL de test, positions et NAV concordantes, rollback atomique lors d'un ordre invalide.

**Acceptation :** une opération live peut être enregistrée, relue et annulée transactionnellement dans PostgreSQL sans dépendre d'un fichier local.

### Lot 3 — Publication contrôlée des stratégies

**Objectif :** empêcher qu'une expérimentation locale modifie une stratégie active.

**Travail de l'agent :**

- définir les états `draft`, `tested`, `validated`, `published`, `active`, `suspended`, `retired` ;
- enregistrer une version immuable : code Git, paramètres, univers, benchmark, devise, hypothèses de coûts et convention d'exécution ;
- créer l'action explicite de publication depuis le local vers Supabase ;
- interdire la modification d'une version déjà publiée ; une évolution crée une nouvelle version ;
- documenter la séparation in-sample, validation, hors-échantillon et simulated live.

**Tests :** une version active ne peut être modifiée ; une nouvelle publication ne réécrit pas son historique ; les métadonnées permettent de rejouer une décision.

**Acceptation :** le système sait répondre sans ambiguïté à « quelle version a géré ce portefeuille ce jour-là ? ».

### Lot 4 — API légère et conservation de l'UI

**Objectif :** rendre l'interface existante déployable sur Vercel sans réécriture graphique.

**Travail de l'agent :**

- séparer les routes FastAPI légères des calculs de recherche lourds ;
- rendre configurables l'URL de l'API et les environnements local/preview/production ;
- servir l'UI statique actuelle depuis Vercel et conserver son contrat d'API autant que possible ;
- faire pointer les écrans de portefeuilles live vers Supabase via l'API autorisée ;
- protéger les routes d'écriture et supprimer le CORS global permissif ;
- retirer l'accès public à `/api/mcp/invoke` ; les MCP restent locaux au départ ;
- préparer le packaging Vercel pour que seules les dépendances de runtime soient embarquées.

**Tests :** lancement local, build Vercel de preview, authentification, accès interdit sans session, parcours de lecture d'un portefeuille live.

**Acceptation :** l'UI conserve son apparence et affiche un portefeuille live depuis Supabase, sans DuckDB persistant dans Vercel.

### Lot 5 — Runner daily simulated live

**Objectif :** automatiser une stratégie simple alors que le Mac est éteint.

**Travail de l'agent :**

- implémenter un runner court : fraîcheur des données, signal, contrôle du mandat, transactions virtuelles, calcul NAV et journalisation ;
- définir précisément les dates : observation, publication/disponibilité, décision, exécution et valorisation ;
- mettre en place une table de runs et un verrou transactionnel ;
- rendre le runner idempotent et capable de reprendre un échec sans doubler une transaction ;
- prévoir les jours non ouvrés, les données absentes, les révisions macro et les prix indisponibles ;
- fixer une limite de durée et instrumenter durée, source de données et erreurs.

**Tests :** double déclenchement, interruption avant/après ordre, marché fermé, données périmées, prix manquant, transaction non conforme et cas de coût explicite.

**Acceptation :** un run peut être rejoué sans doublon et son résultat est totalement traçable.

### Lot 6 — Ordonnancement et reprise

**Objectif :** déclencher le runner avec un mécanisme unique et contrôlé.

**Décision technique :**

- Vercel Cron Hobby est acceptable uniquement pour un run quotidien tolérant une fenêtre d'environ une heure ;
- si une heure précise ou plusieurs tentatives quotidiennes sont nécessaires, Supabase Cron déclenche un endpoint Vercel interne protégé ;
- un seul planificateur est activé par stratégie et environnement.

**Travail de l'agent :**

- implémenter l'endpoint interne protégé par secret ;
- créer une politique de relance explicite, jamais une répétition aveugle ;
- produire un contrôle de fin de journée qui détecte l'absence de run attendu ;
- documenter les limites Free et la procédure de reprise manuelle.

**Tests :** requête cron sans secret refusée, exécution dupliquée refusée, relance d'un échec autorisée selon l'état, run manquant détecté.

**Acceptation :** aucun run ne dépend du Mac et un incident est visible puis récupérable.

### Lot 7 — Pilotage, reporting et sauvegardes

**Objectif :** transformer les données live en outil de gestion et en track record présentable.

**Travail de l'agent :**

- afficher statut, fraîcheur, expositions, risques, NAV, ordres et historique de runs ;
- distinguer sans ambiguïté backtest, hors-échantillon et simulated live ;
- stocker les factsheets générées dans Supabase Storage avec leurs métadonnées et leur version ;
- planifier des exports/restaurations de test de la base et des fichiers critiques ;
- ajouter des alertes applicatives pour données manquantes, échec de run et limites de risque.

**Tests :** factsheet reliée à une version précise, téléchargement autorisé seulement à l'utilisateur concerné, restauration testée, alertes correctement déclenchées.

**Acceptation :** un portefeuille modèle possède un historique mensuel vérifiable, exportable et récupérable.

## Décisions produit à obtenir avant le lot 5

1. Premier portefeuille modèle, univers et benchmark.
2. Devise de référence et capital initial virtuel.
3. Horaire de décision, calendrier de marché et règle de prix d'exécution.
4. Hypothèses de coûts, spreads, taxes et frais de gestion.
5. Seuils initiaux de risque et conditions de suspension.
6. Niveau de précision requis : run quotidien tolérant une fenêtre horaire ou horaire strict.

## Définition de réussite du premier pilote

Le pilote est réussi lorsque :

- l'UI actuelle est accessible sur Vercel et protégée par authentification ;
- le Mac peut être éteint ;
- une stratégie explicitement publiée s'exécute au moins quotidiennement ;
- chaque exécution possède sa version, ses données, ses horodatages et son résultat ;
- aucune transaction virtuelle ne peut être dupliquée ;
- les positions, la NAV et les alertes sont consultables ;
- l'historique ne peut pas être réécrit lors d'une mise à jour de stratégie ;
- un échec et une restauration sont démontrés sur un environnement de test ;
- aucune clé sensible n'est présente dans le navigateur ou dans le dépôt.
