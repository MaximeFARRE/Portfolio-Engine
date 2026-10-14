# Benchmark des sources de transparisation ETF

Date de l'audit : **14 octobre 2026**
Périmètre : **15 ETF**, sans intégration au Portfolio Engine.

## Conclusion

Pour un rafraîchissement mensuel et un budget nul, la meilleure solution est une
architecture **issuer-first** : télécharger les positions directement chez
l'émetteur, puis utiliser une source de secours uniquement lorsque le fichier
officiel n'est pas exploitable. Sur l'échantillon, **12 ETF sur 15 ont été
récupérés et parsés automatiquement depuis une source officielle**, deux autres
proposent leurs données et un export sur leur page officielle, et GLD nécessite
un traitement spécifique car son sous-jacent est de l'or physique.

Alpha Vantage est le meilleur candidat gratuit comme source de secours : son
endpoint `ETF_PROFILE` fournit les positions et l'allocation sectorielle, et la
limite gratuite de 25 appels par jour suffit largement à une collecte mensuelle
de 15 ETF. Une clé gratuite personnelle reste néanmoins nécessaire pour tester
sa couverture réelle au-delà du seul symbole de démonstration QQQ.

## Méthode et critères de validation

L'univers couvre des ETF américains et UCITS, des actions régionales, des
obligations et une matière première :

`SPY`, `VTI`, `QQQ`, `IWM`, `EFA`, `EEM`, `EWJ`, `EZU`, `AGG`, `TLT`, `GLD`,
`CSPX`, `IWDA`, `VWCE`, `SPYL`.

Pour chaque source, les contrôles ont porté sur :

- la disponibilité sans abonnement payant ;
- la date d'observation fournie par la source ;
- le nombre de positions annoncé et effectivement renvoyé ;
- la présence des poids, secteurs, pays/régions et devises des sous-jacents ;
- la somme des poids et la présence de valeurs manquantes ;
- la différence entre devise de cotation, devise de base du fonds et devise du
  sous-jacent ;
- la possibilité de conserver un instantané daté pour la reproductibilité.

Les scripts exploratoires et les réponses brutes ont été conservés uniquement
dans `/tmp/portfolio-etf-provider-audit.hSRbnI`. Aucun script, fournisseur ou
appel réseau n'a été branché au projet.

## Résultats par ETF

| ETF | Source officielle testée | Résultat | Positions | Secteur | Pays/région | Devise sous-jacente | Contrôle des poids |
| :--- | :--- | :--- | ---: | :---: | :---: | :---: | :--- |
| SPY | State Street XLSX quotidien | Automatisable | 513 | Oui | Non | Oui | 100,21 % |
| VTI | Vanguard, page et export complet | Export disponible, automatisation à stabiliser | 3 507 affichées | Oui | Limité | Non validé | Non testé |
| QQQ | API officielle Invesco | Automatisable | 106 | Via ventilation séparée | Non | Oui | 100,00 % sur 105 poids non nuls |
| IWM | iShares CSV quotidien | Automatisable | 1 990 | Oui | Oui | Oui | 99,92 % |
| EFA | iShares CSV quotidien | Automatisable | 681 | Oui | Oui | Oui | 100,05 % |
| EEM | iShares CSV quotidien | Automatisable | 1 231 | Oui | Oui | Oui | 99,58 % |
| EWJ | iShares CSV quotidien | Automatisable | 172 | Oui | Oui | Oui | 99,95 % |
| EZU | iShares CSV quotidien | Automatisable | 222 | Oui | Oui | Oui | 100,08 % |
| AGG | iShares CSV quotidien | Automatisable, contrôle spécifique requis | 13 430 | Oui | Oui | Oui | **81,86 %** |
| TLT | iShares CSV quotidien | Automatisable | 49 | Oui | Oui | Oui | 100,00 % |
| GLD | State Street / World Gold Council | Cas matière première | Or physique | N/A | N/A | USD de valorisation | Bar lists et onces, pas des actions |
| CSPX | iShares CSV quotidien | Automatisable | 510 | Oui | Oui | Oui | 100,14 % |
| IWDA | iShares CSV quotidien | Automatisable | 1 285 | Oui | Oui | Oui | 100,17 % |
| VWCE | Vanguard, page et export XLSX | Export disponible, automatisation à stabiliser | 3 784 affichées | Oui | Oui | Non validé | Avertissement officiel cash/dérivés |
| SPYL | State Street XLSX quotidien | Automatisable | 511 | Oui | Oui | Oui | 100,00 % |

Les écarts proches de 100 % sont cohérents avec les arrondis, le cash, les
créances et les dérivés. **AGG est l'exception importante** : le fichier officiel
contenait 81,04 % de lignes `Fixed Income`, 2,91 % de `Money Market`, 0,05 % de
collatéral et -2,14 % de cash, soit 81,86 % au total. Cette valeur ne doit pas
être renormalisée silencieusement à 100 % ; il faut conserver un résiduel
`unexplained_exposure` et déclencher une alerte de qualité.

### Points particuliers

- Le fichier iShares est le plus riche de l'échantillon. Pour les actions il
  contient notamment poids, secteur, classe d'actif, lieu, place de cotation,
  devise et devise de marché. Pour AGG et TLT il ajoute duration, rendement à
  maturité, coupon et échéance.
