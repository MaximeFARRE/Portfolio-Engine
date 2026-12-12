"""Lightweight local SQLite + ThreadPool job runner with SSE progress streaming."""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
from threading import Lock
import time
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel

from portfolio_engine.strategy_lab.runs import (
    ExperimentStore,
    execute,
    json_ready,
    summarize,
)

JobStatus = Literal["queued", "running", "completed", "failed", "cancelled"]
TERMINAL_STATUSES = frozenset({"completed", "failed", "cancelled"})


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class JobRecord(BaseModel):
    """Typed status snapshot for an asynchronous Strategy Lab calculation job."""

    id: str
    kind: str
    name: str | None = None
    status: JobStatus
    progress: float = 0.0
    message: str | None = None
    experiment_id: str | None = None
    summary: dict[str, Any] | None = None
    error: str | None = None
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None


class JobManager:
    """SQLite-backed local asynchronous job queue for long Strategy Lab runs."""

    def __init__(
        self,
        experiment_store: ExperimentStore,
        path: str | Path | None = None,
        *,
        max_workers: int = 2,
    ) -> None:
        self.experiment_store = experiment_store
        self.path = Path(
            path or os.environ.get("PORTFOLIO_ENGINE_JOBS_DB") or "~/.portfolio_engine/jobs.db"
        ).expanduser()
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="pe-job")
        self._lock = Lock()
        self._cancelled: set[str] = set()
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL")
        return conn

    def _ensure_schema(self) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    name TEXT,
                    status TEXT NOT NULL,
                    progress REAL NOT NULL DEFAULT 0.0,
                    message TEXT,
                    experiment_id TEXT,
                    summary_json TEXT,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT
                )
                """
            )

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> JobRecord:
        return JobRecord(
            id=row["id"],
            kind=row["kind"],
            name=row["name"],
            status=row["status"],
            progress=float(row["progress"]),
            message=row["message"],
            experiment_id=row["experiment_id"],
            summary=json.loads(row["summary_json"]) if row["summary_json"] else None,
            error=row["error"],
            created_at=row["created_at"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
        )

    def _update(self, job_id: str, **fields: Any) -> None:
        if not fields:
            return
        cols = ", ".join(f"{k} = ?" for k in fields)
        vals = list(fields.values()) + [job_id]
        with closing(self._connect()) as conn, conn:
            conn.execute(f"UPDATE jobs SET {cols} WHERE id = ?", vals)  # noqa: S608

    def get(self, job_id: str) -> JobRecord:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            raise KeyError(f"Unknown job {job_id!r}")
        return self._row_to_record(row)

    def list(self, *, limit: int = 50) -> list[JobRecord]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (max(1, min(limit, 200)),)
            ).fetchall()
        return [self._row_to_record(r) for r in rows]

    def submit(
        self,
        kind: str,
        config: dict[str, Any],
        *,
        name: str | None = None,
        save: bool = True,
    ) -> JobRecord:
        job_id = uuid4().hex[:12]
        now = _utc_now()
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO jobs (id, kind, name, status, progress, message, created_at)
                VALUES (?, ?, ?, 'queued', 0.0, 'En attente…', ?)
                """,
                (job_id, kind, name, now),
            )
        self._executor.submit(self._run_job, job_id, kind, config, name, save)
        return self.get(job_id)

    def cancel(self, job_id: str) -> JobRecord:
        rec = self.get(job_id)
        if rec.status in TERMINAL_STATUSES:
            return rec
        with self._lock:
            self._cancelled.add(job_id)
        if rec.status == "queued":
            self._update(
                job_id,
                status="cancelled",
                message="Annulé avant exécution",
                finished_at=_utc_now(),
            )
        else:
            self._update(job_id, message="Annulation demandée…")
        return self.get(job_id)

    def _is_cancelled(self, job_id: str) -> bool:
        with self._lock:
            return job_id in self._cancelled

    def _run_job(
        self,
        job_id: str,
        kind: str,
        config: dict[str, Any],
        name: str | None,
        save: bool,
    ) -> None:
        if self._is_cancelled(job_id):
            self._update(
                job_id, status="cancelled", message="Annulé", finished_at=_utc_now()
            )
            return
        self._update(
            job_id,
            status="running",
            progress=0.15,
            message=f"Exécution {kind}…",
            started_at=_utc_now(),
        )
        try:
            result = execute(kind, config, store=self.experiment_store)
            if self._is_cancelled(job_id):
                self._update(
                    job_id,
                    status="cancelled",
                    message="Annulé par l'utilisateur",
                    finished_at=_utc_now(),
                )
                return
            self._update(job_id, progress=0.85, message="Enregistrement du résultat…")
            exp_id: str | None = None
            if save:
                saved = self.experiment_store.save(kind, config, result, name=name)
                exp_id = saved["id"]
            summary = json_ready(summarize(kind, result))
            self._update(
                job_id,
                status="completed",
                progress=1.0,
                message="Terminé",
                experiment_id=exp_id,
                summary_json=json.dumps(summary, allow_nan=False),
                finished_at=_utc_now(),
            )
        except Exception as exc:
            self._update(
                job_id,
                status="failed",
                message="Échec du calcul",
                error=str(exc),
                finished_at=_utc_now(),
            )

    def stream_events(self, job_id: str, *, poll_interval: float = 0.25) -> Iterator[str]:
        """Yield Server-Sent Events (SSE) JSON frames until the job reaches a terminal state."""
        last_payload = ""
        while True:
            rec = self.get(job_id)
            payload = rec.model_dump_json()
            if payload != last_payload:
                yield f"data: {payload}\n\n"
                last_payload = payload
            if rec.status in TERMINAL_STATUSES:
                break
            time.sleep(poll_interval)
