"""Vercel Serverless Function entrypoint for Portfolio Engine Cloud API."""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure src directory is in sys.path
SRC_PATH = Path(__file__).resolve().parent.parent / "src"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from portfolio_engine.app.light_api import app

# Export ASGI app for Vercel Python runtime
__all__ = ["app"]
