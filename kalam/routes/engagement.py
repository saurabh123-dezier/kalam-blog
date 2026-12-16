"""Reader engagement routes: likes, bookmarks, comments, follows, and saved list."""

from __future__ import annotations

from flask import (
    Blueprint,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)

from kalam.db import get_db
from kalam.queries import query_published_posts
from kalam.security import is_json_request, login_required

engagement_bp = Blueprint("engagement", __name__)


def _require_published_post(post_id: int):
    """Fetch a published post id/author or return None."""
    return get_db().execute(
        "SELECT id, slug, author_id FROM posts WHERE id = ? AND status = 'published'",
        (post_id,),
    ).fetchone()


@engagement_bp.route("/api/posts/<int:post_id>/like", methods=["POST"])
@login_required
def toggle_like(post_id: int):
    """Toggle like state for the current user on a published post."""
    post = _require_published_post(post_id)
    if post is None:
        return jsonify({"error": "Blog nahi mila."}), 404

    db = get_db()
    user_id = g.user["id"]
    existing = db.execute(
        "SELECT 1 FROM likes WHERE user_id = ? AND post_id = ?",
        (user_id, post_id),
    ).fetchone()

    if existing:
        db.execute("DELETE FROM likes WHERE user_id = ? AND post_id = ?", (user_id, post_id))
        liked = False
    else:
        db.execute("INSERT INTO likes (user_id, post_id) VALUES (?, ?)", (user_id, post_id))
        liked = True

    db.commit()
    likes_count = db.execute(
        "SELECT COUNT(*) FROM likes WHERE post_id = ?", (post_id,)
    ).fetchone()[0]
    return jsonify({"liked": liked, "likes_count": likes_count})


@engagement_bp.route("/api/posts/<int:post_id>/bookmark", methods=["POST"])
@login_required
def toggle_bookmark(post_id: int):
    """Toggle bookmark state for the current user on a published post."""
    post = _require_published_post(post_id)
    if post is None:
        return jsonify({"error": "Blog nahi mila."}), 404

    db = get_db()
    user_id = g.user["id"]
    existing = db.execute(
        "SELECT 1 FROM bookmarks WHERE user_id = ? AND post_id = ?",
        (user_id, post_id),
    ).fetchone()

    if existing:
        db.execute("DELETE FROM bookmarks WHERE user_id = ? AND post_id = ?", (user_id, post_id))
        bookmarked = False
    else:
        db.execute("INSERT INTO bookmarks (user_id, post_id) VALUES (?, ?)", (user_id, post_id))
        bookmarked = True

    db.commit()
    return jsonify({"bookmarked": bookmarked})


@engagement_bp.route("/api/posts/<int:post_id>/comments", methods=["POST"])
@login_required
def add_comment(post_id: int):
    """Add a comment or reply to a published post."""
    post = _require_published_post(post_id)
    if post is None:
        if is_json_request():
            return jsonify({"error": "Blog nahi mila."}), 404
        return redirect(url_for("blogs.index"))

    payload = request.get_json(silent=True) if request.is_json else request.form
    body = (payload.get("body") or "").strip()
    raw_parent = payload.get("parent_id")

    if not body or len(body) > 2000:
        msg = "Comment 1 se 2000 characters ke beech hona chahiye."
        if is_json_request():
            return jsonify({"error": msg}), 400
        flash(msg, "error")
        return redirect(url_for("blogs.read_post", slug=post["slug"]) + "#comments")

    db = get_db()
    parent_id: int | None = None
    if raw_parent not in (None, ""):
        try:
            candidate_pid = int(raw_parent)
        except (TypeError, ValueError):
            candidate_pid = None
        if candidate_pid is not None:
            parent_row = db.execute(
                "SELECT id, parent_id FROM comments WHERE id = ? AND post_id = ?",
                (candidate_pid, post_id),
            ).fetchone()
            if parent_row is not None:
                # Flatten deeper replies to 1 nesting level so threads stay clean.
                parent_id = parent_row["parent_id"] or parent_row["id"]

    cur = db.execute(
        "INSERT INTO comments (post_id, user_id, parent_id, body) VALUES (?, ?, ?, ?)",
        (post_id, g.user["id"], parent_id, body),
    )
    db.commit()

    comment = db.execute(
        """
        SELECT c.id, c.post_id, c.user_id, c.parent_id, c.body, c.created_at,
               u.name AS author_name, u.username AS author_username,
               u.avatar_path AS author_avatar, u.is_verified AS author_verified
        FROM comments c
        JOIN users u ON u.id = c.user_id
        WHERE c.id = ?
        """,
        (cur.lastrowid,),
    ).fetchone()

    if is_json_request():
        total_comments = db.execute(
            "SELECT COUNT(*) FROM comments WHERE post_id = ?", (post_id,)
        ).fetchone()[0]
        return jsonify({"comment": dict(comment), "comments_count": total_comments}), 201

    flash("Aapka comment add ho gaya!", "success")
    return redirect(url_for("blogs.read_post", slug=post["slug"]) + "#comments")


