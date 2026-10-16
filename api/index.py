"""Vercel Serverless Function entrypoint for Portfolio Engine Cloud API."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from urllib.parse import parse_qs

# Ensure src directory is in sys.path
SRC_PATH = Path(__file__).resolve().parent.parent / "src"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from portfolio_engine.app.light_api import app

logger = logging.getLogger(__name__)


class VercelPathFixMiddleware:
    """Restores original request path when Vercel rewrites incoming requests to /api/index.py."""

    def __init__(self, inner_app):
        self.inner_app = inner_app

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http":
            raw_path = scope.get("path", "")
            headers = dict(scope.get("headers", []))
            forwarded_uri = headers.get(b"x-forwarded-uri", b"").decode("utf-8")
            matched_path = headers.get(b"x-matched-path", b"").decode("utf-8")
            query_bytes = scope.get("query_string", b"").decode("utf-8")
            query_params = parse_qs(query_bytes)

            if raw_path in ("/api/index.py", "/api/index", "/api/"):
                if "__path" in query_params and query_params["__path"]:
                    subpath = query_params["__path"][0].lstrip("/")
                    scope["path"] = f"/api/{subpath}" if subpath else "/api"
                elif forwarded_uri:
                    scope["path"] = forwarded_uri.split("?")[0]
                elif matched_path and not matched_path.endswith(".py"):
                    scope["path"] = matched_path.split("?")[0]

        await self.inner_app(scope, receive, send)


app.add_middleware(VercelPathFixMiddleware)

# Export ASGI app for Vercel Python runtime
__all__ = ["app"]
