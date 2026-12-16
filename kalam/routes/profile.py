"""Author profile, creator dashboard, and account settings routes."""

from __future__ import annotations

from flask import (
    Blueprint,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    url_for,
)

from kalam.db import get_db
from kalam.queries import query_published_posts
from kalam.security import (
    hash_password,
    login_required,
    normalize_handle,
    sanitize_external_url,
    save_uploaded_image,
    verify_password,
)

profile_bp = Blueprint("profile", __name__)


@profile_bp.route("/u/<username>")
def author_profile(username: str):
    """Render a public author profile with bio, stats, and published posts."""
    db = get_db()
    author = db.execute(
        """
        SELECT id, name, username, bio, avatar_path, website_url,
               twitter_handle, github_handle, is_verified, created_at
        FROM users
        WHERE username = ?
        """,
        (username.lower(),),
    ).fetchone()
    if author is None:
        abort(404)

    try:
        page = max(1, int(request.args.get("page", 1)))
    except ValueError:
        page = 1

    viewer_id = g.user["id"] if g.get("user") else None
    posts, total_posts, total_pages = query_published_posts(
        author_id=author["id"],
        viewer_id=viewer_id,
        page=page,
    )

    stats = db.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM follows WHERE following_id = ?) AS followers_count,
            (SELECT COUNT(*) FROM follows WHERE follower_id = ?) AS following_count,
            (SELECT COUNT(*) FROM likes l JOIN posts p ON p.id = l.post_id
             WHERE p.author_id = ? AND p.status = 'published') AS total_likes
        """,
        (author["id"], author["id"], author["id"]),
    ).fetchone()

    is_following = False
    if viewer_id is not None and viewer_id != author["id"]:
        is_following = (
            db.execute(
                "SELECT 1 FROM follows WHERE follower_id = ? AND following_id = ?",
                (viewer_id, author["id"]),
            ).fetchone()
            is not None
        )

    return render_template(
        "profile.html",
        author=dict(author),
        posts=posts,
        total_posts=total_posts,
        page=min(page, total_pages),
        total_pages=total_pages,
        stats=dict(stats),
        is_following=is_following,
    )


@profile_bp.route("/dashboard")
@login_required
def dashboard():
    """Author workspace: post analytics, published posts, and drafts management."""
    db = get_db()
    uid = g.user["id"]
    status_filter = request.args.get("status", "all")
    if status_filter not in ("all", "published", "draft"):
        status_filter = "all"

    stats_row = db.execute(
        """
        SELECT
            COUNT(*) AS total_posts,
            COALESCE(SUM(CASE WHEN status = 'published' THEN 1 ELSE 0 END), 0) AS published_count,
            COALESCE(SUM(CASE WHEN status = 'draft' THEN 1 ELSE 0 END), 0) AS draft_count,
            COALESCE(SUM(views_count), 0) AS total_views,
            (SELECT COUNT(*) FROM likes l JOIN posts p2 ON p2.id = l.post_id WHERE p2.author_id = ?) AS total_likes,
            (SELECT COUNT(*) FROM comments c JOIN posts p3 ON p3.id = c.post_id WHERE p3.author_id = ?) AS total_comments,
            (SELECT COUNT(*) FROM follows WHERE following_id = ?) AS followers_count
        FROM posts
        WHERE author_id = ?
        """,
        (uid, uid, uid, uid),
    ).fetchone()

    where_extra = "" if status_filter == "all" else "AND p.status = ?"
    params = [uid] if status_filter == "all" else [uid, status_filter]
    rows = db.execute(
        f"""
        SELECT
            p.id, p.title, p.slug, p.category, p.status, p.read_time_mins,
            p.views_count, p.created_at, p.updated_at, p.published_at,
            (SELECT COUNT(*) FROM likes l WHERE l.post_id = p.id) AS likes_count,
            (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comments_count
        FROM posts p
        WHERE p.author_id = ? {where_extra}
        ORDER BY p.updated_at DESC, p.id DESC
        """,
        params,
    ).fetchall()

    return render_template(
        "dashboard.html",
        stats=dict(stats_row),
        posts=[dict(r) for r in rows],
        status_filter=status_filter,
    )


@profile_bp.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    """Manage author profile details, avatar upload, and password changes."""
    db = get_db()
    uid = g.user["id"]

    if request.method == "POST":
        form_type = request.form.get("form_type", "profile")
        if form_type == "password":
            current_pw = request.form.get("current_password") or ""
            new_pw = request.form.get("new_password") or ""
            confirm_pw = request.form.get("confirm_password") or ""

            user_row = db.execute(
                "SELECT password_hash FROM users WHERE id = ?", (uid,)
            ).fetchone()
            if not verify_password(user_row["password_hash"], current_pw):
                flash("Maujooda (current) password galat hai.", "error")
                return redirect(url_for("profile.settings"))
            if len(new_pw) < 6:
                flash("Naya password kam se kam 6 characters ka hona chahiye.", "error")
                return redirect(url_for("profile.settings"))
            if new_pw != confirm_pw:
                flash("Naye passwords match nahi kar rahe hain.", "error")
                return redirect(url_for("profile.settings"))

            db.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (hash_password(new_pw), uid),
            )
            db.commit()
            flash("Aapka password update ho gaya!", "success")
            return redirect(url_for("profile.settings"))

        # Profile details update
        name = (request.form.get("name") or "").strip()
        bio = (request.form.get("bio") or "").strip()[:320]
        website_url = sanitize_external_url(request.form.get("website_url") or "")
        twitter_handle = normalize_handle(request.form.get("twitter_handle") or "")
        github_handle = normalize_handle(request.form.get("github_handle") or "")
        remove_avatar = request.form.get("remove_avatar") == "1"

        if len(name) < 2 or len(name) > 60:
            flash("Naam 2 se 60 characters ke beech hona chahiye.", "error")
            return redirect(url_for("profile.settings"))

        avatar_path = g.user["avatar_path"]
        if remove_avatar:
            avatar_path = ""

        uploaded_avatar = request.files.get("avatar")
        if uploaded_avatar and uploaded_avatar.filename:
            try:
                avatar_path = save_uploaded_image(
                    uploaded_avatar, subdir="avatars", square_size=360
                )
            except ValueError as exc:
                flash(str(exc), "error")
                return redirect(url_for("profile.settings"))

        db.execute(
            """
            UPDATE users
            SET name = ?, bio = ?, avatar_path = ?, website_url = ?,
                twitter_handle = ?, github_handle = ?
            WHERE id = ?
            """,
            (name, bio, avatar_path, website_url, twitter_handle, github_handle, uid),
        )
        db.commit()
        flash("Profile settings save ho gayi!", "success")
        return redirect(url_for("profile.settings"))

    return render_template("settings.html")
