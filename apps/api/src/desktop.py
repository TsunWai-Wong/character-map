"""Serve the API and the web app inside the Mac app. See apps/desktop/main.js."""

import os
import sys
import threading

import uvicorn

from src.server import build_app


def _stop_with_app() -> None:
    """Stop when the input closes, which means that the Mac app is gone."""
    sys.stdin.read()
    os._exit(0)


def main() -> None:
    """Serve this computer only, on the port given on the command line."""
    threading.Thread(target=_stop_with_app, daemon=True).start()
    uvicorn.run(build_app(), host="127.0.0.1", port=int(sys.argv[1]))


if __name__ == "__main__":
    main()
