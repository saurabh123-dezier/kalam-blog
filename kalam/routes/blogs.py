"""Blog discovery feed, reading view, rich editor create/edit/delete, and media uploads."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)

from kalam.config import CATEGORIES
from kalam.db import get_db
from kalam.queries import (
    get_post_by_slug,
    get_post_comments,
    get_trending_tags,
    query_published_posts,
)
from kalam.security import (
    estimate_read_time,
    extract_plain_text,
    is_json_request,
    login_required,
    make_unique_slug,
    parse_tags,
    sanitize_blog_html,
    save_uploaded_image,
)

blogs_bp = Blueprint("blogs", __name__)
ALLOWED_UPLOAD_SUBDIRS = {"covers", "avatars", "editor"}


@blogs_bp.route("/")
def index():
    """Explore published blogs with live search, category/tag filters, and sorting."""
    q = (request.args.get("q") or "").strip()
    category = (request.args.get("category") or "").strip()
    if category and category not in CATEGORIES:
        category = ""
    tag = (request.args.get("tag") or "").strip().lower()
    sort = request.args.get("sort", "latest")
    if sort not in ("latest", "popular", "liked"):
        sort = "latest"

    feed = request.args.get("feed", "all")
    viewer_id = g.user["id"] if g.get("user") else None
    follower_id = viewer_id if (feed == "following" and viewer_id is not None) else None
    if follower_id is None:
        feed = "all"

    try:
        page = max(1, int(request.args.get("page", 1)))
    except ValueError:
        page = 1

    posts, total, total_pages = query_published_posts(
        q=q,
        category=category,
        tag=tag,
        sort=sort,
        follower_id=follower_id,
        viewer_id=viewer_id,
        page=page,
    )
    trending_tags = get_trending_tags(10)

    context = {
        "posts": posts,
        "total": total,
        "page": min(page, total_pages),
        "total_pages": total_pages,
        "q": q,
        "category": category,
        "tag": tag,
        "sort": sort,
        "feed": feed,
        "categories": CATEGORIES,
        "trending_tags": trending_tags,
    }
    if request.args.get("ajax") == "1":
        return render_template("partials/feed_results.html", **context)
    return render_template("index.html", **context)


@blogs_bp.route("/blog/<slug>")
def read_post(slug: str):
    """Render a distraction-free blog reading page and record unique session views."""
    viewer_id = g.user["id"] if g.get("user") else None
    post = get_post_by_slug(slug, viewer_id=viewer_id)
    if post is None:
        abort(404)

    is_author = viewer_id is not None and viewer_id == post["author_id"]
    if post["status"] != "published" and not is_author:
        abort(404)

    if post["status"] == "published" and not is_author:
        viewed = session.get("viewed_posts", [])
        if post["id"] not in viewed:
            db = get_db()
            db.execute(
                "UPDATE posts SET views_count = views_count + 1 WHERE id = ?",
                (post["id"],),
            )
            db.commit()
            post["views_count"] += 1
            session["viewed_posts"] = [*viewed[-49:], post["id"]]

    comments = get_post_comments(post["id"])
    return render_template(
        "read.html",
        post=post,
        comments=comments,
        is_author=is_author,
    )


def _extract_post_payload() -> dict[str, Any]:
    """Read post fields uniformly from either JSON or multipart form submissions."""
    if request.is_json:
        data = request.get_json(silent=True) or {}
        return {
            "title": (data.get("title") or "").strip(),
            "subtitle": (data.get("subtitle") or "").strip()[:240],
            "content_html": data.get("content_html") or "",
            "category": data.get("category") or "Vichaar",
            "tags": data.get("tags") or "",
            "action": data.get("action") or "publish",
            "remove_cover": str(data.get("remove_cover") or "") == "1",
            "cover_image_url": (data.get("cover_image_url") or "").strip(),
        }
    return {
        "title": (request.form.get("title") or "").strip(),
        "subtitle": (request.form.get("subtitle") or "").strip()[:240],
        "content_html": request.form.get("content_html") or "",
        "category": request.form.get("category") or "Vichaar",
        "tags": request.form.get("tags") or "",
        "action": request.form.get("action") or "publish",
        "remove_cover": request.form.get("remove_cover") == "1",
        "cover_image_url": (request.form.get("cover_image_url") or "").strip(),
    }


def _save_post(existing_post: dict[str, Any] | None = None):
    """Validate and persist a created or edited blog post (draft or published)."""
    payload = _extract_post_payload()
    action = "draft" if payload["action"] == "draft" else "publish"
    status = "draft" if action == "draft" else "published"

    title = payload["title"]
    clean_html = sanitize_blog_html(payload["content_html"])
    plain_text = extract_plain_text(clean_html)
    has_media = "<img" in clean_html

    errors: list[str] = []
    if status == "published":
        if len(title) < 3:
            errors.append("Publish karne ke liye kam se kam 3 characters ka title likhein.")
        if len(plain_text) < 10 and not has_media:
            errors.append("Publish karne se pehle kam se kam thoda blog content likhein.")
    else:
        if not title:
            title = "Bina Naam Ka Draft"

    if len(title) > 160:
        errors.append("Title 160 characters se chhota hona chahiye.")

    category = payload["category"] if payload["category"] in CATEGORIES else "Vichaar"

    cover_image = existing_post["cover_image"] if existing_post else ""
    if payload["remove_cover"]:
        cover_image = ""
    elif payload["cover_image_url"].startswith(("/media/", "/uploads/covers/")):
        cover_image = payload["cover_image_url"]

    uploaded_cover = request.files.get("cover_file")
    if uploaded_cover and uploaded_cover.filename:
        try:
            cover_image = save_uploaded_image(
                uploaded_cover, subdir="covers", max_width=1600, max_height=900
            )
        except ValueError as exc:
            errors.append(str(exc))

    if errors:
        if is_json_request():
            return jsonify({"error": errors[0], "errors": errors}), 400
        for err in errors:
            flash(err, "error")
        draft_view = {
            "id": existing_post["id"] if existing_post else None,
            "slug": existing_post["slug"] if existing_post else "",
            "title": payload["title"],
            "subtitle": payload["subtitle"],
            "content_html": clean_html,
            "cover_image": cover_image,
            "category": category,
            "tags_str": payload["tags"],
            "status": existing_post["status"] if existing_post else "draft",
        }
        return render_template("editor.html", post=draft_view, categories=CATEGORIES), 400

    db = get_db()
    read_mins = estimate_read_time(plain_text)
    tags_list = parse_tags(payload["tags"])

    if existing_post is None:
        slug = make_unique_slug(title)
        cur = db.execute(
            """
            INSERT INTO posts (
                author_id, title, slug, subtitle, content_html, content_text,
                cover_image, category, status, read_time_mins,
                created_at, updated_at, published_at
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                datetime('now'), datetime('now'),
                CASE WHEN ? = 'published' THEN datetime('now') ELSE NULL END
            )
            """,
            (
                g.user["id"],
                title,
                slug,
                payload["subtitle"],
                clean_html,
                plain_text,
                cover_image,
                category,
                status,
                read_mins,
                status,
            ),
        )
        post_id = cur.lastrowid
    else:
        post_id = existing_post["id"]
        should_refresh_slug = (
            existing_post["status"] == "draft"
            and existing_post["title"] == "Bina Naam Ka Draft"
            and title != "Bina Naam Ka Draft"
        )
        slug = make_unique_slug(title, exclude_post_id=post_id) if should_refresh_slug else existing_post["slug"]
        published_at = existing_post["published_at"]
        db.execute(
            """
            UPDATE posts
            SET title = ?, slug = ?, subtitle = ?, content_html = ?, content_text = ?,
                cover_image = ?, category = ?, status = ?, read_time_mins = ?,
                updated_at = datetime('now'),
                published_at = CASE
                    WHEN ? = 'published' AND ? IS NULL THEN datetime('now')
                    ELSE ?
                END
            WHERE id = ?
            """,
            (
                title,
                slug,
                payload["subtitle"],
                clean_html,
                plain_text,
                cover_image,
                category,
                status,
                read_mins,
                status,
                published_at,
                published_at,
                post_id,
            ),
        )

    db.execute("DELETE FROM post_tags WHERE post_id = ?", (post_id,))
    for tag in tags_list:
        db.execute(
            "INSERT OR IGNORE INTO post_tags (post_id, tag) VALUES (?, ?)",
            (post_id, tag),
        )
    db.commit()

    if is_json_request():
        return jsonify(
            {
                "post_id": post_id,
                "slug": slug,
                "status": status,
                "cover_image": cover_image,
                "edit_url": url_for("blogs.edit_post", post_id=post_id),
                "read_url": url_for("blogs.read_post", slug=slug),
            }
        )

    if status == "published":
        flash("Shabaash! Aapka blog publish ho gaya hai.", "success")
        return redirect(url_for("blogs.read_post", slug=slug))

    flash("Draft save ho gaya hai. Aap jab chahein ise edit aur publish kar sakte hain.", "info")
    return redirect(url_for("blogs.edit_post", post_id=post_id))


@blogs_bp.route("/write", methods=["GET", "POST"])
@login_required
def write():
    """Open a fresh distraction-free editor or save a new blog post."""
    if request.method == "POST":
        return _save_post(existing_post=None)

    blank_post = {
        "id": None,
        "slug": "",
        "title": "",
        "subtitle": "",
        "content_html": "",
        "cover_image": "",
        "category": "Vichaar",
        "tags_str": "",
        "status": "draft",
    }
    return render_template("editor.html", post=blank_post, categories=CATEGORIES)


@blogs_bp.route("/edit/<int:post_id>", methods=["GET", "POST"])
@login_required
def edit_post(post_id: int):
    """Edit an existing blog post owned by the logged-in author."""
    db = get_db()
    row = db.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
    if row is None:
        abort(404)
    if row["author_id"] != g.user["id"]:
        abort(403)

    if request.method == "POST":
        return _save_post(existing_post=dict(row))

    tag_rows = db.execute(
        "SELECT tag FROM post_tags WHERE post_id = ? ORDER BY tag ASC", (post_id,)
    ).fetchall()
    post_dict = dict(row)
    post_dict["tags_str"] = ", ".join(r["tag"] for r in tag_rows)
    return render_template("editor.html", post=post_dict, categories=CATEGORIES)


@blogs_bp.route("/post/<int:post_id>/toggle-status", methods=["POST"])
@login_required
def toggle_status(post_id: int):
    """Publish a draft or move a published post back to draft from the dashboard."""
    db = get_db()
    row = db.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
    if row is None:
        abort(404)
    if row["author_id"] != g.user["id"]:
        abort(403)

    if row["status"] == "published":
        db.execute(
            "UPDATE posts SET status = 'draft', updated_at = datetime('now') WHERE id = ?",
            (post_id,),
        )
        flash("Blog wapas Draft mein move kar diya gaya.", "info")
    else:
        if len(row["title"].strip()) < 3 or (
            len(row["content_text"].strip()) < 10 and "<img" not in row["content_html"]
        ):
            flash("Publish karne se pehle blog mein sahi title aur content add karein.", "error")
            return redirect(url_for("blogs.edit_post", post_id=post_id))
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
        flash("Blog publish ho gaya!", "success")

    db.commit()
    return redirect(url_for("profile.dashboard"))


@blogs_bp.route("/post/<int:post_id>/delete", methods=["POST"])
@login_required
def delete_post(post_id: int):
    """Permanently delete a blog post owned by the current author."""
    db = get_db()
    row = db.execute(
        "SELECT id, author_id, title FROM posts WHERE id = ?", (post_id,)
    ).fetchone()
    if row is None:
        abort(404)
    if row["author_id"] != g.user["id"]:
        abort(403)

    db.execute("DELETE FROM posts WHERE id = ?", (post_id,))
    db.commit()
    flash(f'"{row["title"]}" delete kar diya gaya.', "info")
    return redirect(url_for("profile.dashboard"))


@blogs_bp.route("/api/upload-image", methods=["POST"])
@login_required
def upload_image():
    """Upload and sanitize an inline editor image or cover image asynchronously."""
    kind = request.form.get("kind", "editor")
    subdir = "covers" if kind == "cover" else "editor"
    max_w, max_h = (1600, 900) if subdir == "covers" else (1400, 1400)

    try:
        public_url = save_uploaded_image(
            request.files.get("image"),
            subdir=subdir,
            max_width=max_w,
            max_height=max_h,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify({"url": public_url}), 201


@blogs_bp.route("/media/<media_id>")
def serve_media(media_id: str):
    """Serve validated user-uploaded images stored in the database."""
    row = get_db().execute(
        "SELECT content_type, data FROM media WHERE id = ?", (media_id,)
    ).fetchone()
    if row is None:
        abort(404)
    resp = Response(bytes(row["data"]), mimetype=row["content_type"])
    resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return resp


@blogs_bp.route("/uploads/<subdir>/<path:filename>")
def serve_upload(subdir: str, filename: str):
    """Serve legacy local user-uploaded images if present."""
    if subdir not in ALLOWED_UPLOAD_SUBDIRS:
        abort(404)
    target_dir = Path(current_app.config["UPLOAD_FOLDER"]) / subdir
    return send_from_directory(target_dir, filename)