@engagement_bp.route("/api/comments/<int:comment_id>/delete", methods=["POST"])
@login_required
def delete_comment(comment_id: int):
    """Allow comment author or post author to delete a comment."""
    db = get_db()
    row = db.execute(
        """
        SELECT c.id, c.user_id, c.post_id, p.author_id AS post_author_id, p.slug
        FROM comments c
        JOIN posts p ON p.id = c.post_id
        WHERE c.id = ?
        """,
        (comment_id,),
    ).fetchone()
    if row is None:
        return jsonify({"error": "Comment nahi mila."}), 404

    uid = g.user["id"]
    if uid not in (row["user_id"], row["post_author_id"]):
        return jsonify({"error": "Aapke paas is comment ko delete karne ki permission nahi hai."}), 403

    db.execute("DELETE FROM comments WHERE id = ?", (comment_id,))
    db.commit()

    if is_json_request():
        total_comments = db.execute(
            "SELECT COUNT(*) FROM comments WHERE post_id = ?", (row["post_id"],)
        ).fetchone()[0]
        return jsonify({"deleted": True, "comments_count": total_comments})

    flash("Comment delete kar diya gaya.", "info")
    return redirect(url_for("blogs.read_post", slug=row["slug"]) + "#comments")


@engagement_bp.route("/api/users/<username>/follow", methods=["POST"])
@login_required
def toggle_follow(username: str):
    """Follow or unfollow another author."""
    db = get_db()
    target = db.execute(
        "SELECT id, username FROM users WHERE username = ?", (username.lower(),)
    ).fetchone()
    if target is None:
        return jsonify({"error": "Author nahi mila."}), 404

    uid = g.user["id"]
    if target["id"] == uid:
        return jsonify({"error": "Aap khud ko follow nahi kar sakte."}), 400

    existing = db.execute(
        "SELECT 1 FROM follows WHERE follower_id = ? AND following_id = ?",
        (uid, target["id"]),
    ).fetchone()

    if existing:
        db.execute(
            "DELETE FROM follows WHERE follower_id = ? AND following_id = ?",
            (uid, target["id"]),
        )
        following = False
    else:
        db.execute(
            "INSERT INTO follows (follower_id, following_id) VALUES (?, ?)",
            (uid, target["id"]),
        )
        following = True

    db.commit()
    followers_count = db.execute(
        "SELECT COUNT(*) FROM follows WHERE following_id = ?", (target["id"],)
    ).fetchone()[0]
    return jsonify({"following": following, "followers_count": followers_count})


@engagement_bp.route("/saved")
@login_required
def saved_posts():
    """Display the logged-in user's bookmarked blogs."""
    try:
        page = max(1, int(request.args.get("page", 1)))
    except ValueError:
        page = 1

    posts, total, total_pages = query_published_posts(
        bookmarked_by=g.user["id"],
        viewer_id=g.user["id"],
        page=page,
    )
    return render_template(
        "saved.html",
        posts=posts,
        total=total,
        page=min(page, total_pages),
        total_pages=total_pages,
    )
