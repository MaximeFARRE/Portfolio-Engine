"""Independent tests for the local SQLite + ThreadPool async JobManager and SSE endpoints."""

import json
import time

from fastapi.testclient import TestClient

from portfolio_engine.api import create_app
from portfolio_engine.jobs import JobManager
from portfolio_engine.live import LiveStore
from portfolio_engine.strategy_lab.runs import ExperimentStore


def test_job_manager_submit_complete_and_sse_stream(tmp_path, market_prices):
    import numpy as np
    import pandas as pd

    dates = pd.bdate_range("2024-01-02", periods=30)
    rng = np.random.default_rng(7)
    frame = pd.DataFrame(
        {
            "A": 100.0 * np.exp(np.cumsum(rng.normal(0.001, 0.01, len(dates)))),
            "B": 100.0 * np.exp(np.cumsum(rng.normal(0.0005, 0.008, len(dates)))),
        },
        index=dates,
    )
    market_prices(frame)

    exp_store = ExperimentStore(tmp_path / "experiments.db")
    live_store = LiveStore(tmp_path / "live.db")
    jobs = JobManager(exp_store, tmp_path / "jobs.db")

    client = TestClient(
        create_app(store=exp_store, live_store=live_store, job_manager=jobs),
        base_url="http://127.0.0.1",
    )

    resp = client.post(
        "/api/v1/jobs",
        json={
            "kind": "optimize",
            "name": "HRP Async",
            "config": {
                "mode": "single",
                "assets": ["A", "B"],
                "start": dates[0].date().isoformat(),
                "end": dates[-1].date().isoformat(),
                "currency": "USD",
                "method": "hrp",
            },
        },
    )
    assert resp.status_code == 202, resp.text
    job = resp.json()
    job_id = job["id"]
    assert job["status"] in {"queued", "running", "completed"}

    # Stream SSE frames until terminal event
    frames = list(jobs.stream_events(job_id, poll_interval=0.02))
    assert len(frames) >= 1
    last_payload = json.loads(frames[-1].removeprefix("data: ").strip())
    assert last_payload["status"] == "completed"
    assert last_payload["progress"] == 1.0
    assert last_payload["experiment_id"] is not None

    # Verify HTTP GET /jobs/{id} and /jobs list
    detail = client.get(f"/api/v1/jobs/{job_id}")
    assert detail.status_code == 200
    assert detail.json()["status"] == "completed"

    listing = client.get("/api/v1/jobs")
    assert listing.status_code == 200
    assert any(j["id"] == job_id for j in listing.json())

    # Cancelling an already-completed job is idempotent
    cancel = client.post(f"/api/v1/jobs/{job_id}/cancel")
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "completed"


def test_job_manager_records_failure_cleanly(tmp_path):
    exp_store = ExperimentStore(tmp_path / "experiments.db")
    jobs = JobManager(exp_store, tmp_path / "jobs.db")
    rec = jobs.submit("backtest", {"initial_weights": {"UNKNOWN_SERIES": 1.0}, "start": "2020-01-01", "end": "2020-02-01", "currency": "USD"})
    for _ in range(50):
        cur = jobs.get(rec.id)
        if cur.status in {"failed", "completed"}:
            break
        time.sleep(0.05)
    cur = jobs.get(rec.id)
    assert cur.status == "failed"
    assert cur.error is not None
