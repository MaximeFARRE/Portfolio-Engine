# Registre de données différées : documenter, ne pas intégrer aux signaux

Le but de cette liste est de **préserver les pistes d'amélioration** sans polluer les backtests par des données fictives, courtes, révisées, rétrospectivement reconstruites ou sans licence claire.

**Règle :** statut `DIFFERE`, pas de remplacement silencieux par 0, moyenne, indice « voisin » ou composition actuelle. On peut présenter un **proxy descriptif distinctement nommé** s'il est rigoureux ; cela ne valide jamais l'indicateur d'origine.

| Donnée / indicateur souhaité | Pourquoi différé maintenant | Proxy éventuellement affichable (distinct) | Condition de promotion future |
|---|---|---|---|
| **Révisions de BPA forward 1/3 mois (consensus analystes)** | Historique point-in-time payant/non confirmé gratuit | BPA **réalisé publié** via SEC, sans l'appeler « consensus » | Source gratuite/licenciée donnant consensus horodaté et révisions historiques |
| **P/E forward et valorisations historiques quotidiennes par secteur** | Snapshots d'émetteurs ≠ historique temporel ; valorisations révisées | Valuation actuelle uniquement ; P/E backward si données PIT suffisantes | Historique timestampé, méthode/indice homogène, droits établis |
| **CAPE sectoriel / prime de risque actions sectorielle PIT** | Séries anciennes et hypothèses de prévisions non accessibles avec garanties | CAPE agrégé public si vérifié, contexte uniquement | Licence et millésimes cohérents, suffisamment long historique |
| **Breadth réelle des indices** (`%` constituants > MM50/MM200, Advance/Decline, nouveaux hauts/bas) | Nécessite constituants historiques, radiations, cours ajustés ; risque survivorship | `SECTOR_BREADTH_PROXY` sur ETF sectoriels avec vrai nom | Constituants historiques PIT + titres délistés + prix ajustés |
| **Évolution du Top 10 / poids géo et secteurs au cours de l'histoire** | Holdings actuels (iShares/Amundi) ne constituent pas une archive intégrale | Snapshot actuel ; sauvegarde périodique **à partir de maintenant** | Séries historiques de compositions datées et licenciées |
| **Flux quotidiens de souscriptions/rachats des UCITS** | Historique complet gratuit non confirmé ; AUM varie aussi avec performances | Évolution de l'AUM *seulement si* source fiable, **pas** assimilée à flux | Parts en circulation + valeur liquidative PIT ou flux rapportés |
| **Spreads HY ICE US/Europe avant 3 dernières années via FRED** | FRED limite l'historique ICE OAS à trois ans depuis avril 2026 | BAA10Y **spread crédit Baa** comme indicateur différent, pas HY | Licence/série longue authentique couvrant 2000/2008 |
| **Indice PMI privé complet et ses millésimes** | Historique/licence souvent payants et publications révisées | Industrie Eurostat/OCDE comme indicateur distinct | Historique public long, daté, non rétrospectif |
| **Fear & Greed historique complet et sous-composants** | Méthodologie, disponibilité et reconstitutions historiques non uniformes | VIX + momentum + breadth proxy **sans** l'appeler Fear & Greed | Dataset complet, méthode fixée, date de publication et droits |
| **SKEW historique et signal options complet** | Séries publiques non vérifiées dans le contexte de ce projet | Aucun pour les périodes manquantes | CSV/API officielle longue et licence acceptable |
| **Put/Call continu depuis 2000 à aujourd'hui sur périmètre constant** | Archives Cboe fragmentées, règles de marché/flux changeantes | Série sur période **validée** en descriptif si possible | Raccord explicite et audité, définitions homogènes |
| **Futures options Greeks / skew de volatilité sectorielle** | Données d'options historiques détaillées généralement payantes | Aucune approximation par VIX assimilée à skew sectoriel | Base historique options de qualité avec prix/IV/strikes |
| **VSTOXX / volatilité implicite Europe très longue et gratuite** | Pas d'historique officiel complet garanti dans ce projet | RV20 Europe, correctement renommée **réalisée** | Source officielle longue et libre avec dates |
| **Indice DXY officiel historique si non accessible légalement** | Licence de l'indice à vérifier | FRED `DTWEXBGS` = **broad trade weighted USD**, pas DXY | Historique DXY authentique et licence |
| **CapEx attribuable exclusivement à l'IA** | EDGAR publie surtout CapEx total, répartition IA rarement auditée | CapEx total Microsoft/Alphabet/Amazon/Meta (avec étiquette) | Disclosure explicite, comparable, datée par société |
| **Parts de marché / carnet de commandes semi-conducteurs historiques** | Sources hétérogènes, souvent privées, dépendantes des sociétés | Prix ETF semi-conducteurs + CapEx publiés, séparés | Historiques de données fondamentales officielles, exploitable PIT |
| **Prévisions macro anciennes sans millésimes** | Valeur finale != estimation disponible à l'époque | Affichage rétrospectif descriptif seulement | ALFRED/archives officielles avec dates de première publication |
| **x2 UCITS non existant pour STOXX 600 / MSCI EM** | Absence de produit confirmé ; x2 synthétique ne serait pas réel | Aucun faux ETF ; éventuelle simulation dans un **autre chantier ultérieur** | ETF UCITS réel confirmé, ou validation formelle d'une simulation dédiée |
| **Benchmark MSCI World officiel net TR daily libre 20+ ans** | Droits et couverture potentiellement restreints | ETF World UCITS existant en EUR en tant que **proxy** documenté | Téléchargement/licence de l'indice net TR authentique |

## Convention de documentation future

Pour chaque ligne, enregistrer dans `docs/indicators/BACKLOG_DONNEES.md` :

```text
id
objectif économique
formule visée
source potentielle + URL
raison d'exclusion actuelle
risques (look-ahead, survivorship, licence, profondeur, méthodes)
minimum d'historique nécessaire et fréquence
preuve / test de faisabilité à réaliser
proxy distinct (si existant)
critères objectifs de promotion à GO
```

Codex peut ajouter à ce backlog des données découvertes comme douteuses au moment de l'audit. **Ne pas « compléter » le registre avec des données inventées.**
