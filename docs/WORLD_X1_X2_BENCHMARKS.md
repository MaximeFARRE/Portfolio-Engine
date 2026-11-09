# Benchmarks USD — MSCI World x1 / x2 / T-Bills 3 mois

## Convention retenue

Le premier jeu de benchmarks est entièrement en **USD**, sans conversion de
change. Il est conçu pour une fenêtre commune commençant à la première clôture
quotidienne effectivement fournie par MSCI : **29 décembre 2000** (à vérifier
à chaque téléchargement et à conserver dans les métadonnées de l'expérience).

| Composant | Série | Statut |
|---|---|---|
| `WORLD_X1` | MSCI World Net Total Return USD, `MSCI:990100:NETR` | Indice officiel |
| `WORLD_X2` | Proxy journalier construit avec `daily_reset_leveraged_proxy` | Proxy de recherche validé séparément |
| `USD_TBILL_3M` | Portefeuille roulant de T-Bills US 3 mois, marqué avec `DTB3` | Proxy de réserve, non négociable tel quel |

Un ETF réellement négociable de même fonction est **SHV**, iShares 0–1 Year
Treasury Bond ETF : il vise les Treasuries à échéance résiduelle inférieure ou
égale à un an et sa duration effective était de 0,29 an. Sa date de lancement
est le 5 janvier 2007 : il ne peut donc pas être utilisé comme série investissable
depuis 2000. Il sert uniquement de contrôle économique postérieur à cette date,
pas à étendre artificiellement son historique.

## Réserve à trois mois

`DTB3` est un taux secondaire quotidien de Treasury Bill américain trois mois,
publié sur base d'escompte. Ce n'est pas un indice total return : l'appliquer
directement comme `taux / 360` ignorerait la petite variation de prix provoquée
par les changements de taux.

`rolling_three_month_treasury_bill_levels` construit donc un portefeuille qui :

1. achète un T-Bill de maturité constante 91 jours ;
2. le marque à la maturité résiduelle à la date suivante avec le fixing alors
   observable ;
3. le roule immédiatement dans un nouveau T-Bill trois mois.

Pour un taux d'escompte annuel `d_t`, l'achat vaut
`1 - d_t × 91 / 360`. Après `Delta t` jours calendaires, la valeur marquée est
`1 - d_(t+1) × (91 - Delta t) / 360`. Les fixings sont alignés *as-of* : une
absence de taux est comblée seulement avec le dernier fixing passé ; une absence
en début de période ou un prix non positif échoue explicitement.

Cette poche est un proxy prudent de duration proche de trois mois, pas une VL
d'ETF. Les données de marché doivent rester identifiées `proxy` dans le run.

## Benchmarks calculés

`build_world_x1_x2_benchmarks` produit :

| ID | Allocation |
|---|---|
| B1 | 100 % `WORLD_X1` |
| B2 | 100 % `WORLD_X2` |
| B3-D | 70 % x1 / 0 % x2 / 30 % réserve |
| B3-M | 30 % x1 / 40 % x2 / 30 % réserve (exposition 110 %) |
| B3-O | 0 % x1 / 70 % x2 / 30 % réserve (exposition 140 %) |
| B3-A | 0 % x1 / 100 % x2 / 0 % réserve (exposition 200 %) |

Tous utilisent le même moteur d'exécution : un signal observé à la clôture `t`
est exécuté à l'observation suivante. B1/B2 entrent ainsi à la deuxième
observation ; B3 est rééquilibré en fin de semaine par défaut (ou toutes les
deux semaines, mensuellement ou trimestriellement), avec dérive des poids entre
deux ordres et la même configuration de frais/slippage que les stratégies.
Les niveaux x2 sont déjà nets de leur financement et, le cas échéant, des frais
de wrapper choisis à leur construction : le moteur de benchmark ne déduit pas
deux fois ces coûts.

## Préparation du run

1. Charger et archiver `MSCI:990100:NETR` avec `MsciProvider`.
2. Charger `DTB3` via `FredProvider`; conserver la date de téléchargement et
   le timestamp de disponibilité. Une indisponibilité FRED bloque le run, elle
   ne déclenche aucun rendement de réserve inventé.
3. Préparer la courbe de financement USD du proxy x2 (SOFR depuis sa première
   publication, avec le substitut historique choisi et documenté avant le run).
4. Construire `WORLD_X2`, puis `USD_TBILL_3M`, et passer les trois séries USD
   complètes au constructeur de benchmarks.
5. Enregistrer la provenance, l'intervalle commun, les frais et les coûts de
   transaction dans l'expérience avant de lancer une stratégie.

## Sources

- [MSCI World Net Total Return USD](https://www.msci.com/indexes/index/990100).
- [FRED DTB3 — 3-Month Treasury Bill Secondary Market Rate, Discount Basis](https://fred.stlouisfed.org/series/DTB3).
- [iShares SHV fact sheet](https://www.ishares.com/us/literature/fact-sheet/shv-ishares-short-treasury-bond-etf-fund-fact-sheet-en-us.pdf).
