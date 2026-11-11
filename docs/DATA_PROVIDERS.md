# Architecture des Fournisseurs de Données (Data Providers)

Le **Portfolio Engine** utilise plusieurs fournisseurs. Le caractère point-in-time et la reproductibilité dépendent des données effectivement importées et du parcours de calcul.

---

## 1. Matrice des 6 Fournisseurs de Données

| Fournisseur | Classe Python | Authentification | Domaine de Données | Caractéristiques Clés |
| :--- | :--- | :---: | :--- | :--- |
| **Yahoo Finance** | `YahooProvider` | Gratuit (Aucune) | • Bougies OHLCV<br>• Dividendes & Splits<br>• Multiples des holdings d'ETF | • Données corporate actions pour le Total Return.<br>• Ratios pondérés des paniers d'ETF (P/E, P/B, Yield). |
| **Stooq** | `StooqProvider` | Gratuit (Aucune) | • Bougies OHLCV EOD | • Historique propre pour actions et ETF mondiaux. |
| **FRED** | `FredProvider` | Gratuit (Aucune) | • Séries macroéconomiques actuelles | • Rendements souverains 10 ans (US, Allemagne, Japon).<br>• Taux directeurs (Fed Funds, BCE, BoJ).<br>• OECD CLI, spreads High Yield OAS. |
| **ALFRED** | `AlfredProvider` | Gratuit (Aucune) | • Séries macroéconomiques Point-in-Time | • Instantanés historiques explicites (*vintages*).<br>• Couverture à vérifier avant utilisation. |
| **Finnhub** | `FinnhubProvider` | Clé API (Plan Gratuit) | • Fondamentaux d'actions individuelles<br>• Profils & SEC Filings<br>• Transactions d'initiés & Consensus | • 80+ ratios financiers certifiés pour actions.<br>• Recommandations sell-side (*Buy/Hold/Sell*). |
| **Robert Shiller** | `ShillerProvider` | Gratuit (Yale / Multpl) | • Historique séculaire S&P 500 (1871–présent) | • Cyclically Adjusted P/E (Shiller CAPE 10 ans).<br>• P/E et Dividend Yield séculaires réels. |

---

## 2. Finnhub : Données Gratuites vs Données Payantes

### ✅ Disponible sur le plan gratuit (HTTP 200)
- **Métriques fondamentales (`/stock/metric?metric=all`)** : Plus de 80 ratios sur les actions individuelles (P/E, P/B, EV/EBITDA, ROE, Beta, marges, 52w High/Low).
- **Profil d'entreprise (`/stock/profile2`)** : Capitalisation boursière, actions en circulation (*sharesOutstanding*), secteur GICS, pays.
- **Surprises sur résultats (`/stock/earnings`)** : Historique des BPA réels vs consensus attendu.
- **Recommandations analystes (`/stock/recommendation`)** : Répartition mensuelle (*Strong Buy, Buy, Hold, Sell*).
- **Transactions & Sentiment d'initiés (`/stock/insider-transactions`)** : Achats/ventes des dirigeants déclarés à la SEC.
- **Cotations temps réel (`/quote`)** : Dernier cours, variations jour, plus haut/bas.

### 🔒 Bloqué sur le plan gratuit (HTTP 403 - Réservé aux offres 50$+ / mois)
- Calendrier macroéconomique (`/calendar/economic`) *(Couvert par nos connecteurs alternatifs)*.
- Bougies historiques OHLCV (`/stock/candle`) *(Couvert par Stooq et Yahoo)*.
- Consensus prévisionnels détaillés (`/stock/eps-estimate`, `/stock/revenue-estimate`).
- Multiples de portefeuille des ETF (`/etf/holdings`) *(Couvert par Yahoo / Morningstar)*.

---

## 3. Règle d'Intégrité ALFRED (Point-in-Time)

Les séries FRED courantes peuvent contenir des révisions et ne constituent pas des données historiques point-in-time. La classification macro exige des instantanés ALFRED explicitement importés ; un ancien enregistrement `alfred` est ignoré car son heure de disponibilité est ambiguë. Les nouveaux enregistrements sont marqués `alfred_next_day` et utilisables à partir de minuit UTC le lendemain du millésime.

```python
from datetime import date
from portfolio_engine.data.store import DataStore

store = DataStore("data/portfolio_engine.duckdb")
count = store.import_alfred_vintages(
    ["CPIAUCSL", "INDPRO"], date(2018, 1, 1), date(2021, 1, 1),
    [date(2020, 1, 15), date(2020, 2, 15)],
)
```

La date de fin est exclusive. Cet exemple illustre deux instantanés : **il ne suffit pas à couvrir une analyse historique**. Définir un calendrier suffisamment dense, importer toutes les séries nécessaires et vérifier la couverture ; les instantanés ne reconstituent pas les publications manquantes. Le classifieur renvoie un résultat vide lorsque les données nécessaires manquent. Il ne télécharge pas automatiquement FRED pour les remplacer. Les clés actuelles ne distinguent pas les fournisseurs : une collision entre sources est refusée et nécessite une résolution explicite. Une réimportation de la même source peut remplacer la valeur de cette clé ; ce stockage ne constitue pas un archivage immuable.

---

## 4. Cache & Persistance DuckDB

Toutes les données téléchargées sont automatiquement persistées dans la base DuckDB locale (`data/portfolio_engine.duckdb`) pour éviter les requêtes réseau répétitives :

1. **`market_bars`** : Données OHLCV brutes indexées par `(symbol, timestamp)`.
2. **`corporate_actions`** : Dividendes détachés et splits indexés par `(symbol, timestamp, action_type)`.
3. **`macro_series`** : Séries macroéconomiques et séculaires indexées par `(series_id, observation_date, publication_date)`.

### Mécanismes de synchronisation
- `store.ensure_macro_series(series_ids, start, end)` : Vérifie la présence et la fraîcheur des séries macro en base. Télécharge automatiquement les séries manquantes et les met en cache.
- `store.ensure_market_data(symbols, start, end)` : Vérifie l'historique de cours des actifs du portefeuille.
