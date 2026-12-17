"""Application configuration, constants, and cloud-safe path resolution."""

from __future__ import annotations

import os
import secrets
import tempfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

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


def is_serverless_env() -> bool:
    """Detect read-only serverless platforms like Vercel or AWS Lambda."""
    return bool(
        os.environ.get("VERCEL")
        or os.environ.get("VERCEL_ENV")
        or os.environ.get("AWS_LAMBDA_FUNCTION_NAME")
    )


def get_default_instance_dir() -> Path:
    """Resolve a writable instance directory locally or on serverless hosts."""
    env_dir = os.environ.get("KALAM_INSTANCE_DIR")
    if env_dir:
        return Path(env_dir)

    local_dir = BASE_DIR / "instance"
    if not is_serverless_env():
        try:
            local_dir.mkdir(parents=True, exist_ok=True)
            probe = local_dir / ".write_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            return local_dir
        except OSError:
            pass

    tmp_dir = Path(tempfile.gettempdir()) / "kalam_instance"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    return tmp_dir


DEFAULT_INSTANCE_DIR = get_default_instance_dir()


def get_database_url() -> str:
    """Return configured PostgreSQL URL if present (supports Postgres/Neon/Vercel/Render)."""
    for var in ("DATABASE_URL", "POSTGRES_URL", "POSTGRES_PRISMA_URL"):
        val = (os.environ.get(var) or "").strip()
        if val.startswith(("postgres://", "postgresql://")):
            return val
    return ""


def get_or_create_secret_key(instance_dir: Path) -> str:
    """Load secret key from env or instance directory with serverless fallback."""
    env_key = os.environ.get("KALAM_SECRET_KEY") or os.environ.get("SECRET_KEY")
    if env_key:
        return env_key

    try:
        instance_dir.mkdir(parents=True, exist_ok=True)
        key_file = instance_dir / ".secret_key"
        if key_file.exists():
            stored = key_file.read_text(encoding="utf-8").strip()
            if stored:
                return stored
        new_key = secrets.token_hex(32)
        key_file.write_text(new_key, encoding="utf-8")
        return new_key
    except OSError:
        return secrets.token_hex(32)
