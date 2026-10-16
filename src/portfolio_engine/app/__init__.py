"""Portfolio Engine Web Application and Studio."""

from __future__ import annotations

# In local research mode, expose the full research FastAPI app.
# In serverless cloud mode, fall back to the lightweight decoupled API app.
try:
    from portfolio_engine.app.api import app
except (ImportError, ModuleNotFoundError):
    try:
        from portfolio_engine.app.light_api import app
    except (ImportError, ModuleNotFoundError):
        app = None  # type: ignore[assignment]

__all__ = ["app"]
