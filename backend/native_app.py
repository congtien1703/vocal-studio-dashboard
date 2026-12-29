"""Native macOS Desktop App entry point (Cocoa WKWebView + embedded CoreAudio backend)."""

from __future__ import annotations

import threading
import time
import urllib.request

import uvicorn
import webview

from app.main import app


HOST = "127.0.0.1"
PORT = 8000


def _wait_for_health(timeout_sec: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout_sec
    url = f"http://{HOST}:{PORT}/api/health"
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=0.5) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.15)
    return False


def main() -> None:
    config = uvicorn.Config(app, host=HOST, port=PORT, log_level="warning")
    server = uvicorn.Server(config)

    server_thread = threading.Thread(target=server.run, daemon=True)
    server_thread.start()
    _wait_for_health()

    window = webview.create_window(
        title="Vocal Studio Console",
        url=f"http://{HOST}:{PORT}",
        width=1380,
        height=880,
        min_size=(1024, 680),
        background_color="#09090b",
    )

    def _on_closed() -> None:
        server.should_exit = True

    window.events.closed += _on_closed
    webview.start(debug=False)
    server.should_exit = True
    server_thread.join(timeout=3.0)


if __name__ == "__main__":
    main()
