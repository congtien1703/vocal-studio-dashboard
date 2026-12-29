"""Native macOS Desktop App entry point (Cocoa WKWebView + embedded CoreAudio backend)."""

from __future__ import annotations

import logging
import socket
import threading
import time
import urllib.request
from pathlib import Path

import uvicorn
import webview

from app.main import app


HOST = "127.0.0.1"
LOG_PATH = Path.home() / "Library" / "Logs" / "VocalStudio.log"


def _setup_logging() -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=str(LOG_PATH),
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )


def _find_free_port(preferred: int = 8000) -> int:
    for port in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((HOST, port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((HOST, 0))
        return int(s.getsockname()[1])


def _wait_for_health(port: int, timeout_sec: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout_sec
    url = f"http://{HOST}:{port}/api/health"
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=0.5) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.15)
    return False


def main() -> None:
    _setup_logging()
    port = _find_free_port(8000)
    logging.info("Starting Vocal Studio Console on %s:%s", HOST, port)

    config = uvicorn.Config(app, host=HOST, port=port, log_level="warning")
    server = uvicorn.Server(config)

    server_thread = threading.Thread(target=server.run, daemon=True)
    server_thread.start()
    _wait_for_health(port)

    window = webview.create_window(
        title="Vocal Studio Console",
        url=f"http://{HOST}:{port}",
        width=1380,
        height=880,
        min_size=(1024, 680),
        background_color="#09090b",
        confirm_close=False,
    )

    def _on_closed() -> None:
        logging.info("Window closed, shutting down audio engine...")
        server.should_exit = True

    window.events.closed += _on_closed
    webview.start(debug=False)
    server.should_exit = True
    server_thread.join(timeout=3.0)
    logging.info("Vocal Studio Console exited cleanly.")


if __name__ == "__main__":
    main()
