"""SpendWise – Cloud-based Personal Expense Tracker (Flask application factory)."""
from flask import Flask, flash, jsonify, redirect, request, url_for
from flask_login import LoginManager
from flask_wtf.csrf import CSRFError, CSRFProtect
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import Config
from .models import User, db

login_manager = LoginManager()
csrf = CSRFProtect()


def create_app(config_object=Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_object)

    # Render terminates HTTPS at its proxy; trust its X-Forwarded-* headers.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please log in to continue."
    login_manager.login_message_category = "info"

    from .api import api_bp
    from .auth import auth_bp
    from .views import views_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(views_bp)
    app.register_blueprint(api_bp)

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    @login_manager.unauthorized_handler
    def unauthorized():
        if request.path.startswith("/api/"):
            return jsonify(error="Authentication required."), 401
        flash(login_manager.login_message, "info")
        return redirect(url_for("auth.login", next=request.path))

    @app.errorhandler(CSRFError)
    def csrf_error(_e):
        if request.path.startswith("/api/"):
            return jsonify(error="Your session token expired. Please refresh the page."), 400
        flash("Your form expired. Please try again.", "error")
        return redirect(request.path)

    @app.errorhandler(SQLAlchemyError)
    def db_error(_e):
        db.session.rollback()
        app.logger.exception("Database error")
        if request.path.startswith("/api/"):
            return jsonify(error="A database error occurred. Please try again."), 500
        return "A database error occurred. Please try again.", 500

    @app.after_request
    def security_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    with app.app_context():
        db.create_all()  # creates tables on first run (safe to call repeatedly)

    return app
