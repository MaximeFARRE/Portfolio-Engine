# Architecture des Fournisseurs de Données (Data Providers)

Le **Portfolio Engine** s'appuie sur une couche d'ingestion modulaire et découplée, garantissant l'intégrité financière, l'absence de biais de regard (*look-ahead bias*) et la reproductibilité des calculs.

---

## 1. Matrice des 6 Fournisseurs de Données

| Fournisseur | Classe Python | Authentification | Domaine de Données | Caractéristiques Clés |
| :--- | :--- | :---: | :--- | :--- |
| **Yahoo Finance** | `YahooProvider` | Gratuit (Aucune) | • Bougies OHLCV<br>• Dividendes & Splits<br>• Multiples des holdings d'ETF | • Données corporate actions pour le Total Return.<br>• Ratios pondérés des paniers d'ETF (P/E, P/B, Yield). |
| **Stooq** | `StooqProvider` | Gratuit (Aucune) | • Bougies OHLCV EOD | • Historique propre pour actions et ETF mondiaux. |
| **FRED** | `FredProvider` | Gratuit (Aucune) | • Séries macroéconomiques actuelles | • Rendements souverains 10 ans (US, Allemagne, Japon).<br>• Taux directeurs (Fed Funds, BCE, BoJ).<br>• OECD CLI, spreads High Yield OAS. |
| **ALFRED** | `AlfredProvider` | Gratuit (Aucune) | • Séries macroéconomiques Point-in-Time | • Millésimes d'archives (*vintages*) stricts.<br>• Élimine le biais de révision historique. |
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

Pour éviter tout biais de regard sur les données macroéconomiques sujettes à révisions ultérieures (PIB, Inflation CPI, Production industrielle) :
- Les backtests macroéconomiques rigoureux requièrent l'utilisation d'`AlfredProvider` avec un paramètre explicite `vintage_date`.
- Le moteur interdit de faire passer une série révisée FRED pour une série Point-in-Time non révisée.

---

## 4. Cache & Persistance DuckDB

Toutes les données téléchargées sont automatiquement persistées dans la base DuckDB locale (`data/portfolio_engine.duckdb`) pour éviter les requêtes réseau répétitives :

1. **`market_bars`** : Données OHLCV brutes indexées par `(symbol, timestamp)`.
2. **`corporate_actions`** : Dividendes détachés et splits indexés par `(symbol, timestamp, action_type)`.
3. **`macro_series`** : Séries macroéconomiques et séculaires indexées par `(series_id, observation_date, publication_date)`.

### Mécanismes de synchronisation
- `store.ensure_macro_series(series_ids, start, end)` : Vérifie la présence et la fraîcheur des séries macro en base. Télécharge automatiquement les séries manquantes et les met en cache.
- `store.ensure_market_data(symbols, start, end)` : Vérifie l'historique de cours des actifs du portefeuille.
