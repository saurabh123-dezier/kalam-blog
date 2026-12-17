"""Shared SQL query helpers for feeds, post enrichment, search, and safe redirects."""

from __future__ import annotations

import math
from typing import Any
from urllib.parse import urlparse

from kalam.config import POSTS_PER_PAGE
from kalam.db import get_db


def safe_next_url(raw_next: str | None, fallback: str = "/") -> str:
    """Restrict post-auth redirects to safe relative paths within this site."""
    candidate = (raw_next or "").strip()
    if not candidate or not candidate.startswith("/") or candidate.startswith("//"):
        return fallback
    parsed = urlparse(candidate)
    if parsed.scheme or parsed.netloc:
        return fallback
    return candidate


def _attach_tags_and_viewer_flags(
    posts: list[dict[str, Any]], viewer_id: int | None
) -> list[dict[str, Any]]:
    """Batch-load tags and viewer like/bookmark flags without N+1 queries."""
    if not posts:
        return posts

    db = get_db()
    post_ids = [p["id"] for p in posts]
    placeholders = ",".join("?" for _ in post_ids)

    tags_map: dict[int, list[str]] = {pid: [] for pid in post_ids}
    tag_rows = db.execute(
        f"SELECT post_id, tag FROM post_tags WHERE post_id IN ({placeholders}) ORDER BY tag ASC",
        post_ids,
    ).fetchall()
    for row in tag_rows:
        tags_map[row["post_id"]].append(row["tag"])

    liked_set: set[int] = set()
    bookmarked_set: set[int] = set()
    if viewer_id is not None:
        liked_rows = db.execute(
            f"SELECT post_id FROM likes WHERE user_id = ? AND post_id IN ({placeholders})",
            [viewer_id, *post_ids],
        ).fetchall()
        liked_set = {r["post_id"] for r in liked_rows}

        bm_rows = db.execute(
            f"SELECT post_id FROM bookmarks WHERE user_id = ? AND post_id IN ({placeholders})",
            [viewer_id, *post_ids],
        ).fetchall()
        bookmarked_set = {r["post_id"] for r in bm_rows}

    for post in posts:
        pid = post["id"]
        post["tags"] = tags_map.get(pid, [])
        post["viewer_liked"] = pid in liked_set
        post["viewer_bookmarked"] = pid in bookmarked_set
        snippet_src = post["subtitle"].strip() or post["content_text"]
        post["excerpt"] = (
            f"{snippet_src[:175].rstrip()}..." if len(snippet_src) > 175 else snippet_src
        )

    return posts


def query_published_posts(
    *,
    q: str = "",
    category: str = "",
    tag: str = "",
    sort: str = "latest",
    author_id: int | None = None,
    follower_id: int | None = None,
    bookmarked_by: int | None = None,
    viewer_id: int | None = None,
    page: int = 1,
    per_page: int = POSTS_PER_PAGE,
) -> tuple[list[dict[str, Any]], int, int]:
    """Fetch filtered, paginated published posts with counts and viewer state."""
    db = get_db()
    clauses = ["p.status = 'published'"]
    join_params: list[Any] = []
    where_params: list[Any] = []
    joins: list[str] = ["JOIN users u ON u.id = p.author_id"]

    clean_q = (q or "").strip()
    if clean_q:
        like_term = f"%{clean_q.lower()}%"
        clauses.append(
            "(LOWER(p.title) LIKE ? OR LOWER(p.subtitle) LIKE ? OR LOWER(p.content_text) LIKE ? "
            "OR LOWER(u.name) LIKE ? OR LOWER(u.username) LIKE ? OR EXISTS ("
            "SELECT 1 FROM post_tags pt_s WHERE pt_s.post_id = p.id AND LOWER(pt_s.tag) LIKE ?))"
        )
        where_params.extend([like_term, like_term, like_term, like_term, like_term, like_term])

    if category:
        clauses.append("p.category = ?")
        where_params.append(category)

    if tag:
        joins.append("JOIN post_tags pt_f ON pt_f.post_id = p.id AND pt_f.tag = ?")
        join_params.append(tag.lower())

    if author_id is not None:
        clauses.append("p.author_id = ?")
        where_params.append(author_id)

    if follower_id is not None:
        joins.append("JOIN follows f ON f.following_id = p.author_id AND f.follower_id = ?")
        join_params.append(follower_id)

    if bookmarked_by is not None:
        joins.append("JOIN bookmarks bm_f ON bm_f.post_id = p.id AND bm_f.user_id = ?")
        join_params.append(bookmarked_by)

    params = [*join_params, *where_params]

    join_sql = "\n".join(joins)
    where_sql = " AND ".join(clauses)

    total = db.execute(
        f"SELECT COUNT(*) FROM posts p {join_sql} WHERE {where_sql}",
        params,
    ).fetchone()[0]

    total_pages = max(1, math.ceil(total / per_page))
    safe_page = max(1, min(page, total_pages))
    offset = (safe_page - 1) * per_page

    order_sql = {
        "popular": "p.views_count DESC, likes_count DESC, p.published_at DESC",
        "liked": "likes_count DESC, p.published_at DESC",
    }.get(sort, "p.published_at DESC, p.id DESC")

    rows = db.execute(
        f"""
        SELECT
            p.*,
            u.name AS author_name,
            u.username AS author_username,
            u.avatar_path AS author_avatar,
            u.is_verified AS author_verified,
            (SELECT COUNT(*) FROM likes l WHERE l.post_id = p.id) AS likes_count,
            (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comments_count
        FROM posts p
        {join_sql}
        WHERE {where_sql}
        ORDER BY {order_sql}
        LIMIT ? OFFSET ?
        """,
        [*params, per_page, offset],
    ).fetchall()

    posts = [dict(r) for r in rows]
    _attach_tags_and_viewer_flags(posts, viewer_id)
    return posts, total, total_pages


