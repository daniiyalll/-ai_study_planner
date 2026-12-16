import os
import secrets

from flask import Flask, abort, request, session

from .models import db

SETUP_HINT = (
    "AI Study Planner requires PostgreSQL.\n"
    "1. Install PostgreSQL and create a database named ai_study_planner "
    "(see README, 'PostgreSQL setup').\n"
    "2. Copy .env.example to .env and set:\n"
    "   DATABASE_URL=postgresql+psycopg://postgres:yourpassword@localhost:5432/ai_study_planner\n"
    "3. Run: python run.py"
)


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
    app = Flask(__name__, instance_relative_config=True)
    os.makedirs(app.instance_path, exist_ok=True)
    upload_dir = os.path.join(app.instance_path, "uploads")
    os.makedirs(upload_dir, exist_ok=True)

    # Tests inject their own isolated database URI via test_config; the real
    # app always requires PostgreSQL through DATABASE_URL (no fallback).
    if test_config and test_config.get("SQLALCHEMY_DATABASE_URI"):
        database_url = test_config["SQLALCHEMY_DATABASE_URI"]
    else:
        database_url = _postgres_url()

    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-me-in-env"),
        SQLALCHEMY_DATABASE_URI=database_url,
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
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
        try:
            db.create_all()
        except Exception as exc:
            raise RuntimeError(
                "Could not connect to PostgreSQL. Check that PostgreSQL is "
                "running, the ai_study_planner database exists, and the "
                "username/password/port in DATABASE_URL in your .env are "
                f"correct.\n{SETUP_HINT}\nOriginal error: {exc}"
            ) from exc
    return app
