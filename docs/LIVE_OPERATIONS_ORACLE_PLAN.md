# Plan d'exploitation live sur Oracle Always Free

## Objectif

Faire fonctionner des stratégies de portefeuille de façon autonome, sans dépendre de l'ordinateur local, tout en conservant la recherche et les backtests lourds en local. La première version suit des portefeuilles virtuels internes : elle ne transmet aucun ordre à un broker.

Les performances et factsheets produites dans ce cadre doivent donc être libellées **"portefeuille modèle / simulated live"**, et non comme des performances de trading réel.

## Décisions actées

- Hébergement : une VM Oracle Cloud Always Free, sur architecture ARM.
- Recherche, génération de données et backtests lourds : poste local.
- Exploitation live : VM Oracle, exécutée selon un calendrier `systemd`.
- Exécution : portefeuille virtuel interne, sans API broker ni paper trading externe.
- Notifications : pas de bot Telegram dans le périmètre initial ; le statut des exécutions est visible dans l'application.
- Accès distant initial : tunnel SSH, pas de Tailscale au départ.
- Données live : une base DuckDB sur la VM fait foi. La base locale de recherche n'est pas synchronisée avec elle.
- Déploiement des stratégies validées : code et configurations versionnés, publiés vers la VM par Git/SSH.

GitHub Actions ne pilote pas les stratégies : ses planifications peuvent être retardées ou ignorées, ce qui est inadapté à une exécution de marché.

## Architecture cible

```mermaid
flowchart LR
    L["Poste local<br/>recherche, backtests, validation"]
    G["Git / artefacts de stratégie approuvés"]
    V["VM Oracle Always Free"]
    S["Service FastAPI<br/>propriétaire unique de DuckDB"]
    T["Timers systemd"]
    D[("DuckDB live<br/>état opérationnel")]
    U["Application locale via tunnel SSH"]

    L --> G --> V --> S
    T --> S
    S <--> D
    U --> S
```

Le tunnel s'ouvre depuis le poste local, par exemple :

```bash
ssh -L 8000:127.0.0.1:8000 <utilisateur>@<vm-oracle>
```

L'API reste ainsi liée à `127.0.0.1` sur la VM et n'est pas exposée publiquement.

## Répartition des responsabilités

| Emplacement | Contenu | Rôle |
|---|---|---|
| Poste local | Données de recherche, backtests, expériences | Environnement de recherche, non autoritatif pour le live |
| Git | Code et configurations de stratégies approuvées | Traçabilité et publication vers la VM |
| VM Oracle | Service, timers et DuckDB live | Source de vérité des positions virtuelles, NAV, signaux et exécutions |

Il ne faut pas monter la base DuckDB de la VM comme un fichier réseau ni la copier en continu sur le poste local. Les deux bases ont des usages distincts. La consultation des données live se fera par l'API via le tunnel SSH.

## Infrastructure retenue

La cible raisonnable est une instance Oracle Ampere A1 Always Free avec 1 à 2 OCPU et 6 à 12 Go de RAM, sous Ubuntu ARM. L'allocation Always Free permet au total jusqu'à 2 OCPU et 12 Go de mémoire ; le volume de démarrage minimal est de 50 Go, largement suffisant pour le service léger envisagé. Les ressources disponibles sont à confirmer lors de la création du compte, car la capacité A1 peut être temporairement indisponible.

Référence : [ressources Oracle Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm).

La VM hébergera seulement : Python/`uv`, le dépôt, un service FastAPI sans `--reload`, les timers `systemd` et la base live. Docker n'est pas nécessaire pour la première version.

## Plan de mise en oeuvre

### Phase 0 — Contrat d'exploitation

Définir explicitement le premier portefeuille modèle, son univers, son benchmark, sa devise de référence, sa fréquence de décision et les coûts retenus. Définir aussi la convention d'exécution : un signal connu après une clôture ne peut pas capter cette même clôture ; il doit être exécuté à la prochaine observation disponible selon une règle documentée.

**Critère de sortie :** une configuration versionnée permet de rejouer une décision avec les mêmes données, paramètres et horodatages.

### Phase 1 — Registre live et publication de stratégie

Créer le stockage opérationnel des versions de stratégie, décisions, ordres virtuels, positions, NAV et exécutions de tâches. La stratégie déployée sur la VM doit être identifiée par sa version de code et sa configuration approuvée.

