"""Application factory and WSGI entrypoint for Kalam."""

from __future__ import annotations

from datetime import datetime, timedelta
import os
from pathlib import Path
from typing import Any

from flask import Flask, g, render_template, request
from werkzeug.middleware.proxy_fix import ProxyFix

from kalam.config import (
    DEFAULT_INSTANCE_DIR,
    MAX_UPLOAD_BYTES,
    get_database_url,
    get_or_create_secret_key,
    is_serverless_env,
)
from kalam.db import get_db, init_db
from kalam.routes.admin import admin_bp
from kalam.routes.auth import auth_bp
from kalam.routes.blogs import blogs_bp
from kalam.routes.engagement import engagement_bp
from kalam.routes.profile import profile_bp
from kalam.security import get_csrf_token, load_current_user, validate_csrf
from kalam.seed import seed_initial_data


def format_hindi_date(raw_dt: str | datetime | None) -> str:
    """Format UTC timestamp string or datetime into a clean human-readable date label."""
    if not raw_dt:
        return ""
    if isinstance(raw_dt, datetime):
        return raw_dt.strftime("%d %b %Y")
    try:
        dt = datetime.strptime(str(raw_dt)[:19], "%Y-%m-%d %H:%M:%S")
        return dt.strftime("%d %b %Y")
    except ValueError:
        return str(raw_dt)


def avatar_initials(name: str | None) -> str:
    """Return 1-2 uppercase initials for clean fallback author avatars."""
    parts = (name or "K").strip().split()
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    return (parts[0][:2] if parts else "K").upper()


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    """Construct and configure the Kalam Flask application."""
    root_dir = Path(__file__).resolve().parent.parent
    app = Flask(
        __name__,
        template_folder=str(root_dir / "templates"),
        static_folder=str(root_dir / "public" / "static"),
        static_url_path="/static",
    )

    instance_dir = DEFAULT_INSTANCE_DIR
    if test_config and "INSTANCE_DIR" in test_config:
        instance_dir = Path(test_config["INSTANCE_DIR"])

    is_testing = bool(test_config and test_config.get("TESTING"))
    secret_key = (
        test_config.get("SECRET_KEY")
        if test_config and "SECRET_KEY" in test_config
        else ("test-secret-key" if is_testing else get_or_create_secret_key(instance_dir))
    )
    use_secure_cookie = bool(
        not is_testing
        and (
            is_serverless_env()
            or os.environ.get("RENDER")
            or os.environ.get("KALAM_SECURE_COOKIES") == "1"
        )
    )

    app.config.from_mapping(
        SECRET_KEY=secret_key,
        DATABASE_URL="" if is_testing else get_database_url(),
        DATABASE_PATH=str(instance_dir / "kalam.db"),
        UPLOAD_FOLDER=str(instance_dir / "uploads"),
        MAX_CONTENT_LENGTH=MAX_UPLOAD_BYTES + 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=use_secure_cookie,
        PERMANENT_SESSION_LIFETIME=timedelta(days=14),
        SEED_DATA=True,
    )
    if test_config:
        app.config.update(test_config)

    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)  # type: ignore[method-assign]

    try:
        Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    except OSError:
        pass

    init_db(app)
    if app.config.get("SEED_DATA", True):
        with app.app_context():
            seed_initial_data()

    @app.route("/health")
    def health_check():
        """Lightweight health check endpoint for cloud platforms."""
        return {"status": "ok"}, 200

    app.before_request(load_current_user)
    app.before_request(validate_csrf)

    @app.context_processor
    def inject_globals():
        return {
            "current_user": g.get("user"),
            "csrf_token": get_csrf_token(),
        }

    app.jinja_env.filters["format_date"] = format_hindi_date
    app.jinja_env.filters["initials"] = avatar_initials

    app.register_blueprint(auth_bp)
    app.register_blueprint(blogs_bp)
    app.register_blueprint(engagement_bp)
    app.register_blueprint(profile_bp)
    app.register_blueprint(admin_bp)

    @app.cli.command("make-admin")
    def make_admin_cmd():
        """Promote an existing user to admin interactively."""
        import click

        username = click.prompt("Username jise admin banana hai").strip().lower().lstrip("@")
        db = get_db()
        cur = db.execute(
            "UPDATE users SET is_admin = 1, is_verified = 1, verified_at = COALESCE(verified_at, datetime('now')) WHERE username = ?",
            (username,),
        )
        db.commit()
        if cur.rowcount == 0:
            click.echo(f"User '@{username}' nahi mila.")
        else:
            click.echo(f"@{username} ab Main Admin hai.")

    @app.errorhandler(403)
    def forbidden(_err):
        if request.is_json:
            return {"error": "Is page ya action ki permission nahi hai."}, 403
        return (
            render_template(
                "error.html",
                code=403,
                title="Permission Nahi Hai",
                message="Aapke paas is resource ko dekhne ya badalne ka adhikar nahi hai.",
            ),
            403,
        )

    @app.errorhandler(404)
    def not_found(_err):
        if request.is_json:
            return {"error": "Page ya blog nahi mila."}, 404
        return (
            render_template(
                "error.html",
                code=404,
                title="Ye Page Nahi Mila",
                message="Shayad ye blog delete ho chuka hai ya URL galat hai.",
            ),
            404,
        )

    @app.errorhandler(413)
    def too_large(_err):
        if request.is_json:
            return {"error": "File size limit (5 MB) se zyada hai."}, 413
        return (
            render_template(
                "error.html",
                code=413,
                title="File Bahut Badi Hai",
                message="Kripya 5 MB se chhoti image upload karein.",
            ),
            413,
        )

    return app


app = create_app()

if __name__ == "__main__":
    from waitress import serve

    print("Kalam blog server chal raha hai -> http://127.0.0.1:5000")
    serve(app, host="127.0.0.1", port=5000)
