"""Page routes (HTML)."""
from flask import Blueprint, redirect, render_template, url_for
from flask_login import current_user, login_required

views_bp = Blueprint("views", __name__)


@views_bp.get("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("views.dashboard"))
    return redirect(url_for("auth.login"))


@views_bp.get("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html", user=current_user)
