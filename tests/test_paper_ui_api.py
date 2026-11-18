from datetime import UTC, datetime

from fastapi.testclient import TestClient

from portfolio_engine.app.api import app
from portfolio_engine.data import DataStore, InstrumentRecord, MarketBar
from portfolio_engine.portfolio.mandate import MandateRules, UcitsMode
from portfolio_engine.portfolio.managed import create_managed_portfolio


def test_paper_status_currency_dates_and_history(monkeypatch):
    store = DataStore(':memory:')
    store.insert_instruments([InstrumentRecord('SPY', 'SPY', 'etf', 'USD')])
    dt = datetime(2024, 1, 2, 16, tzinfo=UTC)
    store.insert_market_bars([MarketBar('SPY', dt, 100, 100, 100, 100, 1, 'test')])
    create_managed_portfolio(store, 'Paper', 'passive', 10000, {'SPY': 1}, 'SPY',
                             MandateRules(ucits_mode=UcitsMode.DISABLED, min_cash_pct=0, max_cash_pct=1),
                             base_currency='USD', portfolio_id='paper_test', execute_initial_allocation=False)
    monkeypatch.setattr('portfolio_engine.data.store.get_default_datastore', lambda: store)
    client = TestClient(app)
    status = client.get('/api/funds/paper_test/status').json()
    assert status['base_currency'] == 'USD'
    assert status['ucits_mode'] == 'disabled'
    assert status['oldest_price_date'] is None
    history = client.get('/api/funds/paper_test/history')
    assert history.status_code == 200
    assert len(history.json()['valuations']) == 1
    assert history.json()['orders'] == []
    assert client.get('/api/funds/absent/history').status_code == 404
