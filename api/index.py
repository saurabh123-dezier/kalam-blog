"""Vercel serverless WSGI entrypoint for Kalam."""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from kalam.wsgi import app  # noqa: E402,F401
