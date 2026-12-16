"""Authentication routes: signup, login, and logout."""

from __future__ import annotations

from flask import (
    Blueprint,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from kalam.db import get_db
from kalam.queries import safe_next_url
from kalam.security import (
    EMAIL_RE,
    USERNAME_RE,
    get_csrf_token,
    hash_password,
    verify_password,
)

auth_bp = Blueprint("auth", __name__)


def _start_user_session(user_id: int, remember: bool = True) -> None:
    """Reset session state on auth to prevent fixation and preserve fresh CSRF token."""
    session.clear()
    session["user_id"] = user_id
    session.permanent = remember
    get_csrf_token()


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    """Create a new author account and log the user in immediately."""
    if g.get("user") is not None:
        return redirect(url_for("blogs.index"))

    form_data = {"name": "", "username": "", "email": ""}
    next_url = safe_next_url(request.args.get("next") or request.form.get("next"))

    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        username = (request.form.get("username") or "").strip().lower().lstrip("@")
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        confirm = request.form.get("confirm_password") or ""

        form_data = {"name": name, "username": username, "email": email}
        errors: list[str] = []

        if len(name) < 2 or len(name) > 60:
            errors.append("Poora naam kam se kam 2 aur zyada se zyada 60 characters ka hona chahiye.")
        if not USERNAME_RE.match(username):
            errors.append("Username mein sirf chhote letters (a-z), numbers (0-9) aur '_' (3-24 chars) use karein.")
        if not EMAIL_RE.match(email):
            errors.append("Sahi email address darj karein.")
        if len(password) < 6:
            errors.append("Password kam se kam 6 characters ka hona chahiye.")
        elif password != confirm:
            errors.append("Dono passwords match nahi kar rahe hain.")

        db = get_db()
        if not errors:
            existing_user = db.execute(
                "SELECT username, email FROM users WHERE username = ? OR email = ?",
                (username, email),
            ).fetchone()
            if existing_user is not None:
                if existing_user["username"] == username:
                    errors.append("Ye username pehle se liya ja chuka hai — koi aur chunein.")
                if existing_user["email"] == email:
                    errors.append("Is email se pehle se account bana hua hai.")

        if errors:
            for err in errors:
                flash(err, "error")
            return render_template("register.html", form=form_data, next_url=next_url), 400

        cur = db.execute(
            """
            INSERT INTO users (name, username, email, password_hash)
            VALUES (?, ?, ?, ?)
            """,
            (name, username, email, hash_password(password)),
        )
        db.commit()

        _start_user_session(cur.lastrowid, remember=True)
        flash(f"Swagat hai {name}! Aapka account ban gaya — ab aap blog likh sakte hain.", "success")
        return redirect(next_url if next_url != "/" else url_for("blogs.write"))

    return render_template("register.html", form=form_data, next_url=next_url)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate by email or username and start a user session."""
    if g.get("user") is not None:
        return redirect(url_for("blogs.index"))

    identifier = ""
    next_url = safe_next_url(request.args.get("next") or request.form.get("next"))

    if request.method == "POST":
        identifier = (request.form.get("identifier") or "").strip().lower().lstrip("@")
        password = request.form.get("password") or ""
        remember = request.form.get("remember") == "on"

        if not identifier or not password:
            flash("Email/Username aur password dono zaroori hain.", "error")
            return render_template("login.html", identifier=identifier, next_url=next_url), 400

        user = get_db().execute(
            "SELECT id, name, password_hash, is_active FROM users WHERE email = ? OR username = ?",
            (identifier, identifier),
        ).fetchone()

        if user is None or not verify_password(user["password_hash"], password):
            flash("Email/Username ya password galat hai.", "error")
            return render_template("login.html", identifier=identifier, next_url=next_url), 401

        if not user["is_active"]:
            flash("Aapka account abhi suspend/inactive hai. Admin se sampark karein.", "error")
            return render_template("login.html", identifier=identifier, next_url=next_url), 403

        _start_user_session(user["id"], remember=remember)
        flash(f"Wapas swagat hai, {user['name']}!", "success")
        return redirect(next_url)

    return render_template("login.html", identifier=identifier, next_url=next_url)


@auth_bp.route("/logout", methods=["POST"])
def logout():
    """Log out the current user safely via POST."""
    session.clear()
    get_csrf_token()
    flash("Aap safaltapoorvak logout ho gaye hain.", "info")
    return redirect(url_for("blogs.index"))
