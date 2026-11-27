"""Application configuration, read from environment variables."""
import os


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL", "sqlite:///spendwise.db")
    # Render (and Heroku-style) URLs may start with postgres://, which SQLAlchemy no longer accepts.
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-change-me")
    SQLALCHEMY_DATABASE_URI = _database_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 280}

    # Cookie hardening. Render sets RENDER=true, and the app is served over HTTPS there.
    _ON_HTTPS = os.environ.get("RENDER") == "true" or os.environ.get("FORCE_HTTPS") == "1"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _ON_HTTPS
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SECURE = _ON_HTTPS
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 24 * 7  # 7 days

    WTF_CSRF_TIME_LIMIT = None  # token lives as long as the session
    DEFAULT_CURRENCY = os.environ.get("DEFAULT_CURRENCY", "BDT")


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    WTF_CSRF_ENABLED = False
    SECRET_KEY = "test"
