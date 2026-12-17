"""Security helpers: auth, CSRF protection, HTML sanitization, slugs, and safe uploads."""

from __future__ import annotations

import html
import io
import re
import secrets
import uuid
from functools import wraps
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

import bleach
from flask import (
    abort,
    current_app,
    flash,
    g,
    jsonify,
    redirect,
    request,
    session,
    url_for,
)
from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.datastructures import FileStorage
from werkzeug.security import check_password_hash, generate_password_hash

from kalam.config import ALLOWED_IMAGE_FORMATS, MAX_UPLOAD_BYTES
from kalam.db import get_db

USERNAME_RE = re.compile(r"^[a-z0-9_]{3,24}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
TAG_STRIP_RE = re.compile(r"<[^>]+>")
WHITESPACE_RE = re.compile(r"\s+")

ALLOWED_TAGS = [
    "p",
    "br",
    "h1",
    "h2",
    "h3",
    "h4",
    "strong",
    "b",
    "em",
    "i",
    "u",
    "s",
    "del",
    "blockquote",
    "pre",
    "code",
    "ul",
    "ol",
    "li",
    "a",
    "img",
    "hr",
    "figure",
    "figcaption",
    "mark",
]


def _filter_link_attrs(tag: str, name: str, value: str) -> bool:
    """Allow safe link and media attributes only."""
    if tag == "a":
        if name == "href":
            parsed = urlparse(value.strip())
            return parsed.scheme in ("", "http", "https", "mailto")
        return name in ("title", "target", "rel")
    if tag == "img":
        if name == "src":
            clean_val = value.strip()
            if clean_val.startswith(("/media/", "/uploads/")):
                return True
            parsed = urlparse(clean_val)
            return parsed.scheme in ("http", "https")
        return name in ("alt", "title", "width", "height")
    if tag == "code":
        return name == "class"
    return False


ALLOWED_ATTRIBUTES = {
    "a": _filter_link_attrs,
    "img": _filter_link_attrs,
    "code": _filter_link_attrs,
}


def hash_password(password: str) -> str:
    """Hash a user password using Werkzeug's salted PBKDF2/scrypt hash."""
    return generate_password_hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Check a plaintext password against a stored hash."""
    return check_password_hash(password_hash, password)


def get_csrf_token() -> str:
    """Return the per-session CSRF token, creating one if absent."""
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_hex(32)
        session["_csrf_token"] = token
    return token


def is_json_request() -> bool:
    """Detect whether the caller expects a JSON response."""
    return (
        request.is_json
        or request.headers.get("X-Requested-With") == "XMLHttpRequest"
        or "application/json" in request.headers.get("Accept", "")
    )


def validate_csrf() -> None:
    """Verify CSRF token on state-changing requests."""
    if request.method in ("GET", "HEAD", "OPTIONS", "TRACE"):
        return
    expected = session.get("_csrf_token", "")
    provided = (
        request.headers.get("X-CSRF-Token")
        or request.form.get("csrf_token")
        or ""
    )
    if not expected or not provided or not secrets.compare_digest(expected, provided):
        if is_json_request():
            abort(403, description="Invalid or missing CSRF token.")
        abort(403)


def load_current_user() -> None:
    """Load active authenticated user record into flask.g for the current request."""
    user_id = session.get("user_id")
    g.user = None
    if not user_id:
        return
    row = get_db().execute(
        "SELECT id, name, username, email, bio, avatar_path, website_url, "
        "twitter_handle, github_handle, is_admin, is_verified, is_active, "
        "verified_at, created_at FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if row is None or not row["is_active"]:
        session.pop("user_id", None)
    else:
        g.user = row


def login_required(view: Callable[..., Any]) -> Callable[..., Any]:
    """Require an authenticated user for HTML views or JSON endpoints."""

    @wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if g.get("user") is None:
            if is_json_request():
                return jsonify({"error": "Is action ke liye login zaroori hai."}), 401
            flash("Aage badhne ke liye pehle login karein.", "info")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view: Callable[..., Any]) -> Callable[..., Any]:
    """Require an authenticated administrator account."""

    @wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if g.get("user") is None:
            if is_json_request():
                return jsonify({"error": "Login zaroori hai."}), 401
            flash("Admin dashboard ke liye login karein.", "info")
            return redirect(url_for("auth.login", next=request.path))
        if not g.user["is_admin"]:
            if is_json_request():
                return jsonify({"error": "Sirf admin hi is dashboard ko access kar sakta hai."}), 403
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def sanitize_blog_html(raw_html: str) -> str:
    """Clean rich-text blog HTML against XSS while keeping safe formatting."""
    cleaned = bleach.clean(
        raw_html or "",
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        protocols={"http", "https", "mailto"},
        strip=True,
    )
    return cleaned.strip()


def extract_plain_text(content_html: str) -> str:
    """Convert sanitized HTML to normalized plain text for snippets and search."""
    no_tags = TAG_STRIP_RE.sub(" ", content_html or "")
    unescaped = html.unescape(no_tags)
    return WHITESPACE_RE.sub(" ", unescaped).strip()


def estimate_read_time(plain_text: str) -> int:
    """Estimate reading duration in minutes (minimum 1 minute)."""
    words = len(plain_text.split())
    return max(1, round(words / 200))


SCHEME_PREFIX_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


def sanitize_external_url(raw_url: str) -> str:
    """Validate and normalize external profile links (http/https only)."""
    value = (raw_url or "").strip()
    if not value:
        return ""
    if SCHEME_PREFIX_RE.match(value) and not value.lower().startswith(("http://", "https://")):
        return ""
    if "://" not in value:
        value = f"https://{value}"
    try:
        parsed = urlparse(value)
        _ = parsed.port
    except ValueError:
        return ""
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return ""
    if "." not in parsed.hostname and parsed.hostname != "localhost":
        return ""
    return value[:300]


def normalize_handle(raw_handle: str) -> str:
    """Clean social usernames by stripping leading @ or full profile URLs."""
    value = (raw_handle or "").strip()
    if not value:
        return ""
    if "/" in value:
        value = value.rstrip("/").split("/")[-1]
    return value.lstrip("@")[:40]


def parse_tags(raw_tags: str) -> list[str]:
    """Parse comma-separated tags into unique clean lowercase slugs (max 6)."""
    seen: list[str] = []
    for piece in (raw_tags or "").split(","):
        cleaned = re.sub(r"[^a-z0-9\-_]+", "-", piece.strip().lower().lstrip("#"))
        cleaned = cleaned.strip("-_")[:28]
        if cleaned and cleaned not in seen:
            seen.append(cleaned)
        if len(seen) >= 6:
            break
    return seen


def make_unique_slug(title: str, exclude_post_id: int | None = None) -> str:
    """Build a URL-safe unique slug, with clean fallback for non-Latin titles."""
    base = re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")[:64]
    if len(base) < 2:
        base = f"lekh-{secrets.token_hex(3)}"

    db = get_db()
    candidate = base
    suffix = 2
    while True:
        row = db.execute("SELECT id FROM posts WHERE slug = ?", (candidate,)).fetchone()
        if row is None or (exclude_post_id is not None and row["id"] == exclude_post_id):
            return candidate
        candidate = f"{base}-{suffix}"
        suffix += 1


def save_uploaded_image(
    file_storage: FileStorage | None,
    subdir: str,
    max_width: int = 1600,
    max_height: int = 1200,
    square_size: int | None = None,
) -> str:
    """Validate, re-encode (stripping EXIF), and save an uploaded image safely.

    Returns the public '/uploads/...' URL path. Raises ValueError with a
    Hinglish-friendly error message if the upload is invalid.
    """
    if file_storage is None or not file_storage.filename:
        raise ValueError("Koi image file select nahi ki gayi.")

    raw_bytes = file_storage.read(MAX_UPLOAD_BYTES + 1)
    if not raw_bytes:
        raise ValueError("Uploaded file khaali hai.")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError("Image size 5 MB se kam honi chahiye.")

    try:
        with Image.open(io.BytesIO(raw_bytes)) as probe:
            fmt = (probe.format or "").upper()
            if fmt not in ALLOWED_IMAGE_FORMATS:
                raise ValueError("Sirf PNG, JPG, WEBP ya GIF images allowed hain.")
            probe.verify()

        with Image.open(io.BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            if square_size is not None:
                img = ImageOps.fit(img, (square_size, square_size), method=Image.Resampling.LANCZOS)
            else:
                img.thumbnail((max_width, max_height), Image.Resampling.LANCZOS)

            has_alpha = img.mode in ("RGBA", "LA") or (
                img.mode == "P" and "transparency" in img.info
            )
            out_buf = io.BytesIO()
            if has_alpha:
                media_id = f"{uuid.uuid4().hex}.png"
                content_type = "image/png"
                img.convert("RGBA").save(out_buf, format="PNG", optimize=True)
            else:
                media_id = f"{uuid.uuid4().hex}.jpg"
                content_type = "image/jpeg"
                img.convert("RGB").save(out_buf, format="JPEG", quality=86, optimize=True)

            db = get_db()
            db.execute(
                "INSERT INTO media (id, content_type, data) VALUES (?, ?, ?)",
                (media_id, content_type, out_buf.getvalue()),
            )
            db.commit()
            return f"/media/{media_id}"
    except ValueError:
        raise
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("Valid image file upload karein (corrupt ya unsupported format).") from exc
