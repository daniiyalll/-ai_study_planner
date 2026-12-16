import os
import re
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app import create_app  # noqa: E402
from app.models import db  # noqa: E402


@pytest.fixture()
def app(tmp_path):
    # Test-only isolated database so tests need no live PostgreSQL server.
    # This is NOT an app fallback: running the app requires PostgreSQL.
    application = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-secret",
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path}/test.db",
        "UPLOAD_FOLDER": str(tmp_path / "uploads"),
    })
    os.makedirs(application.config["UPLOAD_FOLDER"], exist_ok=True)
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def csrf(client, path="/login"):
    html = client.get(path).get_data(as_text=True)
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match, f"no CSRF token on {path}"
    return match.group(1)


def register(client, email="student@example.com"):
    return client.post("/register", data={
        "csrf_token": csrf(client, "/register"), "name": "Test Student",
        "email": email, "password": "secret123",
    }, follow_redirects=True)
