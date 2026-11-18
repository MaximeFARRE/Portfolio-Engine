# Données FactSet : import de recherche

L'archive transmise le 16 novembre 2026 est conservée localement sous
`data/research/factset_2026-11-16/raw/`. Les trois exports Price History sont
normalisés dans `data/research/factset_2026-11-16/normalized/`. Ces fichiers
sont exclus de Git par `/data/`. Le manifeste associé indique les empreintes
SHA-256 des sources, leur couverture, les devises et les limites connues.

- `MS139003` : MSCI World x2 en USD selon l'utilisateur ; la devise ne figure pas dans le classeur.
  Seul le niveau `Total Return (Gross, Unhedged)` est présent, sans cours ni VL.
- `LQQ-FR` : ETF Nasdaq-100 x2, cotation Euronext Paris en EUR.
- `DBPG-DE` : ETF S&P 500 x2, cotation Xetra en EUR.

Pour les ETF, `price`, `nav` et `total_return_gross` restent des colonnes
séparées. La nature exacte de l'ajustement des cours et la comparabilité du
rendement brut avec les données d'exécution restent à vérifier. Ne pas ajouter
un second levier aux séries x2 ni appliquer une seconde fois des dividendes ou
frais déjà compris dans les niveaux fournis. Les observations de week-end sont
conservées et marquées ; les jours fériés, les heures de disponibilité et les
cours exécutables ne sont pas qualifiés. Le World x2 est un niveau de rendement,
pas un cours de transaction. Ces données sont conservées dans `factset_snapshots` et `factset_history`,
séparément de `market_bars`. Elles sont utilisables dans le moteur Python comme
proxys de recherche, mais ne représentent pas des cours d’exécution validés.

Les deux autres classeurs contiennent des formules FactSet et des erreurs
`#NAME?`, `#REF!` ou `#Calc` en cache, pas des historiques exploitables. Il
faudra les recalculer avec FactSet et exporter les valeurs. L'archive fournie
ne contient pas les trois indices x1 et la réserve nécessaires aux stratégies.

Pour reproduire la conversion dans un nouveau dossier vide :

```sh
uv run --with openpyxl python -m portfolio_engine.data.factset \
  data/research/factset_2026-11-16/raw \
  data/research/factset_2026-11-16/normalized-copy
```

La conversion utilise `openpyxl` uniquement pour lire les classeurs ; elle ne
change aucune base de données. Elle conserve les dates présentes sans remplir
les trous. Les calendriers de négociation et les conventions de valorisation doivent être
confirmés avant toute intégration dans un backtest exécutable.


## Chargement et backtest de recherche

La base locale contient le snapshot identifié par le hash du manifeste et des
CSV normalisés. La fonction `research_prices` renvoie séparément les cours et
les niveaux de rendement brut pour le moteur commun. Les ETF excluent les
week-ends et les lignes sans volume positif : ce filtre prudent n'est pas un
calendrier de bourse validé et peut omettre des séances réelles. Aucun cours
n'est interpolé. La devise du portefeuille doit correspondre à celle des
séries ; la conversion de change n'est pas implicite.

```python
from portfolio_engine.data.store import DataStore
from portfolio_engine.data.factset_store import research_prices
from portfolio_engine.backtest import run_backtest
from portfolio_engine.core import Instrument
from portfolio_engine.portfolio import Allocation

store = DataStore("data/portfolio_engine.duckdb")
snapshot = store._conn.execute(
    "SELECT snapshot_id FROM factset_snapshots ORDER BY snapshot_id LIMIT 1"
).fetchone()[0]
prices, total_returns = research_prices(
    store._conn, ["LQQ-FR"], "2020-01-01", "2021-01-01", snapshot_id=snapshot
)
first = prices.index[0]
result = run_backtest(
    prices, {first: Allocation({Instrument("LQQ-FR", "EUR"): 1.0})},
    initial_cash=100.0, base_currency="EUR", total_return_prices=total_returns,
)
store.close()
```

Cet exemple utilise les coûts par défaut du moteur (zéro) et une exécution à
la séance fournie suivante. Il s'agit d'un contrôle de fonctionnement, pas
d'une validation des résultats du rapport. `MS139003` est un indice World x2
en USD, non négociable : l'utiliser comme prix fictif exige explicitement
`allow_index_proxy=True`. Les actifs EUR et USD ne sont pas combinables dans
ce chargeur sans conversion de change explicite. Le Studio et les backtests MCP utilisent ces tables en sélectionnant les
symboles `LQQ-FR`, `DBPG-DE` ou `MS139003`. Les sources FactSet et Yahoo ne
sont pas combinées automatiquement ; le World USD et les ETF EUR ne peuvent
pas être combinés sans conversion de change. Sélectionner un benchmark FactSet
de même devise que le portefeuille. Le choix du World dans le Studio ou MCP
utilise son indice comme proxy non négociable, sans le transformer en ETF réel.

Un contrôle buy-and-hold sur un historique est aussi disponible en ligne de
commande (coûts en points de base par côté) :

```sh
uv run python scripts/backtest_factset.py LQQ-FR --start 2020-01-01 --end 2021-01-01 --cost-bps 5
```

Pour l'indice World, remplacer `LQQ-FR` par `MS139003` et ajouter
`--allow-index-proxy`. La date de fin est exclusive. Si l'application tient
un verrou exclusif sur la base DuckDB, l'arrêter avant cette commande.
