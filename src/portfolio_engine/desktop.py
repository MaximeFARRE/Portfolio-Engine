"""Native macOS desktop window launcher backed by the local FastAPI server and pywebview."""

from __future__ import annotations

import socket
import sys
from threading import Thread
import time

import uvicorn

from portfolio_engine.api import create_app


def _pick_port(preferred: int = 8000) -> int:
    """Return preferred port if free on 127.0.0.1, else an available ephemeral port."""
    for candidate in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", candidate))
                return int(sock.getsockname()[1])
            except OSError:
                continue
    raise RuntimeError("No free localhost port available for Portfolio Engine")


def _wait_for_server(port: int, timeout: float = 15.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.25)
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.1)
    raise TimeoutError(f"Portfolio Engine API failed to start on 127.0.0.1:{port}")


def main() -> None:
    """Start local FastAPI + static UI in a background thread and open a native window."""
    try:
        import webview
    except ImportError as exc:
        raise SystemExit(
            "pywebview is required for the desktop launcher (macOS). Run `uv sync`."
        ) from exc

    port = _pick_port(8000)
    app = create_app()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)

    thread = Thread(target=server.run, name="pe-uvicorn", daemon=True)
    thread.start()
    try:
        _wait_for_server(port)
        webview.create_window(
            "Portfolio Engine",
            f"http://127.0.0.1:{port}",
            width=1440,
            height=920,
            min_size=(1024, 680),
        )
        webview.start()
    finally:
        server.should_exit = True
        thread.join(timeout=3.0)


if __name__ == "__main__":
    sys.exit(main() or 0)
