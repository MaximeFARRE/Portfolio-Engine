"""Isolated synthetic data for browser integration tests."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd
import uvicorn

temp = TemporaryDirectory(prefix="portfolio-engine-e2e-")
os.environ["PORTFOLIO_ENGINE_EXPERIMENTS_DB"] = str(Path(temp.name) / "experiments.db")
os.environ["PORTFOLIO_ENGINE_LIVE_DB"] = str(Path(temp.name) / "live.db")
os.environ["PORTFOLIO_ENGINE_JOBS_DB"] = str(Path(temp.name) / "jobs.db")

from portfolio_engine import data
from portfolio_engine.api import app
from portfolio_engine.strategy_lab.runs import ExperimentStore

dates = pd.bdate_range("2019-01-01", "2025-12-31")
x = np.arange(len(dates))
prices = pd.DataFrame({
    "AUDITX": 100 * np.exp(.00031 * x + .045 * np.sin(x / 12)),
    "AUDITY": 85 * np.exp(.00021 * x + .055 * np.cos(x / 16)),
}, index=dates)


def metadata(asset):
    if asset not in prices:
        raise KeyError(asset)
    return {"series_id": asset, "provider": "synthetic", "name": f"Série {asset}",
            "kind": "market", "value_kind": "price", "frequency": "D", "currency": "USD",
            "adjustment": "raw", "metadata": {"adjusted_close": "split and dividend adjusted"}}


def get_prices(asset, *, start, end):
    return pd.DataFrame({"adjusted_close": prices.loc[start:end, asset]})


def search(query):
    return pd.DataFrame([metadata(asset) for asset in prices if query.upper() in asset])


data.metadata, data.get_prices, data.search = metadata, get_prices, search
data.health = lambda: pd.DataFrame([
    {"series_id": asset, "issues": "", "stale": False, "last_sync_status": "success"}
    for asset in prices
])
store = ExperimentStore()
base = {"initial_weights": {"AUDITX": .6, "AUDITY": .4}, "currency": "USD", "fee_rate": .001}
strategy = {"name": "sma", "params": {"window": 20}, "frequency": "monthly"}
active = {**base, "strategy": strategy, "availability": "assumed_next_session"}
backtest = {**active, "start": "2022-01-03", "end": "2024-12-31"}
store.save("strategy", strategy, {"strategy_config": strategy, "backtest_config": backtest}, name="SMA test")
store.run("backtest", backtest, name="Backtest test")
uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