**Critère de sortie :** une stratégie locale validée peut être publiée vers la VM sans copier la base locale.

### Phase 2 — Moteur de portefeuille virtuel

Exécuter le cycle : actualiser les données, vérifier leur fraîcheur, calculer le signal, créer les ordres virtuels, appliquer le modèle de prix et de coûts, puis mettre à jour positions et NAV. Toute décision doit conserver les dates d'observation, de disponibilité, de décision et d'exécution.

**Critère de sortie :** le résultat d'une journée est auditable et reproductible à partir du journal d'exécution.

### Phase 3 — Ordonnancement fiable

Installer des timers `systemd` pour déclencher le cycle une ou plusieurs fois par jour. Le processus d'écriture doit rester unique : FastAPI est propriétaire de DuckDB et le timer déclenche son runner contrôlé, sans processus concurrents écrivant directement dans la base.

Chaque tâche enregistre son statut, son horaire planifié, sa durée, sa version de stratégie et son erreur éventuelle. Une clé d'idempotence empêche l'exécution en double d'une même stratégie pour un même créneau.

**Critère de sortie :** un redémarrage de VM ne provoque ni double ordre virtuel ni écriture concurrente.

### Phase 4 — Pilotage et alertes dans l'application

Afficher l'état du dernier cycle, la fraîcheur des données, les positions, expositions, NAV, transactions virtuelles et erreurs de tâche. Les premières alertes sont des états exploitables dans l'interface ; un canal externe (e-mail, Slack ou Discord) ne sera ajouté qu'en cas de besoin établi.

**Critère de sortie :** une exécution échouée, des données périmées ou une limite de risque franchie sont visibles sans consulter les logs de la VM.

### Phase 5 — Déploiement, sauvegarde et reprise

Configurer le service `systemd` pour redémarrer automatiquement, documenter les mises à jour via Git/SSH et sauvegarder la base live de façon cohérente. Toute sauvegarde DuckDB doit être prise sans concurrencer son propriétaire d'écriture, puis une restauration doit être testée.

**Critère de sortie :** la VM redémarre seule et une restauration de l'état live est démontrée sur une copie.

### Phase 6 — Validation en simulated live

Faire tourner le premier portefeuille pendant une période d'observation, sans argent réel. Comparer les signaux attendus, les prix réellement disponibles, les exécutions virtuelles et la performance calculée. Les écarts sont corrigés avant de publier une factsheet régulière.

**Critère de sortie :** plusieurs cycles complets et cohérents, avec un historique suffisamment propre pour être présenté comme portefeuille modèle.

### Phase 7 — Évolutions optionnelles

Tailscale pourra être ajouté si le tunnel SSH devient trop contraignant ou si une connectivité privée persistante est utile. Un adaptateur de notification ou un connecteur broker ne seront envisagés que par une décision explicite ; ils ne font pas partie de ce plan initial.

## Intégrité financière et données

Le runner live doit refuser ou signaler une décision si les données nécessaires sont absentes ou trop anciennes. Il doit aussi conserver, pour chaque calcul, la source, l'heure de collecte et la dernière date d'observation.

Les rendements doivent préciser s'ils utilisent des prix ajustés ou des total returns. Les frais de gestion, coûts de transaction, spreads, slippage et coût de financement restent explicitement paramétrés, même pour un portefeuille virtuel. Les opérations sur titres et distributions ne doivent jamais être ignorées silencieusement.

## Sécurité opérationnelle minimale

L'objectif n'est pas de construire une usine à gaz de sécurité, mais de ne pas exposer inutilement une API et des clés fournisseurs :

- service lié à `127.0.0.1` sur la VM ;
- accès depuis le poste local par SSH ;
- aucune clé affichée dans les logs ou la documentation ;
- rôle MCP live imposé côté serveur, sans accepter un rôle privilégié fourni librement par le client ;
- accès SSH par clé, sans mot de passe.

## Décisions restantes avant l'implémentation

1. Choisir le premier portefeuille modèle et son benchmark.
2. Fixer son calendrier d'exécution et le marché de référence.
3. Valider la règle de prix d'exécution virtuelle et les hypothèses de coûts.
4. Définir les premiers seuils de risque et de fraîcheur des données.

Une fois ces choix faits, l'ordre d'implémentation est : contrat de stratégie, registre live, runner virtuel, timers, écran de pilotage, puis déploiement Oracle.