def get_trending_tags(limit: int = 10) -> list[dict[str, Any]]:
    """Return most frequently used tags across published posts."""
    rows = get_db().execute(
        """
        SELECT pt.tag, COUNT(*) AS usage_count
        FROM post_tags pt
        JOIN posts p ON p.id = pt.post_id
        WHERE p.status = 'published'
        GROUP BY pt.tag
        ORDER BY usage_count DESC, pt.tag ASC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def get_post_by_slug(slug: str, viewer_id: int | None = None) -> dict[str, Any] | None:
    """Fetch a single post with full author stats and engagement metadata."""
    db = get_db()
    row = db.execute(
        """
        SELECT
            p.*,
            u.name AS author_name,
            u.username AS author_username,
            u.avatar_path AS author_avatar,
            u.bio AS author_bio,
            u.is_verified AS author_verified,
            (SELECT COUNT(*) FROM likes l WHERE l.post_id = p.id) AS likes_count,
            (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comments_count,
            (SELECT COUNT(*) FROM follows f WHERE f.following_id = u.id) AS author_followers
        FROM posts p
        JOIN users u ON u.id = p.author_id
        WHERE p.slug = ?
        """,
        (slug,),
    ).fetchone()
    if row is None:
        return None

    post = dict(row)
    _attach_tags_and_viewer_flags([post], viewer_id)
    if viewer_id is not None and viewer_id != post["author_id"]:
        follows = db.execute(
            "SELECT 1 FROM follows WHERE follower_id = ? AND following_id = ?",
            (viewer_id, post["author_id"]),
        ).fetchone()
        post["viewer_follows_author"] = follows is not None
    else:
        post["viewer_follows_author"] = False
    return post


def get_post_comments(post_id: int) -> list[dict[str, Any]]:
    """Return chronological comments with commenter details and nested replies."""
    rows = get_db().execute(
        """
        SELECT
            c.id, c.post_id, c.user_id, c.parent_id, c.body, c.created_at,
            u.name AS author_name,
            u.username AS author_username,
            u.avatar_path AS author_avatar,
            u.is_verified AS author_verified
        FROM comments c
        JOIN users u ON u.id = c.user_id
        WHERE c.post_id = ?
        ORDER BY c.created_at ASC, c.id ASC
        """,
        (post_id,),
    ).fetchall()

    top_level: list[dict[str, Any]] = []
    by_id: dict[int, dict[str, Any]] = {}
    for row in rows:
        item = dict(row)
        item["replies"] = []
        by_id[item["id"]] = item

    for item in by_id.values():
        parent_id = item["parent_id"]
        if parent_id and parent_id in by_id:
            by_id[parent_id]["replies"].append(item)
        else:
            top_level.append(item)

    return top_level
