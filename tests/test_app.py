"""Comprehensive tests for Kalam multi-user blogging platform."""

from __future__ import annotations

import io
import re
from pathlib import Path

import pytest
from PIL import Image

from kalam.wsgi import create_app
from kalam.db import get_db


def _extract_csrf(html_bytes: bytes) -> str:
    match = re.search(rb'name="csrf-token"\s+content="([a-f0-9]+)"', html_bytes)
    assert match is not None, "CSRF meta tag not found in HTML response"
    return match.group(1).decode("ascii")


def _make_png_bytes(color=(120, 80, 200), size=(64, 64)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def app(tmp_path: Path):
    application = create_app(
        {
            "TESTING": True,
            "INSTANCE_DIR": str(tmp_path),
            "DATABASE_PATH": str(tmp_path / "test_kalam.db"),
            "UPLOAD_FOLDER": str(tmp_path / "uploads"),
            "SECRET_KEY": "pytest-secret-key",
            "SEED_DATA": True,
        }
    )
    return application


@pytest.fixture()
def client(app):
    return app.test_client()


def _register_and_login(client, name: str, username: str, email: str, password: str = "secret123"):
    page = client.get("/register")
    csrf = _extract_csrf(page.data)
    res = client.post(
        "/register",
        data={
            "csrf_token": csrf,
            "name": name,
            "username": username,
            "email": email,
            "password": password,
            "confirm_password": password,
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    return _extract_csrf(res.data)


def test_open_reading_and_discovery_filters(client):
    home = client.get("/")
    assert home.status_code == 200
    assert b"Kalam" in home.data
    assert b"Minimalism" in home.data

    # Search by Hindi/Hinglish keyword and tag
    search_res = client.get("/?q=banaras")
    assert search_res.status_code == 200
    assert b"banaras-ki-woh-subah" in search_res.data

    ajax_res = client.get("/?tag=python&ajax=1")
    assert ajax_res.status_code == 200
    assert b"Python Backend" in ajax_res.data

    # Anonymous user can read published blog and view author profile
    post_res = client.get("/blog/minimalism-sirf-design-nahi-sochne-ka-tarika")
    assert post_res.status_code == 200
    assert b"Meera Nair" in post_res.data

    profile_res = client.get("/u/meera")
    assert profile_res.status_code == 200
    assert b"@meera" in profile_res.data


def test_csrf_protection_enforced(client):
    res = client.post(
        "/register",
        data={
            "name": "No Token",
            "username": "notoken",
            "email": "no@example.com",
            "password": "password123",
            "confirm_password": "password123",
        },
    )
    assert res.status_code == 403


def test_auth_signup_login_logout_and_validation(app, client):
    page = client.get("/register")
    csrf = _extract_csrf(page.data)

    bad = client.post(
        "/register",
        data={
            "csrf_token": csrf,
            "name": "Riya",
            "username": "Bad Name!",
            "email": "not-an-email",
            "password": "123",
            "confirm_password": "456",
        },
    )
    assert bad.status_code == 400

    csrf = _register_and_login(client, "Riya Verma", "riya_writes", "riya@example.com")
    with app.app_context():
        row = get_db().execute(
            "SELECT password_hash FROM users WHERE username = 'riya_writes'"
        ).fetchone()
        assert row is not None
        assert row["password_hash"] != "secret123"

    # Logout and re-login using username
    out = client.post("/logout", data={"csrf_token": csrf}, follow_redirects=True)
    assert out.status_code == 200
    assert b"Account Banayein" in out.data

    login_page = client.get("/login")
    csrf = _extract_csrf(login_page.data)

    bad_login = client.post(
        "/login",
        data={"csrf_token": csrf, "identifier": "riya_writes", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    ok_login = client.post(
        "/login",
        data={"csrf_token": csrf, "identifier": "riya_writes", "password": "secret123"},
        follow_redirects=True,
    )
    assert ok_login.status_code == 200
    assert b"Naya Blog Likhein" in ok_login.data


def test_blog_draft_publish_xss_sanitization_and_ownership(app, client):
    csrf_riya = _register_and_login(client, "Riya", "riya1", "riya1@example.com")

    # Save draft via JSON autosave with Devanagari title
    draft_res = client.post(
        "/write",
        json={
            "title": "मेरा पहला ड्राफ्ट",
            "subtitle": "Sub",
            "content_html": "<p>Ye abhi private draft hai.</p>",
            "category": "Kahani & Sahitya",
            "tags": "hindi, story",
            "action": "draft",
        },
        headers={"X-CSRF-Token": csrf_riya, "Accept": "application/json"},
    )
    assert draft_res.status_code == 200
    draft_data = draft_res.get_json()
    post_id = draft_data["post_id"]
    slug = draft_data["slug"]
    assert slug.startswith("lekh-")

    # Author can preview draft; anonymous user gets 404
    assert client.get(f"/blog/{slug}").status_code == 200

    other_client = app.test_client()
    assert other_client.get(f"/blog/{slug}").status_code == 404

    # Another logged-in user cannot edit or delete Riya's post
    csrf_aman = _register_and_login(other_client, "Aman", "aman1", "aman1@example.com")
    assert other_client.get(f"/edit/{post_id}").status_code == 403
    assert (
        other_client.post(f"/post/{post_id}/delete", data={"csrf_token": csrf_aman}).status_code
        == 403
    )

    # Publish with malicious XSS payload -> bleach must strip script & js URLs
    pub_res = client.post(
        f"/edit/{post_id}",
        data={
            "csrf_token": csrf_riya,
            "title": "मेरा पहला प्रकाशित ब्लॉग",
            "subtitle": "Safe subtitle",
            "content_html": (
                '<p>Hello <strong>World</strong></p>'
                '<script>alert("xss")</script>'
                '<img src="javascript:alert(1)" onerror="alert(2)">'
                '<a href="javascript:evil()">bad</a>'
            ),
            "category": "Kahani & Sahitya",
            "tags": "hindi, #kalam",
            "action": "publish",
        },
        follow_redirects=True,
    )
    assert pub_res.status_code == 200
    assert b'<script>alert' not in pub_res.data
    assert b"javascript:" not in pub_res.data
    assert b"onerror=" not in pub_res.data
    assert b"<strong>World</strong>" in pub_res.data

    with app.app_context():
        stored_html = get_db().execute(
            "SELECT content_html FROM posts WHERE id = ?", (post_id,)
        ).fetchone()["content_html"]
        assert "<script" not in stored_html.lower()
        assert "javascript:" not in stored_html.lower()
        assert "onerror" not in stored_html.lower()

    # Now anonymous visitor can read it
    assert app.test_client().get(f"/blog/{slug}").status_code == 200

    # Delete post as owner
    del_res = client.post(
        f"/post/{post_id}/delete", data={"csrf_token": csrf_riya}, follow_redirects=True
    )
    assert del_res.status_code == 200
    assert app.test_client().get(f"/blog/{slug}").status_code == 404


def test_image_upload_validation_and_serving(client):
    csrf = _register_and_login(client, "Photo Author", "photo_user", "photo@example.com")

    # Reject non-image data
    bad_up = client.post(
        "/api/upload-image",
        data={"kind": "editor", "image": (io.BytesIO(b"not an image"), "fake.png")},
        headers={"X-CSRF-Token": csrf, "Accept": "application/json"},
        content_type="multipart/form-data",
    )
    assert bad_up.status_code == 400

    # Accept valid PNG image and serve it cleanly
    good_up = client.post(
        "/api/upload-image",
        data={"kind": "cover", "image": (io.BytesIO(_make_png_bytes()), "cover.png")},
        headers={"X-CSRF-Token": csrf, "Accept": "application/json"},
        content_type="multipart/form-data",
    )
    assert good_up.status_code == 201
    img_url = good_up.get_json()["url"]
    assert img_url.startswith("/media/")

    served = client.get(img_url)
    assert served.status_code == 200
    assert len(served.data) > 100


def test_likes_bookmarks_comments_follow_and_settings(app, client):
    csrf = _register_and_login(client, "Reader One", "reader1", "reader1@example.com")

    with app.app_context():
        post = get_db().execute(
            "SELECT id, slug FROM posts WHERE status = 'published' ORDER BY id ASC LIMIT 1"
        ).fetchone()
        post_id = post["id"]

    # Like toggle
    like1 = client.post(f"/api/posts/{post_id}/like", headers={"X-CSRF-Token": csrf})
    assert like1.status_code == 200
    assert like1.get_json()["liked"] is True

    like2 = client.post(f"/api/posts/{post_id}/like", headers={"X-CSRF-Token": csrf})
    assert like2.status_code == 200
    assert like2.get_json()["liked"] is False

    # Bookmark toggle + Saved Blogs page
    bm = client.post(f"/api/posts/{post_id}/bookmark", headers={"X-CSRF-Token": csrf})
    assert bm.status_code == 200
    assert bm.get_json()["bookmarked"] is True
    saved_page = client.get("/saved")
    assert saved_page.status_code == 200
    assert b"Shuruat Kaise Karein" in saved_page.data

    # Comment + reply + delete
    c1 = client.post(
        f"/api/posts/{post_id}/comments",
        json={"body": "Bahut badhiya blog!"},
        headers={"X-CSRF-Token": csrf, "Accept": "application/json"},
    )
    assert c1.status_code == 201
    cid = c1.get_json()["comment"]["id"]

    c2 = client.post(
        f"/api/posts/{post_id}/comments",
        json={"body": "Shukriya!", "parent_id": cid},
        headers={"X-CSRF-Token": csrf, "Accept": "application/json"},
    )
    assert c2.status_code == 201
    assert c2.get_json()["comment"]["parent_id"] == cid

    del_c = client.post(
        f"/api/comments/{cid}/delete",
        headers={"X-CSRF-Token": csrf, "Accept": "application/json"},
    )
    assert del_c.status_code == 200
    assert del_c.get_json()["deleted"] is True

    # Follow another author + self-follow rejection
    self_f = client.post("/api/users/reader1/follow", headers={"X-CSRF-Token": csrf})
    assert self_f.status_code == 400

    f_res = client.post("/api/users/kabir/follow", headers={"X-CSRF-Token": csrf})
    assert f_res.status_code == 200
    assert f_res.get_json()["following"] is True

    following_feed = client.get("/?feed=following")
    assert following_feed.status_code == 200
    assert b"Kabir Verma" in following_feed.data

    # Settings: profile update strips unsafe javascript URL & password change works
    set_res = client.post(
        "/settings",
        data={
            "csrf_token": csrf,
            "form_type": "profile",
            "name": "Reader Updated",
            "bio": "Tech aur sahitya premi",
            "website_url": "javascript:alert(1)",
            "twitter_handle": "@reader_x",
            "github_handle": "https://github.com/readergh",
        },
        follow_redirects=True,
    )
    assert set_res.status_code == 200
    assert b"Reader Updated" in set_res.data
    assert b"javascript:" not in set_res.data

    pw_res = client.post(
        "/settings",
        data={
            "csrf_token": csrf,
            "form_type": "password",
            "current_password": "secret123",
            "new_password": "newsecret456",
            "confirm_password": "newsecret456",
        },
        follow_redirects=True,
    )
    assert pw_res.status_code == 200
    assert b"password update ho gaya" in pw_res.data


def test_admin_managing_dashboard_verification_and_moderation(app, client):
    # Anonymous user is redirected to login
    anon_admin = client.get("/admin/")
    assert anon_admin.status_code == 302
    assert "/login" in anon_admin.headers["Location"]

    # Normal registered user cannot access /admin or verify anyone
    csrf_user = _register_and_login(client, "Neha Gupta", "neha_g", "neha@example.com")
    assert client.get("/admin/").status_code == 403
    assert client.post("/admin/users/1/toggle-verify", data={"csrf_token": csrf_user}).status_code == 403

    with app.app_context():
        neha = get_db().execute(
            "SELECT id, is_verified, is_admin FROM users WHERE username = 'neha_g'"
        ).fetchone()
        assert neha["is_verified"] == 0
        assert neha["is_admin"] == 0
        neha_id = neha["id"]
        admin_id = get_db().execute(
            "SELECT id FROM users WHERE username = 'admin'"
        ).fetchone()["id"]

    # Admin logs in
    admin_client = app.test_client()
    login_page = admin_client.get("/login")
    csrf_admin = _extract_csrf(login_page.data)
    res = admin_client.post(
        "/login",
        data={"csrf_token": csrf_admin, "identifier": "admin", "password": "admin1234"},
        follow_redirects=True,
    )
    assert res.status_code == 200
    csrf_admin = _extract_csrf(res.data)

    # Admin dashboard shows total accounts (4 seeded + neha_g = 5) and neha's details
    dash = admin_client.get("/admin/")
    assert dash.status_code == 200
    assert b"Main Managing Dashboard" in dash.data
    assert b"neha@example.com" in dash.data
    assert b"@neha_g" in dash.data

    # Filter pending accounts shows neha_g and kabir
    pending = admin_client.get("/admin/?filter=pending")
    assert pending.status_code == 200
    assert b"@neha_g" in pending.data
    assert b"@aarav" not in pending.data

    # Admin verifies neha_g via AJAX JSON
    v_res = admin_client.post(
        f"/admin/users/{neha_id}/toggle-verify",
        headers={"X-CSRF-Token": csrf_admin, "Accept": "application/json"},
    )
    assert v_res.status_code == 200
    assert v_res.get_json()["verified"] is True

    # Verified badge appears on neha_g's public profile
    neha_profile = client.get("/u/neha_g")
    assert neha_profile.status_code == 200
    assert b"Verified Account" in neha_profile.data

    # Admin cannot suspend or delete self
    self_susp = admin_client.post(
        f"/admin/users/{admin_id}/toggle-active",
        headers={"X-CSRF-Token": csrf_admin, "Accept": "application/json"},
    )
    assert self_susp.status_code == 400

    # Admin suspends neha_g -> neha's session is invalidated and login is blocked (403)
    susp_res = admin_client.post(
        f"/admin/users/{neha_id}/toggle-active",
        headers={"X-CSRF-Token": csrf_admin, "Accept": "application/json"},
    )
    assert susp_res.status_code == 200
    assert susp_res.get_json()["active"] is False

    # Suspended user gets logged out automatically on next request and cannot log back in
    assert client.get("/dashboard").status_code == 302
    login_page2 = client.get("/login")
    csrf2 = _extract_csrf(login_page2.data)
    blocked_login = client.post(
        "/login",
        data={"csrf_token": csrf2, "identifier": "neha_g", "password": "secret123"},
    )
    assert blocked_login.status_code == 403

    # Admin can view & moderate posts tab
    posts_tab = admin_client.get("/admin/?tab=posts")
    assert posts_tab.status_code == 200
    assert b"Shuruat Kaise Karein" in posts_tab.data


def test_legacy_db_migration_adds_admin_and_verification_columns(tmp_path: Path):
    import sqlite3

    legacy_db = tmp_path / "legacy.db"
    conn = sqlite3.connect(legacy_db)
    conn.executescript(
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            username TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            bio TEXT NOT NULL DEFAULT '',
            avatar_path TEXT NOT NULL DEFAULT '',
            website_url TEXT NOT NULL DEFAULT '',
            twitter_handle TEXT NOT NULL DEFAULT '',
            github_handle TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        INSERT INTO users (name, username, email, password_hash)
        VALUES ('Old User', 'olduser', 'old@example.com', 'hash');
        """
    )
    conn.commit()
    conn.close()

    migrated_app = create_app(
        {
            "TESTING": True,
            "INSTANCE_DIR": str(tmp_path),
            "DATABASE_PATH": str(legacy_db),
            "UPLOAD_FOLDER": str(tmp_path / "uploads"),
            "SECRET_KEY": "migrate-test",
            "SEED_DATA": True,
        }
    )
    with migrated_app.app_context():
        row = get_db().execute(
            "SELECT is_admin, is_verified, is_active, verified_at FROM users WHERE username = 'olduser'"
        ).fetchone()
        assert row is not None
        assert row["is_admin"] == 0
        assert row["is_verified"] == 0
        assert row["is_active"] == 1
        assert row["verified_at"] is None


def test_health_endpoint_postgres_sql_translator_and_vercel_entrypoint(monkeypatch, tmp_path: Path):
    from kalam.config import get_default_instance_dir
    from kalam.db import DbRow, translate_sql_for_postgres

    # Health endpoint check
    app = create_app(
        {
            "TESTING": True,
            "INSTANCE_DIR": str(tmp_path),
            "DATABASE_PATH": str(tmp_path / "health.db"),
            "UPLOAD_FOLDER": str(tmp_path / "uploads"),
            "SECRET_KEY": "health-secret",
            "SEED_DATA": False,
        }
    )
    resp = app.test_client().get("/health")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "ok"}

    # Serverless /tmp fallback check
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("KALAM_INSTANCE_DIR", raising=False)
    serverless_dir = get_default_instance_dir()
    assert "kalam_instance" in str(serverless_dir)

    # Postgres SQL translator & DbRow check
    pg_sql, ret_id = translate_sql_for_postgres(
        "INSERT INTO posts (author_id, title) VALUES (?, ?) /* '?' */"
    )
    assert ret_id is True
    assert "%s" in pg_sql
    assert pg_sql.endswith("RETURNING id")

    ign_sql, ret_ign = translate_sql_for_postgres(
        "INSERT OR IGNORE INTO post_tags (post_id, tag) VALUES (?, ?)"
    )
    assert ret_ign is False
    assert "ON CONFLICT DO NOTHING" in ign_sql

    upd_sql, _ = translate_sql_for_postgres(
        "UPDATE posts SET updated_at = datetime('now') WHERE title = 'what?' AND id = ?"
    )
    assert "'what?'" in upd_sql
    assert "CURRENT_TIMESTAMP" in upd_sql
    assert upd_sql.endswith("AND id = %s")

    row = DbRow(["id", "username"], (7, "desire"))
    assert row["id"] == 7
    assert row[1] == "desire"
    assert dict(row) == {"id": 7, "username": "desire"}

    # Vercel entrypoint & static assets served from public/static
    import api.index as vercel_entry

    assert vercel_entry.app is not None
    css_resp = app.test_client().get("/static/css/main.css")
    assert css_resp.status_code == 200
    assert b"--bg:" in css_resp.data
