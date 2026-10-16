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
