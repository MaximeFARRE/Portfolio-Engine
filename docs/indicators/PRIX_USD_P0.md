# Contrat de prix — indicateurs P0 en USD

**Périmètre :** socle de données des indicateurs locaux de prix P0.
**Décision :** les niveaux utilisés par ces indicateurs sont exprimés dans la
devise native USD. Cette décision ne définit pas la devise de valorisation,
d'exécution ou de reporting d'un portefeuille futur.

## Séries canoniques retenues

Le lot P0 utilise les deux ETF USD suivants. Ils sont téléchargés et mis en
cache via le flux Yahoo déjà utilisé par le `DataStore` ; aucune nouvelle voie
d'import n'est introduite.

| Rôle | Symbole Yahoo | Nature | Convention de rendement |
|---|---|---|---|
| Actif actions US / dénominateur du ratio VIX-RV20 | `SPY` | ETF S&P 500 coté en USD | Clôtures et corporate actions Yahoo, série de rendement total reconstruite localement. |
| Benchmark World du momentum relatif | `IWDA.L` | iShares Core MSCI World UCITS ETF USD (Acc) | Clôture de la part capitalisante en USD ; les distributions sont réinvesties dans la VL du fonds. |

Yahoo est la source retenue pour ce lot malgré l'absence de millésimes
historiques publiés. Les séries doivent donc conserver le fournisseur et la
date d'ingestion en base et restent des données de recherche, pas des preuves
de disponibilité historique révisée. Les calculs locaux restent strictement
sans remplissage et n'emploient jamais d'observation postérieure à la date de
calcul.

## Séries admises

Une série admise est l'un des deux objets suivants, documenté explicitement :

1. le cours de clôture USD d'une part d'ETF capitalisante ; il représente un
   proxy de rendement total investissable, incluant le réinvestissement interne
   des distributions et les frais du fonds ;
2. un indice sous-jacent explicitement défini en **total return USD**.

Les informations suivantes sont obligatoires avant l'utilisation de chaque
série dans une recherche ou un backtest : identifiant stable (ticker/ISIN ou
code d'indice), fournisseur, définition (ETF ou indice, price/net/gross total
return), devise, place de cotation si applicable, fuseau/heure de clôture,
période couverte, date d'ingestion et règle de disponibilité historique.

Une clôture ne peut devenir exploitable qu'après son heure de disponibilité
documentée. Le moteur d'indicateurs ne remplit ni les jours sans observation ni
les niveaux manquants ; l'appelant lui fournit uniquement les observations
disponibles au moment ``as_of``.

## ETF et indice sous-jacent

Un indice peut prolonger un historique antérieur à la création de l'ETF, mais
les deux restent des séries distinctes. Il est interdit de les concaténer ou
de les raccorder sans un modèle explicite, une période de recouvrement, une
validation de tracking difference et un libellé de proxy historique. Les frais,
retenues fiscales, règles de rebalancement, horaires et calendriers peuvent
différer.

Le benchmark World requis par le momentum relatif est lui aussi USD. Il doit
être une série World clairement définie et admissible selon ce même contrat ;
il n'est pas une couverture de change ni une approximation de la performance
future d'un portefeuille en EUR.

## Conventions du moteur P0

Les fenêtres sont des nombres d'observations de bourse réellement présentes,
avec 252 séances par an pour l'annualisation. À une date donnée, chaque calcul
n'emploie que la valeur courante et ses observations antérieures :

- rendement et momentum à ``N`` séances : ``P[t] / P[t-N] - 1`` ;
- SMA : moyenne des ``N`` derniers niveaux ; distance : ``P[t] / SMA[t] - 1`` ;
- momentum relatif World : ``(1 + r_ETF) / (1 + r_World) - 1`` sur les mêmes
  dates observées ;
- volatilité réalisée : écart-type échantillonnal (`ddof=1`) des ``N`` derniers
  rendements simples, multiplié par ``sqrt(252)`` ;
- RSI 14 : lissage de Wilder, initialisé après 14 variations ;
- z-score : moyenne et écart-type échantillonnal des ``N`` derniers niveaux,
  valeur indéfinie si l'écart-type est nul ;
- drawdown ATH : niveau courant sur maximum historique moins un ; drawdown 252
  : niveau courant sur maximum glissant 252 séances moins un.

Une fenêtre insuffisante, une valeur absente ou des calendriers ETF/World non
communs produit une valeur manquante, jamais une interpolation implicite.
