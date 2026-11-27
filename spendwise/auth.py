"""Sign up, log in, log out."""
import re
from urllib.parse import urlparse

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from .models import User, db, seed_default_categories

auth_bp = Blueprint("auth", __name__)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
CURRENCIES = ["BDT", "USD", "EUR", "GBP", "INR", "CAD", "AUD"]


def _safe_next(target):
    """Only allow redirects to paths on this site (prevents open redirects)."""
    if not target or not target.startswith("/") or target.startswith("//"):
        return None
    parsed = urlparse(target)
    return None if parsed.scheme or parsed.netloc else target


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("views.dashboard"))

    form = {"name": "", "email": "", "currency": current_app.config["DEFAULT_CURRENCY"]}
    if request.method == "POST":
        form["name"] = request.form.get("name", "").strip()
        form["email"] = request.form.get("email", "").strip().lower()
        form["currency"] = request.form.get("currency", "BDT")
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        errors = []
        if not 1 <= len(form["name"]) <= 80:
            errors.append("Please enter your name (max 80 characters).")
        if not EMAIL_RE.match(form["email"]) or len(form["email"]) > 255:
            errors.append("Please enter a valid email address.")
        if len(password) < 8 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
            errors.append("Password must be at least 8 characters and include a letter and a number.")
        if password != confirm:
            errors.append("Passwords do not match.")
        if form["currency"] not in CURRENCIES:
            errors.append("Please choose a supported currency.")
        if not errors and User.query.filter_by(email=form["email"]).first():
            errors.append("An account with that email already exists.")

        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("register.html", form=form, currencies=CURRENCIES), 400

        user = User(name=form["name"], email=form["email"], currency=form["currency"])
        user.set_password(password)
        db.session.add(user)
        db.session.flush()  # get user.id
        seed_default_categories(user)
        db.session.commit()

        login_user(user)
        flash(f"Welcome to SpendWise, {user.name}!", "success")
        return redirect(url_for("views.dashboard"))

    return render_template("register.html", form=form, currencies=CURRENCIES)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("views.dashboard"))

    email = ""
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email).first()
        if user is None or not user.check_password(password):
            flash("Incorrect email or password.", "error")  # same message for both cases
            return render_template("login.html", email=email), 401

        login_user(user, remember=bool(request.form.get("remember")))
        return redirect(_safe_next(request.args.get("next")) or url_for("views.dashboard"))

    return render_template("login.html", email=email)


@auth_bp.post("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))
