# Synthèse pour décider de la refonte

**Portfolio Engine justifie une refonte architecturale progressive.** Le moteur sait déjà distinguer un prix de transaction d’un rendement avec dividendes, exécuter un signal à l’observation suivante et comptabiliser des frais. Les difficultés apparaissent surtout quand un écran, une stratégie et un rapport reconstruisent chacun les données ou les hypothèses dont ils ont besoin.

## Les dix problèmes qui comptent

| Rang | Ce qui se passe | Effet concret et première priorité |
|---|---|---|
| 1 | Une correction publiée en octobre change une variation €STR attribuée à mai. | Un test rétrospectif peut bénéficier d’une information future. Réparer la disponibilité historique avant d’utiliser ces données pour sélectionner une stratégie. |
| 2 | Une erreur d’enregistrement interrompt une opération paper après le mouvement des titres et du cash. | Sur un compte synthétique de 1 000 USD, deux titres ont été achetés et il reste 799,90 USD, sans ordre enregistré. Rendre l’opération indivisible. |
| 3 | Un prix de secours ou des quantités actuelles peuvent servir pour une valorisation passée. | Un ancien fixing peut raconter une histoire différente après une opération ultérieure. Lire l’état réellement archivé à la date demandée. |
| 4 | Le briefing retire les apports en fin de période pour calculer la performance mensuelle. | Deux périodes à +10 % avec un apport intermédiaire peuvent être affichées à +31 % au lieu de +21 %. Calculer et chaîner chaque sous-période. |
| 5 | La révélation du holdout peut rétablir les frais et la fréquence par défaut du tournoi. | Un candidat sélectionné pour être rééquilibré chaque trimestre peut être jugé ensuite comme s’il l’était chaque mois. Enregistrer et relire tout le protocole. |
| 6 | La stratégie ne reçoit pas toujours l’historique ou l’unité de taux qu’exige sa configuration. | Une moyenne à 300 séances reste en cash sur un marché synthétique entièrement haussier. Un taux annuel peut aussi entrer tel quel dans un calcul journalier. Corriger ces deux traductions. |
| 7 | La formule, la fenêtre, l’unité, le libellé et l’affichage d’un indicateur se trouvent à plusieurs endroits. | Ajouter une pente de moyenne mobile peut produire le bon chiffre avec la mauvaise unité. Un catalogue léger permet de définir ces propriétés une fois. |
| 8 | Les canaux ne chargent pas les données de la même façon et certains moniteurs mélangent passé et présent. | Un même symbole ne suffit pas à garantir même prix, même devise ou même date. Transmettre ces informations avec les valeurs. |
| 9 | Studio, MCP, notifications et les deux versions de l’interface portent du travail en double. | Dans le JS, une même méthode désigne deux actions. Le bouton d’audit du backtest appelle le parcours de rebalancement d’un fonds. Partager d’abord le calcul qui doit être identique et garder les différences de produit explicites. |
| 10 | Des tests censés être locaux dépendent encore du réseau et plusieurs contrôles qualité échouent. | Lors d’une refonte, un échec peut venir de Yahoo, d’un taux de change absent ou d’une vraie régression. Installer des références déterministes pour les distinguer. |

## Ce que je conserverais

Le moteur de backtest et ses tests de délai d’exécution, de frais et de rendement total. Les solveurs avec références indépendantes. La lecture macro ALFRED par date de disponibilité. La séparation apprentissage, validation, évaluation et holdout. Les snapshots FactSet avec manifeste et séparation entre prix proxy et rendement brut. La séparation entre commandes locales et capacités cloud légères. Ces briques donnent à la refonte des points de comparaison concrets.

## Par quoi commencer

1. **Sécuriser les chiffres et l’état du portefeuille.** Transformer les contre-exemples ci-dessus en tests et corriger les frontières temporelles, les opérations paper et les flux de trésorerie.
2. **Rendre une expérience rejouable.** Permettre de retrouver la source, le snapshot, les dates, les paramètres et les frais utilisés. Un holdout déjà consulté garde ce statut.
3. **Simplifier les ajouts.** Faire passer une famille pilote d’indicateurs par un seul catalogue et les deux interfaces par un chargeur qui transporte la provenance. Migrer les autres familles une à une.

**Vérifications.** 284 fichiers inventoriés avant la rédaction, avec les changements locaux FactSet et paper. Les 24 tests ciblés passent. Sur la suite complète exécutée hors réseau, **628 tests passent, 12 échouent et 2 rencontrent une erreur de préparation**. Le contrôle de format, le lint et le typage signalent également des écarts préexistants. Les exemples chiffrés du diagnostic proviennent de calculs de référence ou de données synthétiques. Les bases personnelles, le déploiement cloud et les écrans dans un navigateur restent hors de cette vérification.

Le premier chantier fonctionnel que je choisirais est la transaction d’ordre paper. Le premier chantier d’architecture serait la lecture historique des indicateurs. Ils ont chacun un contre-exemple reproductible et un critère de réussite précis. [Preuves et limites](02_PROBLEMES.md) · [Lots de mise en œuvre](04_PLAN_REFACTORING.md)
