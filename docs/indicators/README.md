# Indicateurs — handoff compact pour agents

## Lecture obligatoire et périmètre

Lire ce fichier avant tout travail indicateurs. Lire ensuite **un seul** contrat
spécialisé concerné. Le registre importé n'est requis qu'avant de choisir un
nouveau lot P1/P2.

Objectif actuel : données et indicateurs descriptifs, reproductibles et PIT ;
**aucune** règle d'allocation, de signal, d'exécution ou de stratégie.

## État livré

| Lot | Famille | État | Convention essentielle |
|---|---|---|---|
| P0 | Prix USD | livré | World `IWDA.L` USD capitalisant, série centrale ; pas de remplissage. |
| P0 | VIX | livré | CSV Cboe direct, 16:15 America/New_York ; percentiles 252/756 et VIX/RV20. |
| P1 | Prix locaux | livré | EMA, SMA200 slope, 12–1, SMA50/200, risque, World, EWMA, Bollinger, high 252. |
| P1 | BCE | livré | EUR/USD, €STR, courbe AAA 2Y/10Y/pente ; disponibilités BCE propres à chaque série. |
| P1 | Cboe | livré | VIX3M, VIX9D, VVIX, ratios VIX9D/VIX et VIX/VIX3M ; 16:15 ET. |
| P1 | OHLC | livré | ATR%14 et ADX14 Wilder sur OHLC placé sur l'échelle du rendement total. |

Tous restent descriptifs. Les prix Yahoo ne possèdent pas de millésimes
historiques : recherche/affichage, jamais preuve autonome de PIT révisé.

## Séries canoniques et disponibilité

- `IWDA.L` : ETF World USD capitalisant ; proxy investissable documenté du
  benchmark MSCI World Total Return et série centrale des indicateurs de prix.
- `SPY` : barres Yahoo + corporate actions en `market_bars` /
  `corporate_actions`; utilisé uniquement comme dénominateur du ratio VIX/RV20,
  qui décrit la volatilité implicite du S&P 500.
- `VIX`, `VIX3M`, `VIX9D`, `VVIX` : `CboeProvider`, clôture disponible à
  16:15 heure de New York. Les ratios exigent les dates communes.
- `ESTR` : BCE, J+1 TARGET après 09:00 CET.
- `EURUSD` : BCE, USD par EUR, J+1 TARGET par prudence.
- `ECB_EUR_YC_2Y`, `ECB_EUR_YC_10Y` : BCE AAA spot, publication 12:00 CET.

Ne pas remplacer silencieusement un ticker, une devise, un indice ou une
convention de rendement. Ne pas joindre deux calendriers autrement que par
intersection. Ne pas interpoler ou forward-fill.

## Code à modifier selon le besoin

| Besoin | Emplacement canonique |
|---|---|
| Provider Cboe/BCE/Yahoo | `src/portfolio_engine/data/providers.py` |
| Routage et cache | `src/portfolio_engine/data/store.py` |
| Rendement total / OHLC ajusté | `src/portfolio_engine/data/total_return.py` |
| Prix P0/P1 | `src/portfolio_engine/analytics/price_indicators.py` |
| VIX P0/P1 | `src/portfolio_engine/analytics/vix_indicators.py` |
| BCE P1 | `src/portfolio_engine/analytics/bce_market_indicators.py` |
| ADX/ATR P1 | `src/portfolio_engine/analytics/ohlc_indicators.py` |
| API/UI des indicateurs | `src/portfolio_engine/app/services.py` → `/api/market-indicators` |

La page Marchés rend des groupes dynamiques : ajouter une métrique au service,
pas de logique financière en JavaScript. La page Macro est hors périmètre sauf
demande explicite.

`/api/market-indicators` expose aussi une synthèse additive `summary` pour les
trois lectures de recherche : exposition World, contexte de volatilité et
contexte EUR obligations/monétaire. Le catalogue intégral demeure dans
`groups` et `details`; aucune section ne contient de signal d'allocation.

## Tests minimums

Tout calcul : valeur de référence, fenêtre insuffisante, absence de remplissage
et invariance aux données futures. Tout provider : réponse mockée, colonnes,
dates et disponibilité PIT. Toute intégration :
`test_market_indicators_service_imports_canonical_prices_and_vix`.

Commande ciblée du périmètre actuel :

```bash
uv run pytest tests/test_total_return.py tests/test_ohlc_indicators.py tests/test_price_indicators.py tests/test_price_indicators_p1.py tests/test_bce_market_indicators.py tests/test_vix_indicators.py tests/test_data_providers.py tests/test_data_store.py tests/test_app.py::test_market_indicators_service_imports_canonical_prices_and_vix -q
```

## Prochain backlog admissible

1. Breadth proxy ETF sectoriels, sous son vrai nom et avec l'effectif connu ;
   jamais breadth des constituants.
2. Holdings actuels horodatés, descriptifs seulement ; aucune rétroprojection.
3. FRED/ALFRED ou crédit uniquement après calendrier de publication et vintages.

ADX/ATR, les Cboe P1 et les dérivés BCE sont déjà faits : ne pas les recréer.

## Documents à ouvrir seulement au besoin

- Prix P0 : `PRIX_USD_P0.md`; prix P1 : `PRIX_USD_P1.md`.
- BCE : `BCE_MARCHE_P1.md`; Cboe : `CBOE_VOLATILITE_P1.md`; OHLC :
  `OHLC_AJUSTE_P1.md`.
- Zones descriptives de la page Marchés : `ZONES_MARCHE.md`.
- Registre et sources archivés : `reference_2026-11-07/`. Les décisions
  postérieures de ce README et des contrats spécialisés prévalent.
