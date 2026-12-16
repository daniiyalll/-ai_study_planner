from conftest import csrf, register

from app.models import StudySession, Subject, User, db


def test_register_login_logout(client):
    response = register(client)
    assert b"Dashboard" in response.data
    response = client.post("/logout", data={"csrf_token": csrf(client, "/dashboard")},
                           follow_redirects=True)
    assert b"Log in" in response.data
    response = client.post("/login", data={
        "csrf_token": csrf(client, "/login"), "email": "student@example.com",
        "password": "secret123"}, follow_redirects=True)
    assert b"Dashboard" in response.data


def test_wrong_password_rejected(client):
    register(client)
    client.post("/logout", data={"csrf_token": csrf(client, "/dashboard")})
    response = client.post("/login", data={
        "csrf_token": csrf(client, "/login"), "email": "student@example.com",
        "password": "wrong-password"}, follow_redirects=True)
    assert b"Invalid email or password" in response.data


def test_protected_pages_redirect_to_login(client):
    response = client.get("/dashboard")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_subject_crud_and_priority(client, app):
    register(client)
    response = client.post("/subjects/new", data={
        "csrf_token": csrf(client, "/subjects/new"), "name": "Artificial Intelligence",
        "difficulty": "High", "preparation": "40", "target_hours": "20",
    }, follow_redirects=True)
    assert b"Artificial Intelligence" in response.data
    assert b"High" in response.data  # priority label
    with app.app_context():
        subject = Subject.query.filter_by(name="Artificial Intelligence").one()
        assert subject.preparation == 40


def test_seed_and_schedule_generation(client, app):
    register(client)
    response = client.post("/seed", data={"csrf_token": csrf(client, "/dashboard")},
                           follow_redirects=True)
    assert b"Demo data loaded" in response.data
    with app.app_context():
        assert Subject.query.count() == 4
        assert StudySession.query.filter_by(kind="study").count() > 0
    # Seeding again must not duplicate subjects.
    client.post("/seed", data={"csrf_token": csrf(client, "/dashboard")},
                follow_redirects=True)
    with app.app_context():
        assert Subject.query.count() == 4


def test_completing_session_raises_preparation(client, app):
    register(client)
    client.post("/seed", data={"csrf_token": csrf(client, "/dashboard")})
    with app.app_context():
        study_session = StudySession.query.filter_by(kind="study").first()
        subject = db.session.get(Subject, study_session.subject_id)
        before, session_id = subject.preparation, study_session.id
    client.post(f"/sessions/{session_id}/status", data={
        "csrf_token": csrf(client, "/schedule"), "status": "Completed"},
        follow_redirects=True)
    with app.app_context():
        subject = Subject.query.filter(Subject.preparation > before).first()
        assert subject is not None
        assert subject.preparation <= 100


def test_missed_session_creates_replacement_once(client, app):
    register(client)
    client.post("/seed", data={"csrf_token": csrf(client, "/dashboard")})
    with app.app_context():
        session_id = StudySession.query.filter_by(kind="study").first().id
    for _ in range(2):  # marking missed twice must not duplicate replacements
        client.post(f"/sessions/{session_id}/status", data={
            "csrf_token": csrf(client, "/schedule"), "status": "Missed"},
            follow_redirects=True)
    with app.app_context():
        replacements = StudySession.query.filter(
            StudySession.note == f"Replacement for session {session_id}").count()
        assert replacements == 1


def test_assistant_general_mode_without_llm(client, monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    register(client)
    response = client.post("/assistant", data={
        "csrf_token": csrf(client, "/assistant"),
        "question": "How should I plan my revision?", "mode": "general",
    })
    assert b"local study coach" in response.data.lower()


def test_password_is_hashed(client, app):
    register(client)
    with app.app_context():
        user = User.query.filter_by(email="student@example.com").one()
        assert "secret123" not in user.password_hash
