"""Application configuration, constants, and path management."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_INSTANCE_DIR = BASE_DIR / "instance"

CATEGORIES = [
    "Technology",
    "Kahani & Sahitya",
    "Career & Padhai",
    "Lifestyle",
    "Vichaar",
    "Business & Startup",
    "Travel",
    "Tutorial & Guide",
]

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB per uploaded image
ALLOWED_IMAGE_FORMATS = {"PNG", "JPEG", "WEBP", "GIF"}
POSTS_PER_PAGE = 9


def get_or_create_secret_key(instance_dir: Path) -> str:
    """Load an existing secret key or generate and store a fresh one."""
    env_key = os.environ.get("KALAM_SECRET_KEY")
    if env_key:
        return env_key

    instance_dir.mkdir(parents=True, exist_ok=True)
    key_file = instance_dir / ".secret_key"
    if key_file.exists():
        stored = key_file.read_text(encoding="utf-8").strip()
        if stored:
            return stored

    new_key = secrets.token_hex(32)
    key_file.write_text(new_key, encoding="utf-8")
    return new_key
