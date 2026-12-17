"""Standalone silent background server runner for Kalam (independent of Antigravity)."""

from __future__ import annotations

import os
import socket
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"
LOG_FILE = INSTANCE_DIR / "server.log"
PID_FILE = INSTANCE_DIR / "kalam_server.pid"
HOST = "127.0.0.1"
PORT = 5000


def is_port_in_use(host: str = HOST, port: int = PORT) -> bool:
    """Return True if another process is already listening on host:port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.6)
        return sock.connect_ex((host, port)) == 0


def _configure_logging() -> None:
    """Redirect stdout/stderr to server.log so pythonw.exe runs safely without a console."""
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    # Keep server.log bounded if it grows beyond 2 MB.
    if LOG_FILE.exists() and LOG_FILE.stat().st_size > 2 * 1024 * 1024:
        backup = INSTANCE_DIR / "server.log.old"
        if backup.exists():
            backup.unlink()
        LOG_FILE.replace(backup)

    log_stream = open(LOG_FILE, "a", encoding="utf-8", buffering=1)
    sys.stdout = log_stream
    sys.stderr = log_stream


def main() -> None:
    os.chdir(BASE_DIR)
    _configure_logging()

    if is_port_in_use():
        print(f"Kalam server pehle se {HOST}:{PORT} par chal raha hai.")
        return

    PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
    try:
        from waitress import serve
        from kalam.wsgi import app

        print(f"Kalam standalone server start ho raha hai -> http://{HOST}:{PORT}")
        serve(app, host=HOST, port=PORT, threads=8)
    finally:
        if PID_FILE.exists():
            try:
                if PID_FILE.read_text(encoding="utf-8").strip() == str(os.getpid()):
                    PID_FILE.unlink()
            except OSError:
                pass


if __name__ == "__main__":
    main()