- L'API Invesco a renvoyé 106 lignes pour QQQ au 13 octobre 2026. Alpha Vantage
  en renvoyait 102 au 9 octobre : l'écart provient vraisemblablement des lignes
  de cash ou d'instruments non actions et illustre pourquoi la date et la règle
  de filtrage doivent être stockées avec chaque instantané.
- Vanguard affiche 3 507 positions pour VTI et 3 784 pour VWCE avec des exports
  complets. Les boutons sont pilotés côté client et leur URL n'est pas aussi
  stable que les liens directs iShares/State Street ; un connecteur futur devra
  donc être isolé et testé contre les changements de page.
- GLD ne doit pas être traité comme un ETF actions. L'exposition économique est
  l'or physique, diminuée des frais et passifs. Les listes de lingots officielles
  servent à l'audit de garde, pas à une allocation sectorielle ou géographique.

## Comparaison des fournisseurs agrégateurs

| Fournisseur | Coût pertinent | Test réel | Données utiles | Verdict |
| :--- | :--- | :--- | :--- | :--- |
| **Sources émetteurs** | Gratuit, sans clé | 12/15 automatisés ; 2 exports officiels ; 1 cas or | Positions complètes, poids, souvent secteur/pays/devise | **Source primaire recommandée** |
| **Alpha Vantage** | Gratuit, 25 appels/jour | Démo QQQ : 102 positions, 11 secteurs | Positions, poids, allocation d'actifs et secteurs | **Secours gratuit recommandé**, couverture à confirmer avec une clé |
| **EODHD** | Fondamentaux : 59,99 USD/mois ; sandbox limité | Démo VTI : seulement 50 positions | Secteurs, régions, actifs, valorisation | Non retenu pour un objectif gratuit |
| **Finnhub** | Données ETF complètes présentées dans l'offre entreprise | Non testé sans droit ETF | Positions historiques, pays, secteurs, allocation | Très complet mais pas une base gratuite démontrée |
| **FMP** | Offre Ultimate : 99 USD/mois facturés annuellement | Non testé, endpoint hors offre gratuite | Holdings, pays, exposition, secteurs | Non retenu pour un objectif gratuit |
| **SEC Form N-PORT** | Gratuit | Source réglementaire, US uniquement | Positions déclarées avec historique public | Bon contrôle/fallback US, pas une source fraîche UCITS |

### Anomalies observées chez EODHD

Le compte de démonstration EODHD ne permettait de tester que VTI. La réponse
contenait 50 positions, contre plus de 3 500 positions visibles chez Vanguard,
et l'addition de ses régions atteignait **104,5197 %**. Cette réponse est utile
pour évaluer le schéma mais ne peut pas servir de référence de production sans
contrôle croisé et abonnement donnant accès au jeu complet.

## Recommandation d'architecture future

La transparisation devrait suivre cet ordre, lors d'un traitement mensuel :

1. identifier le fonds par ISIN, puis résoudre l'émetteur et le ticker de
   cotation ;
2. télécharger le fichier officiel et conserver la réponse brute, son URL, son
   empreinte, la date d'observation et la date d'ingestion ;
3. normaliser les positions sans écraser les champs d'origine ;
4. agréger séparément secteur, pays de risque et devise économique ;
5. conserver cash, dérivés, collatéral et positions inconnues comme catégories
   explicites ;
6. comparer le total des poids à une tolérance et interdire la publication si
   le résiduel dépasse un seuil défini ;
7. utiliser Alpha Vantage en secours, puis N-PORT pour les fonds US ;
8. ne jamais substituer la devise de cotation de l'ETF à la devise économique
   de ses constituants.

Cette approche couvre le besoin mensuel sans dépendre d'un abonnement et garde
la possibilité d'ajouter ultérieurement un agrégateur payant sans changer le
modèle de données.

## Clé encore nécessaire

Une clé gratuite `ALPHAVANTAGE_API_KEY` est nécessaire uniquement pour terminer
le test comparatif Alpha Vantage sur les 15 ETF. Elle n'est pas nécessaire à la
solution issuer-first recommandée.

## Sources officielles

- [Documentation Alpha Vantage — ETF Profile & Holdings](https://www.alphavantage.co/documentation/#etf-profile)
- [Limites du plan gratuit Alpha Vantage](https://www.alphavantage.co/support/)
- [Documentation ETF/Fundamentals EODHD](https://eodhd.com/financial-apis/stock-etfs-fundamental-data-feeds)
- [Tarifs EODHD](https://eodhd.com/pricing)
- [Tarifs et couverture FMP](https://site.financialmodelingprep.com/developer/docs/pricing)
- [Couverture ETF entreprise Finnhub](https://api.finnhub.io/pricing-startups-and-enterprise)
- [Jeux de données Form N-PORT de la SEC](https://www.sec.gov/data-research/sec-markets-data/form-n-port-data-sets)
- [Page officielle VTI et export des positions Vanguard](https://advisors.vanguard.com/investments/products/vti/vanguard-total-stock-market-etf)
- [Page officielle VWCE/VWRP et données de portefeuille Vanguard](https://www.vanguard.co.uk/professional/product/etf/equity/9679/ftse-all-world-ucits-etf-usd-accumulating)
- [Page officielle GLD et listes de lingots](https://www.spdrgoldshares.com/usa/gld/)
- [Exemple de fichier de positions iShares](https://www.ishares.com/us/products/239710/ishares-russell-2000-etf/latest-holdings.csv)
- [Exemple de fichier de positions State Street](https://www.ssga.com/library-content/products/fund-data/etfs/us/holdings-daily-us-en-spy.xlsx)
