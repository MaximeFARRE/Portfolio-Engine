# AGENTS.md — Portfolio Engine V2

## Mission
Construire un terminal financier modulaire, fiable et maintenable. Priorité : Strategy Lab (stratégies passives/actives, backtests, optimisation et validation). Les données financières proviennent uniquement de Financial Data Engine.

## Règles de travail
- Lire ce fichier, puis chercher directement la fonctionnalité concernée. Ne pas parcourir tout le dépôt ni toutes les docs par défaut.
- Réutiliser le code et les bibliothèques existantes avant d'écrire du nouveau code. Une seule source de vérité par calcul, contrat ou règle.
- Faire le plus petit changement cohérent. Préférer les conventions natives, les fonctions simples et les modules métier autonomes. Pas de couche, framework, plugin ou dépendance sans besoin démontré.
- Supprimer le code, les tests et la documentation devenus obsolètes dans le périmètre modifié ; vérifier leurs usages avant suppression. Ne pas conserver deux chemins pour la même fonction sans raison explicite.
- Ne pas refactoriser les modules non concernés. Si une tâche exige des modifications transversales inattendues, en identifier la cause et expliquer le choix avant d'étendre le périmètre.
- La logique financière appartient au backend Python ; UI, CLI, API et futur MCP appellent les mêmes fonctions. Pas de calcul financier dupliqué dans ces interfaces.
- Toute nouvelle option ou contrat traverse toute la chaîne en une fois (moteur, `api_models`, types OpenAPI `frontend/src/api/schema.d.ts`, tests). Pour les nouveaux modules et l'UI (réponses typées, indicateurs pilotés par le backend, composants courts sans framework CSS supplémentaire), suivre `docs/architecture.md`.
- Ne pas ajouter de collecteur de données ni contourner les limites de la source. Ne jamais inventer des prix, des dates de disponibilité ou des résultats.
- Pour tout calcul financier : vérifier les conventions, ajouter un test indépendant et couvrir les erreurs pertinentes. Aucun signal ne peut utiliser des informations indisponibles à la décision.
- Exécuter les tests ciblés et les vérifications pertinentes. Ne pas prétendre avoir testé ce qui ne l'a pas été. Documenter uniquement les décisions ou interfaces qui changent.
- Préserver les modifications utilisateur et l'historique Git. Pas de suppression destructive, de publication ni de migration irréversible sans accord explicite.

## Contexte à charger selon la tâche
| Tâche | Lire seulement si nécessaire |
|---|---|
| Démarrage, lancement | `README.md` |
| Nouvelle fonctionnalité, découpage, API/CLI, interface | `docs/architecture.md` |
| Backtest, optimisation, statistiques, validation | `docs/financial-conventions.md` |
| Prix, séries, macro, intégration de données | `docs/data-contract.md` |
| Priorités, périmètre, critères de livraison | `docs/roadmap.md` |
| Choix de bibliothèque, réutilisation de code, skills | `docs/references.md` |

## Fin de tâche
Répondre brièvement : résultat, tests effectivement exécutés, limites restantes. Si rien ne justifie une modification, ne pas en faire.
