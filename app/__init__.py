import os
import secrets
import tempfile
import warnings

from flask import Flask, abort, request, session

from .models import db

SETUP_HINT = (
    "AI Study Planner requires PostgreSQL.\n"
    "Locally: install PostgreSQL, create a database named ai_study_planner "
    "(see README, 'PostgreSQL setup'), copy .env.example to .env and set:\n"
    "   DATABASE_URL=postgresql+psycopg://postgres:yourpassword@localhost:5432/ai_study_planner\n"
    "then run: python run.py\n"
    "On Vercel: set DATABASE_URL (e.g. a Neon connection string, "
    "postgresql://...?sslmode=require) and SECRET_KEY in the project's "
    "Environment Variables (see README, 'Deploy on Vercel')."
)


def _writable_dir(preferred, fallback_name):
    """Return a writable directory, falling back to the temp dir.

    Serverless filesystems (Vercel) are read-only except for /tmp, so the
    instance/upload folders must not assume the project dir is writable.
    UPLOAD_FOLDER env var overrides the upload location explicitly.
    """
    for candidate in (preferred,
                      os.path.join(tempfile.gettempdir(), fallback_name)):
        try:
            os.makedirs(candidate, exist_ok=True)
            probe = os.path.join(candidate, ".write-test")
            with open(probe, "w") as fh:
                fh.write("ok")
            os.remove(probe)
            return candidate
        except OSError:
            continue
    return tempfile.gettempdir()


def _postgres_url():
    """Return a validated PostgreSQL DATABASE_URL or raise a clear error."""
    url = (os.environ.get("DATABASE_URL") or "").strip()
    if not url:
        raise RuntimeError("DATABASE_URL is not set.\n" + SETUP_HINT)
    if url.startswith("postgres://"):  # common hosted-provider spelling
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    if not url.startswith(("postgresql+psycopg://", "postgresql+psycopg2://")):
        raise RuntimeError(
            "DATABASE_URL must point to PostgreSQL "
            "(postgresql+psycopg://user:password@host:5432/ai_study_planner).\n"
            + SETUP_HINT)
    return url


def create_app(test_config=None):
    # Templates/static resolve relative to the app package (not cwd), so
    # they work unchanged in Vercel's serverless filesystem.
    app = Flask(__name__, instance_relative_config=True)
    upload_dir = _writable_dir(
        os.environ.get("UPLOAD_FOLDER")
        or os.path.join(app.instance_path, "uploads"),
        "ai-study-planner-uploads",
    )

    # Tests inject their own isolated database URI via test_config; the real
    # app always requires PostgreSQL through DATABASE_URL (no fallback).
    if test_config and test_config.get("SQLALCHEMY_DATABASE_URI"):
        database_url = test_config["SQLALCHEMY_DATABASE_URI"]
    else:
        database_url = _postgres_url()

    secret_key = os.environ.get("SECRET_KEY", "").strip()
    if not secret_key:
        if os.environ.get("VERCEL"):
            warnings.warn(
                "SECRET_KEY is not set: sessions will not survive restarts "
                "and are not secure. Set SECRET_KEY in Vercel Environment "
                "Variables.", RuntimeWarning, stacklevel=2)
        secret_key = "dev-only-change-me-in-env"

    # Serverless-friendly pooling for hosted Postgres (e.g. Neon): verify
    # connections before use (cold starts / idle drops), recycle often, and
    # keep the pool tiny since each function instance is short-lived. These
    # options are harmless for a local PostgreSQL too. SQLite (tests only)
    # does not accept pool sizing, so only apply them to PostgreSQL URLs.
    engine_options = {}
    if database_url.startswith("postgresql"):
        engine_options = {
            "pool_pre_ping": True,
            "pool_recycle": 300,
            "pool_size": 2,
            "max_overflow": 3,
            "pool_timeout": 10,
        }

    app.config.update(
        SECRET_KEY=secret_key,
        SQLALCHEMY_DATABASE_URI=database_url,
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SQLALCHEMY_ENGINE_OPTIONS=engine_options,
        MAX_CONTENT_LENGTH=10 * 1024 * 1024,  # 10 MB uploads
        UPLOAD_FOLDER=upload_dir,
    )
    if test_config:
        app.config.update(test_config)

    db.init_app(app)

    # --- Simple session CSRF protection for all POST forms ---
    @app.before_request
    def csrf_protect():
        if request.method == "POST":
            token = session.get("csrf_token")
            sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
            if not token or not sent or not secrets.compare_digest(token, sent):
                abort(400, "Invalid or missing CSRF token. Go back and try again.")

    @app.context_processor
    def inject_csrf():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_urlsafe(32)
        return {"csrf_token": session["csrf_token"]}

    from .routes import bp

    app.register_blueprint(bp)

    with app.app_context():
        # Idempotent: safe on every cold start; creates tables if missing,
        # no-op if they already exist.
        try:
            db.create_all()
        except Exception as exc:
            raise RuntimeError(
                "Could not connect to PostgreSQL. Check DATABASE_URL "
                "(locally in .env, on Vercel in Environment Variables): "
                "host, database name, username/password, and that the "
                f"database server is reachable.\n{SETUP_HINT}\n"
                f"Original error: {exc}"
            ) from exc
    return app
