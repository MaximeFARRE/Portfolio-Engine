# Moniteur Multi-Régional d'Actions (Equity Market Monitor)

Le **Moniteur Multi-Régional d'Actions** fournit un cadre d'évaluation quantitatif et comparatif sur 4 grandes zones géographiques :
1. **États-Unis** (`us`, proxy de référence : SPDR S&P 500 ETF `SPY`)
2. **Europe (Zone Euro)** (`europe`, proxy : iShares MSCI Eurozone ETF `EZU`)
3. **Japon / Asie Développée** (`japan`, proxy : iShares MSCI Japan ETF `EWJ`)
4. **Marchés Émergents** (`em`, proxy : iShares MSCI Emerging Markets ETF `EEM`)

---

## 1. Les 7 Piliers d'Analyse Régionale

Pour chaque région, le moniteur calcule rigoureusement 7 piliers sans approximations synthétiques :

### Pilier 1 — Valorisation & Prime de Risque Actions (ERP)
- **Multiples réels** : Trailing P/E, Price-to-Book (P/B) et Dividend Yield mesurés sur les détentions réelles (*holdings*) de l'ETF de référence.
- **Rendement Bénéficiaire (*Earnings Yield*)** :
  $$\text{Earnings Yield } (E/P) = \frac{100}{P/E_{\text{trailing}}}$$
- **Equity Risk Premium (Modèle de la Fed)** :
  $$\text{ERP} = \text{Earnings Yield} - Y_{10\text{Y, souverain}}$$
  - *États-Unis* : $EY - \text{US 10Y Treasury (FRED: DGS10)}$
  - *Europe* : $EY - \text{Allemagne 10Y Bund (FRED: IRLTLT01DEM156N)}$
  - *Japon* : $EY - \text{Japon 10Y JGB (FRED: IRLTLT01JPM156N)}$
  - *Émergents* : $EY - \text{US 10Y (taux de refinancement mondial)}$
- **Historique Séculaire (US)** : Percentiles et Z-scores Point-in-Time calculés via l'historique séculaire Robert Shiller (1871–présent) et Shiller CAPE.

### Pilier 2 — Fondamentaux Réalisés
- Priorité absolue aux métriques réalisées (croissance des bénéfices trailing YoY).
- Absence délibérée de consensus forward synthétique non vérifiable pour éviter d'introduire des chiffres factices.

### Pilier 3 — Cycle Macroéconomique (OECD CLI)
- Indicateurs avancés composites de l'OCDE (CLI Amplitude Adjusted) :
  - *États-Unis* : `USALOLITOAASTSAM`
  - *Europe* : `DEULOLITOAASTSAM` (Allemagne, proxy Eurozone core)
  - *Japon* : `JPNLOLITOAASTSAM`
  - *Émergents* : `CHNLOLITOAASTSAM` (Chine, ancre manufacturière émergente)
- **Métriques calculées** : Niveau normalisé (base 100), direction à 3 mois, direction à 12 mois et accélération de second ordre à 6 mois ($\Delta \text{direction}$).
- **Phases de cycle** : Expansion, Ralentissement (*Slowdown*), Contraction, Reprise (*Recovery*).

### Pilier 4 — Taux d'Intérêt & Politique Monétaire
- Taux directeurs : Fed Funds (`FEDFUNDS`), BCE Taux de Dépôt (`ECBDFR`), Banque du Japon Call Rate (`IRSTCI01JPM156N`).
- Rendement souverain 10 ans et taux réel 10 ans TIPS (`DFII10` pour les US).
- Pente de la courbe des taux 10Y-2Y (`T10Y2Y`).

### Pilier 5 — Crédit & Stress Financier
- Spreads High Yield Option-Adjusted (OAS) issus des indices ICE BofA :
  - US High Yield : `BAMLH0A0HYM2`
  - Euro High Yield : `BAMLHE00EHYIOAS`
  - Emerging Markets Corporate Plus : `BAMLEMCBPIOAS`
- Diagnostic : *Benign* (spread < 350 bps), *Elevated* (350-500 bps), *Stressed* (> 500 bps).

### Pilier 6 — Momentum de Prix & Régime de Tendance
- Rendements trailing : 1 mois, 3 mois, 6 mois, 12 mois.
- Position par rapport à la moyenne mobile 200 jours ($\text{Price} / \text{SMA}_{200} - 1$) et 50 jours.
- Volatilité réalisée 60 jours annualisée.
- Régime : *Bullish*, *Neutral*, *Bearish*.

### Pilier 7 — Devises & Conversion Investisseur EUR
- Suivi des séries de change FRED : EUR/USD (`DEXUSEU`), USD/JPY (`DEXJPUS`).
- Formule de conversion de performance pour l'investisseur dont la devise de référence est l'euro :
  $$R_{\text{EUR}} = (1 + R_{\text{local}}) \cdot (1 + R_{\text{fx}}) - 1$$

---

## 2. Spreads Relatifs vs États-Unis & Signaux Stratégiques

Pour chaque région non-américaine, le moteur calcule des métriques relatives par rapport aux US :
1. **Décote de valorisation P/E** :
   $$\text{Discount}_{\text{PE}} = \left(\frac{P/E_{\text{région}}}{P/E_{\text{US}}} - 1\right) \times 100\%$$
2. **Spread de Prime de Risque Actions (ERP Spread)** :
   $$\text{Spread}_{\text{ERP}} = \text{ERP}_{\text{région}} - \text{ERP}_{\text{US}}$$
3. **Différentiel d'accélération macroéconomique (CLI Accel Spread)** :
   $$\text{Spread}_{\text{CLI}} = \text{Accel}_{6\text{m, région}} - \text{Accel}_{6\text{m, US}}$$

### Signaux d'Attractivité Relatifs
- **Signal Décote Attractive** : Activé si la décote P/E dépasse -20% et que le percentile historique de valorisation relative est bas (< 40e percentile).
- **Signal Accélération Macro** : Activé si l'accélération du CLI de la région dépasse celle des US de plus de +0.10 point.

---

## 3. Interfaces & Accès

- **Studio Web SPA** : Onglet dédié `Equity Market Monitor` affichant les cartes de valorisation, jauges de percentiles et tableau comparatif des spreads.
- **REST API** : `GET /api/equity-monitor?as_of=YYYY-MM-DD`
- **Outil MCP** : `get_regional_equity_monitor(as_of)`
