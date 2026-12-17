"""Main managing (admin) dashboard routes: account oversight, verification, and moderation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)

from kalam.config import is_serverless_env
from kalam.db import get_db
from kalam.queries import safe_next_url
from kalam.security import admin_required, is_json_request, login_required

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def _fetch_platform_stats() -> dict[str, int]:
    """Return aggregate user signup, verification, and content metrics."""
    now_utc = datetime.now(timezone.utc)
    today_prefix = f"{now_utc.strftime('%Y-%m-%d')}%"
    seven_days_ago = (now_utc - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
    row = get_db().execute(
        """
        SELECT
            (SELECT COUNT(*) FROM users) AS total_users,
            (SELECT COUNT(*) FROM users WHERE is_verified = 1) AS verified_users,
            (SELECT COUNT(*) FROM users WHERE is_verified = 0) AS pending_users,
            (SELECT COUNT(*) FROM users WHERE is_active = 0) AS suspended_users,
            (SELECT COUNT(*) FROM users WHERE is_admin = 1) AS admin_users,
            (SELECT COUNT(*) FROM users WHERE created_at LIKE ?) AS users_today,
            (SELECT COUNT(*) FROM users WHERE created_at >= ?) AS users_last_7d,
            (SELECT COUNT(*) FROM posts) AS total_posts,
            (SELECT COUNT(*) FROM posts WHERE status = 'published') AS published_posts,
            (SELECT COUNT(*) FROM posts WHERE status = 'draft') AS draft_posts,
            (SELECT COALESCE(SUM(views_count), 0) FROM posts) AS total_views,
            (SELECT COUNT(*) FROM comments) AS total_comments
        """,
        (today_prefix, seven_days_ago),
    ).fetchone()
    return dict(row)


def _get_target_user_or_404(user_id: int) -> dict[str, Any]:
    row = get_db().execute(
        "SELECT id, name, username, email, is_admin, is_verified, is_active FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if row is None:
        abort(404)
    return dict(row)


def _redirect_back(default_tab: str = "users"):
    next_target = safe_next_url(request.form.get("next"), fallback=url_for("admin.index", tab=default_tab))
    return redirect(next_target)


@admin_bp.route("/")
@login_required
@admin_required
def index():
    """Main managing dashboard: user account list, verification status, and content moderation."""
    db = get_db()
    tab = request.args.get("tab", "users")
    if tab not in ("users", "posts"):
        tab = "users"

    q = (request.args.get("q") or "").strip()
    filter_status = request.args.get("filter", "all")
    if filter_status not in ("all", "verified", "pending", "admins", "suspended"):
        filter_status = "all"

    stats = _fetch_platform_stats()

    users: list[dict[str, Any]] = []
    posts: list[dict[str, Any]] = []

    if tab == "users":
        clauses: list[str] = []
        params: list[Any] = []
        if filter_status == "verified":
            clauses.append("u.is_verified = 1")
        elif filter_status == "pending":
            clauses.append("u.is_verified = 0")
        elif filter_status == "admins":
            clauses.append("u.is_admin = 1")
        elif filter_status == "suspended":
            clauses.append("u.is_active = 0")

        if q:
            like = f"%{q.lower()}%"
            clauses.append("(LOWER(u.name) LIKE ? OR LOWER(u.username) LIKE ? OR LOWER(u.email) LIKE ?)")
            params.extend([like, like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = db.execute(
            f"""
            SELECT
                u.id, u.name, u.username, u.email, u.avatar_path,
                u.is_admin, u.is_verified, u.is_active, u.verified_at, u.created_at,
                (SELECT COUNT(*) FROM posts p WHERE p.author_id = u.id AND p.status = 'published') AS published_count,
                (SELECT COUNT(*) FROM posts p WHERE p.author_id = u.id AND p.status = 'draft') AS draft_count,
                (SELECT COUNT(*) FROM follows f WHERE f.following_id = u.id) AS followers_count,
                (SELECT COALESCE(SUM(p.views_count), 0) FROM posts p WHERE p.author_id = u.id) AS total_views
            FROM users u
            {where_sql}
            ORDER BY u.created_at DESC, u.id DESC
            """,
            params,
        ).fetchall()
        users = [dict(r) for r in rows]
    else:
        clauses = []
        params = []
        if q:
            like = f"%{q.lower()}%"
            clauses.append("(LOWER(p.title) LIKE ? OR LOWER(u.name) LIKE ? OR LOWER(u.username) LIKE ?)")
            params.extend([like, like, like])
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = db.execute(
            f"""
            SELECT
                p.id, p.title, p.slug, p.category, p.status, p.views_count,
                p.created_at, p.updated_at,
                u.name AS author_name, u.username AS author_username, u.is_verified AS author_verified,
                (SELECT COUNT(*) FROM likes l WHERE l.post_id = p.id) AS likes_count,
                (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comments_count
            FROM posts p
            JOIN users u ON u.id = p.author_id
            {where_sql}
            ORDER BY p.created_at DESC, p.id DESC
            """,
            params,
        ).fetchall()
        posts = [dict(r) for r in rows]

    ephemeral_db = bool(
        is_serverless_env() and not current_app.config.get("DATABASE_URL")
    )
    return render_template(
        "admin.html",
        stats=stats,
        tab=tab,
        q=q,
        filter_status=filter_status,
        users=users,
        posts=posts,
        ephemeral_db=ephemeral_db,
    )


@admin_bp.route("/users/<int:user_id>/toggle-verify", methods=["POST"])
@login_required
@admin_required
def toggle_verify(user_id: int):
    """Verify or unverify a user account."""
    target = _get_target_user_or_404(user_id)
    new_verified = 0 if target["is_verified"] else 1
    db = get_db()
    db.execute(
        """
        UPDATE users
        SET is_verified = ?,
            verified_at = CASE WHEN ? = 1 THEN datetime('now') ELSE NULL END
        WHERE id = ?
        """,
        (new_verified, new_verified, user_id),
    )
    db.commit()

    if is_json_request():
        stats = _fetch_platform_stats()
        return jsonify(
            {
                "verified": bool(new_verified),
                "verified_users": stats["verified_users"],
                "pending_users": stats["pending_users"],
            }
        )

    msg = (
        f"@{target['username']} ka account verify ho gaya!"
        if new_verified
        else f"@{target['username']} ka verified badge hata diya gaya."
    )
    flash(msg, "success" if new_verified else "info")
    return _redirect_back("users")


@admin_bp.route("/users/<int:user_id>/toggle-active", methods=["POST"])
@login_required
@admin_required
def toggle_active(user_id: int):
    """Suspend or restore a user account (self-suspension blocked)."""
    target = _get_target_user_or_404(user_id)
    if target["id"] == g.user["id"]:
        msg = "Aap apna khud ka admin account suspend nahi kar sakte."
        if is_json_request():
            return jsonify({"error": msg}), 400
        flash(msg, "error")
        return _redirect_back("users")

    new_active = 0 if target["is_active"] else 1
    db = get_db()
    db.execute("UPDATE users SET is_active = ? WHERE id = ?", (new_active, user_id))
    db.commit()

    if is_json_request():
        return jsonify({"active": bool(new_active)})

    msg = (
        f"@{target['username']} ka account dubara activate ho gaya."
        if new_active
        else f"@{target['username']} ka account suspend kar diya gaya."
    )
    flash(msg, "info")
    return _redirect_back("users")


@admin_bp.route("/users/<int:user_id>/toggle-admin", methods=["POST"])
@login_required
@admin_required
def toggle_admin(user_id: int):
    """Grant or revoke admin role for another account (self-demotion blocked)."""
    target = _get_target_user_or_404(user_id)
    if target["id"] == g.user["id"]:
        msg = "Aap apna khud ka admin role nahi hata sakte."
        if is_json_request():
            return jsonify({"error": msg}), 400
        flash(msg, "error")
        return _redirect_back("users")

    new_admin = 0 if target["is_admin"] else 1
    db = get_db()
    db.execute("UPDATE users SET is_admin = ? WHERE id = ?", (new_admin, user_id))
    db.commit()

    if is_json_request():
        return jsonify({"is_admin": bool(new_admin)})

    msg = (
        f"@{target['username']} ko Admin role diya gaya."
        if new_admin
        else f"@{target['username']} se Admin role wapas liya gaya."
    )
    flash(msg, "success" if new_admin else "info")
    return _redirect_back("users")


@admin_bp.route("/users/<int:user_id>/delete", methods=["POST"])
@login_required
@admin_required
def delete_user(user_id: int):
    """Permanently delete a non-self user account and their posts."""
    target = _get_target_user_or_404(user_id)
    if target["id"] == g.user["id"]:
        flash("Aap apna khud ka active admin account delete nahi kar sakte.", "error")
        return _redirect_back("users")

    db = get_db()
    db.execute("DELETE FROM users WHERE id = ?", (user_id,))
    db.commit()
    flash(f"Account @{target['username']} delete kar diya gaya.", "info")
    return _redirect_back("users")


@admin_bp.route("/posts/<int:post_id>/toggle-status", methods=["POST"])
@login_required
@admin_required
def toggle_post_status(post_id: int):
    """Moderator toggle to publish or unpublish any post."""
    db = get_db()
    post = db.execute("SELECT id, title, status FROM posts WHERE id = ?", (post_id,)).fetchone()
    if post is None:
        abort(404)

    if post["status"] == "published":
        db.execute(
            "UPDATE posts SET status = 'draft', updated_at = datetime('now') WHERE id = ?",
            (post_id,),
        )
        flash(f'"{post["title"]}" ko Draft mein move kar diya gaya.', "info")
    else:
        db.execute(
            """
            UPDATE posts
            SET status = 'published',
                updated_at = datetime('now'),
                published_at = COALESCE(published_at, datetime('now'))
            WHERE id = ?
            """,
            (post_id,),
        )
        flash(f'"{post["title"]}" publish ho gaya.', "success")
    db.commit()
    return _redirect_back("posts")


@admin_bp.route("/posts/<int:post_id>/delete", methods=["POST"])
@login_required
@admin_required
def delete_post(post_id: int):
    """Moderator deletion of any blog post."""
    db = get_db()
    post = db.execute("SELECT id, title FROM posts WHERE id = ?", (post_id,)).fetchone()
    if post is None:
        abort(404)

    db.execute("DELETE FROM posts WHERE id = ?", (post_id,))
    db.commit()
    flash(f'Blog "{post["title"]}" delete kar diya gaya.', "info")
    return _redirect_back("posts")
