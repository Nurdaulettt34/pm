"""HTML pages: landing, workspace, profile, forms, search, requests and history."""
from functools import wraps
from io import BytesIO
from secrets import compare_digest, token_urlsafe

from flask import Blueprint, Response, abort, g, redirect, render_template, request, session, url_for
from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.exceptions import RequestEntityTooLarge

from .auth import load_current_user, login_required_api, login_required_page
from .extensions import db
from .models import SELF_REGISTER_ROLES

bp = Blueprint("pages", __name__)


def student_page(view):
    """Pages of a student's own paperwork (documents, checklist, requests, history, profile).
    Staff and administrators work in Incoming requests instead."""
    @login_required_page
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user.role.value not in SELF_REGISTER_ROLES:
            return redirect(url_for("workflows.inbox"))
        return view(*args, **kwargs)
    return wrapped


@bp.get("/")
def landing():
    """Public main page. Logged-in users see a shortcut to their workspace."""
    return render_template("landing.html", user=load_current_user())


@bp.get("/dashboard")
@student_page
def dashboard():
    """Overview of the student's documents, requests and notifications.
    All figures are loaded from the existing APIs (/api/profile, /api/notifications)."""
    if g.user.onboarded_at is None:  # first visit after confirming the email
        return redirect(url_for("pages.welcome"))
    return render_template("dashboard.html", user=g.user, active="dashboard")


@bp.get("/app")
@student_page
def workspace():
    if g.user.onboarded_at is None:  # first visit after confirming the email
        return redirect(url_for("pages.welcome"))
    return render_template("index.html", user=g.user, active="documents")


@bp.get("/welcome")
@student_page
def welcome():
    return render_template("welcome.html", user=g.user)


@bp.get("/profile")
@login_required_page
def profile():
    """Everyone's own profile. Students and applicants: personal and academic details
    (JS page). Staff and administrators: account, office, capabilities and workload."""
    if "avatar_token" not in session:
        session["avatar_token"] = token_urlsafe(32)
    if g.user.role.value not in SELF_REGISTER_ROLES:
        from .account import account_page
        return account_page()
    from .profile import FACULTIES
    return render_template("profile.html", user=g.user, active="profile", faculties=FACULTIES)


@bp.get("/profile/photo")
@login_required_api
def profile_photo():
    if g.user.avatar_data is None:
        abort(404)
    return Response(g.user.avatar_data, mimetype="image/jpeg", headers={"Cache-Control": "private, no-store"})


@bp.post("/profile/photo")
@login_required_api
def update_profile_photo():
    request.max_content_length = 5 * 1024 * 1024 + 65536
    token = session.get("avatar_token")
    try:
        form = request.form
    except RequestEntityTooLarge:
        session["avatar_feedback"] = "invalid"
        return redirect(url_for("pages.profile"))
    if not token or not compare_digest(token.encode(), form.get("token", "").encode()):
        abort(403)
    if form.get("action") == "remove":
        g.user.avatar_data = None
    else:
        upload = request.files.get("photo")
        data = upload.stream.read(5 * 1024 * 1024 + 1) if upload else b""
        try:
            if len(data) > 5 * 1024 * 1024:
                raise ValueError
            with Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as original:
                if original.width * original.height > 25_000_000:
                    raise ValueError
                image = ImageOps.exif_transpose(original).convert("RGB")
                image.thumbnail((384, 384), Image.Resampling.LANCZOS)
                output = BytesIO()
                image.save(output, "JPEG", quality=88)
                g.user.avatar_data = output.getvalue()
        except (ValueError, UnidentifiedImageError, OSError, Image.DecompressionBombError):
            session["avatar_feedback"] = "invalid"
            return redirect(url_for("pages.profile"))
    db.session.commit()
    session["avatar_feedback"] = "saved"
    return redirect(url_for("pages.profile"))


@bp.get("/checklist")
@student_page
def checklist_page():
    """Personal document checklist for a goal."""
    return render_template("checklist.html", user=g.user, active="checklist")


@bp.get("/forms")
@login_required_page
def forms():
    """US6 "Find a form" is now part of the search page (search + forms catalogue)."""
    return redirect(url_for("pages.search_page") + "#catalog")


@bp.get("/search")
@login_required_page
def search_page():
    """US6 + US15: one page — smart search over regulations, forms and the
    user's own documents, plus the catalogue of all forms by category."""
    return render_template("search.html", user=g.user, active="search")


@bp.get("/requests")
@student_page
def requests_page():
    return render_template("requests.html", user=g.user, active="requests", mode="list", form_code="")


@bp.get("/requests/new")
@student_page
def new_request_page():
    code = (request.args.get("form") or "").strip().upper()[:40]
    return render_template("requests.html", user=g.user, active="requests", mode="new", form_code=code)


@bp.get("/history")
@student_page
def history_page():
    return render_template("history.html", user=g.user, active="history")


@bp.get("/notifications")
@login_required_page
def notifications_page():
    return render_template("notifications.html", user=g.user, active="notifications")
