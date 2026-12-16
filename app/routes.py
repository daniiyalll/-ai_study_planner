import os
import uuid
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from functools import wraps

from flask import (Blueprint, abort, current_app, flash, jsonify, redirect,
                   render_template, request, session, url_for)
from werkzeug.utils import secure_filename

from .models import (Assignment, Availability, DocumentChunk, Exam,
                     ProgressLog, StudySession, Subject, UploadedDocument,
                     User, db)
from .services import llm, rag
from .services.priority import subject_priority
from .services.scheduling import allocate, find_replacement_slot, slots_for_next_days

bp = Blueprint("main", __name__)
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


# ---------------------------------------------------------------- helpers
def current_user():
    uid = session.get("user_id")
    return db.session.get(User, uid) if uid else None


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user():
            flash("Please log in first.", "warning")
            return redirect(url_for("main.login"))
        return view(*args, **kwargs)
    return wrapped


@bp.app_context_processor
def inject_user():
    return {"current_user": current_user(), "weekdays": WEEKDAYS}


def parse_date(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def parse_time(value):
    try:
        return datetime.strptime(value, "%H:%M").time()
    except (TypeError, ValueError):
        return None


def own_or_404(model, item_id, user):
    item = db.session.get(model, item_id)
    if item is None or item.user_id != user.id:
        abort(404)
    return item


def subject_rows(user):
    rows = []
    for subject in Subject.query.filter_by(user_id=user.id).order_by(Subject.name).all():
        score, label, days = subject_priority(subject)
        rows.append({"subject": subject, "score": score, "label": label, "days": days})
    return sorted(rows, key=lambda r: r["score"], reverse=True)


def generate_schedule(user, days=7):
    """Replace future Scheduled sessions with a fresh priority-based plan.

    Completed/Missed history is preserved and never overlapped.
    Returns the number of study blocks created.
    """
    today = date.today()
    StudySession.query.filter(
        StudySession.user_id == user.id,
        StudySession.status == "Scheduled",
        StudySession.session_date >= today,
    ).delete(synchronize_session=False)

    rows = subject_rows(user)
    availability = Availability.query.filter_by(user_id=user.id).all()
    if not rows or not availability:
        db.session.commit()
        return 0
    preserved = StudySession.query.filter(
        StudySession.user_id == user.id,
        StudySession.session_date >= today,
        StudySession.status != "Scheduled",
    ).all()
    busy = [{"date": s.session_date, "start": s.start_time, "end": s.end_time}
            for s in preserved]
    planned = allocate(
        [{"id": r["subject"].id, "name": r["subject"].name, "priority": r["score"]}
         for r in rows],
        slots_for_next_days(availability, today, days=days),
        busy=busy, now=datetime.now(),
    )
    for item in planned:
        db.session.add(StudySession(
            user_id=user.id, subject_id=item["subject_id"],
            session_date=item["date"], start_time=item["start"],
            end_time=item["end"], kind=item["kind"], status="Scheduled",
            note="Break" if item["kind"] == "break" else "",
        ))
    db.session.commit()
    return sum(1 for p in planned if p["kind"] == "study")


# ------------------------------------------------------------------- auth
@bp.route("/")
def index():
    return redirect(url_for("main.dashboard" if current_user() else "main.login"))


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or "@" not in email or len(password) < 6:
            flash("Enter your name, a valid email, and a password of at least 6 characters.", "danger")
        elif User.query.filter_by(email=email).first():
            flash("An account with that email already exists. Try logging in.", "warning")
        else:
            user = User(name=name, email=email)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            session["user_id"] = user.id
            flash(f"Welcome, {name}! Add subjects and availability, or load the demo data from the dashboard.", "success")
            return redirect(url_for("main.dashboard"))
    return render_template("auth.html", mode="register")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(request.form.get("password", "")):
            session["user_id"] = user.id
            flash(f"Welcome back, {user.name}!", "success")
            return redirect(url_for("main.dashboard"))
        flash("Invalid email or password.", "danger")
    return render_template("auth.html", mode="login")


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    session.pop("user_id", None)
    flash("You have been logged out.", "info")
    return redirect(url_for("main.login"))


@bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user = current_user()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if name:
            user.name = name
            db.session.commit()
            flash("Profile updated.", "success")
        else:
            flash("Name cannot be empty.", "danger")
    return render_template("profile.html", user=user)


# -------------------------------------------------------------- dashboard
@bp.route("/dashboard")
@login_required
def dashboard():
    user = current_user()
    today = date.today()
    rows = subject_rows(user)
    upcoming_exams = (Exam.query.filter(Exam.user_id == user.id, Exam.exam_date >= today)
                      .order_by(Exam.exam_date).limit(5).all())
    upcoming_assignments = (Assignment.query.filter(
        Assignment.user_id == user.id, Assignment.due_date >= today,
        Assignment.status != "Completed").order_by(Assignment.due_date).limit(5).all())
    todays_sessions = (StudySession.query.filter_by(user_id=user.id, session_date=today)
                       .order_by(StudySession.start_time).all())
    upcoming_sessions = (StudySession.query.filter(
        StudySession.user_id == user.id, StudySession.session_date > today,
        StudySession.status == "Scheduled")
        .order_by(StudySession.session_date, StudySession.start_time).limit(8).all())
    completed = StudySession.query.filter_by(
        user_id=user.id, kind="study", status="Completed").count()
    missed = StudySession.query.filter_by(
        user_id=user.id, kind="study", status="Missed").count()
    stats = {
        "subjects": len(rows), "exams": len(upcoming_exams),
        "assignments": len(upcoming_assignments),
        "completed": completed, "missed": missed,
        "avg_preparation": round(sum(r["subject"].preparation for r in rows) / len(rows), 1) if rows else 0,
    }
    chart = {"labels": [r["subject"].name for r in rows],
             "preparation": [r["subject"].preparation for r in rows],
             "priority": [r["score"] for r in rows]}
    return render_template(
        "dashboard.html", rows=rows, stats=stats, chart=chart, today=today,
        upcoming_exams=upcoming_exams, upcoming_assignments=upcoming_assignments,
        todays_sessions=todays_sessions, upcoming_sessions=upcoming_sessions)


@bp.route("/seed", methods=["POST"])
@login_required
def seed_demo():
    user = current_user()
    if Subject.query.filter_by(user_id=user.id, name="Artificial Intelligence").first():
        flash("Demo data is already loaded for your account.", "info")
        return redirect(url_for("main.dashboard"))
    today = date.today()
    subjects = {}
    for name, difficulty, prep, hours in [
        ("Artificial Intelligence", "High", 40, 20),
        ("Database Systems", "Medium", 65, 14),
        ("Web Technologies", "High", 50, 16),
        ("Mathematics", "Medium", 40, 12),
    ]:
        subject = Subject(user_id=user.id, name=name, difficulty=difficulty,
                          preparation=prep, target_hours=hours)
        db.session.add(subject)
        subjects[name] = subject
    db.session.flush()
    db.session.add_all([
        Exam(user_id=user.id, subject_id=subjects["Artificial Intelligence"].id,
             title="AI Midterm", exam_date=today + timedelta(days=14)),
        Exam(user_id=user.id, subject_id=subjects["Database Systems"].id,
             title="Database Final", exam_date=today + timedelta(days=21)),
        Assignment(user_id=user.id, subject_id=subjects["Web Technologies"].id,
                   title="Build a Flask web app", due_date=today + timedelta(days=5)),
        Assignment(user_id=user.id, subject_id=subjects["Mathematics"].id,
                   title="Problem set 4", due_date=today + timedelta(days=9)),
    ])
    for weekday in range(5):  # Mon-Fri 5-8 PM
        db.session.add(Availability(user_id=user.id, weekday=weekday,
                                    start_time=time(17, 0), end_time=time(20, 0)))
    db.session.add(Availability(user_id=user.id, weekday=5,
                                start_time=time(10, 0), end_time=time(13, 0)))
    db.session.commit()
    count = generate_schedule(user)
    flash(f"Demo data loaded and {count} study sessions scheduled for the next 7 days.", "success")
    return redirect(url_for("main.dashboard"))


# --------------------------------------------------------------- subjects
def _subject_form(user, subject=None):
    name = request.form.get("name", "").strip()
    difficulty = request.form.get("difficulty", "Medium")
    try:
        preparation = float(request.form.get("preparation", 0))
        target_hours = float(request.form.get("target_hours", 10) or 10)
    except ValueError:
        return None, "Preparation and target hours must be numbers."
    if not name:
        return None, "Subject name is required."
    if difficulty not in ("Low", "Medium", "High"):
        return None, "Difficulty must be Low, Medium, or High."
    if not 0 <= preparation <= 100:
        return None, "Preparation must be between 0 and 100."
    if target_hours <= 0:
        return None, "Target hours must be positive."
    subject = subject or Subject(user_id=user.id)
    subject.name, subject.difficulty = name, difficulty
    subject.preparation, subject.target_hours = preparation, target_hours
    return subject, None


@bp.route("/subjects")
@login_required
def subjects():
    return render_template("subjects.html", rows=subject_rows(current_user()))


@bp.route("/subjects/new", methods=["GET", "POST"])
@login_required
def subject_new():
    if request.method == "POST":
        subject, error = _subject_form(current_user())
        if error:
            flash(error, "danger")
        else:
            db.session.add(subject)
            db.session.commit()
            flash("Subject added.", "success")
            return redirect(url_for("main.subjects"))
    return render_template("subject_form.html", subject=None)


@bp.route("/subjects/<int:subject_id>/edit", methods=["GET", "POST"])
@login_required
def subject_edit(subject_id):
    subject = own_or_404(Subject, subject_id, current_user())
    if request.method == "POST":
        _, error = _subject_form(current_user(), subject)
        if error:
            flash(error, "danger")
        else:
            db.session.commit()
            flash("Subject updated.", "success")
            return redirect(url_for("main.subjects"))
    return render_template("subject_form.html", subject=subject)


@bp.route("/subjects/<int:subject_id>/delete", methods=["POST"])
@login_required
def subject_delete(subject_id):
    subject = own_or_404(Subject, subject_id, current_user())
    db.session.delete(subject)
    db.session.commit()
    flash("Subject deleted (with its exams, assignments, and sessions).", "info")
    return redirect(url_for("main.subjects"))


# ------------------------------------------------- exams & assignments
@bp.route("/exams")
@login_required
def exams():
    user = current_user()
    return render_template("exams.html", today=date.today(),
                           exams=Exam.query.filter_by(user_id=user.id)
                           .order_by(Exam.exam_date).all(),
                           subjects=Subject.query.filter_by(user_id=user.id).all())


@bp.route("/exams/new", methods=["POST"])
@login_required
def exam_new():
    user = current_user()
    subject = own_or_404(Subject, request.form.get("subject_id", type=int) or 0, user)
    exam_date = parse_date(request.form.get("exam_date"))
    title = request.form.get("title", "").strip()
    if not title or not exam_date:
        flash("Exam title and a valid date are required.", "danger")
    else:
        db.session.add(Exam(user_id=user.id, subject_id=subject.id, title=title,
                            exam_date=exam_date, notes=request.form.get("notes", "")))
        db.session.commit()
        flash("Exam added.", "success")
    return redirect(url_for("main.exams"))


@bp.route("/exams/<int:exam_id>/edit", methods=["GET", "POST"])
@login_required
def exam_edit(exam_id):
    user = current_user()
    exam = own_or_404(Exam, exam_id, user)
    if request.method == "POST":
        exam.subject_id = own_or_404(
            Subject, request.form.get("subject_id", type=int) or 0, user).id
        exam.title = request.form.get("title", "").strip() or exam.title
        exam.exam_date = parse_date(request.form.get("exam_date")) or exam.exam_date
        exam.notes = request.form.get("notes", "")
        db.session.commit()
        flash("Exam updated.", "success")
        return redirect(url_for("main.exams"))
    return render_template("exam_form.html", exam=exam,
                           subjects=Subject.query.filter_by(user_id=user.id).all())


@bp.route("/exams/<int:exam_id>/delete", methods=["POST"])
@login_required
def exam_delete(exam_id):
    db.session.delete(own_or_404(Exam, exam_id, current_user()))
    db.session.commit()
    flash("Exam deleted.", "info")
    return redirect(url_for("main.exams"))


@bp.route("/assignments")
@login_required
def assignments():
    user = current_user()
    return render_template("assignments.html", today=date.today(),
                           assignments=Assignment.query.filter_by(user_id=user.id)
                           .order_by(Assignment.due_date).all(),
                           subjects=Subject.query.filter_by(user_id=user.id).all())


@bp.route("/assignments/new", methods=["POST"])
@login_required
def assignment_new():
    user = current_user()
    subject = own_or_404(Subject, request.form.get("subject_id", type=int) or 0, user)
    due_date = parse_date(request.form.get("due_date"))
    title = request.form.get("title", "").strip()
    if not title or not due_date:
        flash("Assignment title and a valid due date are required.", "danger")
    else:
        db.session.add(Assignment(user_id=user.id, subject_id=subject.id, title=title,
                                  due_date=due_date, notes=request.form.get("notes", "")))
        db.session.commit()
        flash("Assignment added.", "success")
    return redirect(url_for("main.assignments"))


@bp.route("/assignments/<int:assignment_id>/edit", methods=["GET", "POST"])
@login_required
def assignment_edit(assignment_id):
    user = current_user()
    assignment = own_or_404(Assignment, assignment_id, user)
    if request.method == "POST":
        assignment.subject_id = own_or_404(
            Subject, request.form.get("subject_id", type=int) or 0, user).id
        assignment.title = request.form.get("title", "").strip() or assignment.title
        assignment.due_date = parse_date(request.form.get("due_date")) or assignment.due_date
        assignment.notes = request.form.get("notes", "")
        db.session.commit()
        flash("Assignment updated.", "success")
        return redirect(url_for("main.assignments"))
    return render_template("assignment_form.html", assignment=assignment,
                           subjects=Subject.query.filter_by(user_id=user.id).all())


@bp.route("/assignments/<int:assignment_id>/toggle", methods=["POST"])
@login_required
def assignment_toggle(assignment_id):
    assignment = own_or_404(Assignment, assignment_id, current_user())
    assignment.status = "Pending" if assignment.status == "Completed" else "Completed"
    db.session.commit()
    flash(f"Assignment marked {assignment.status}.", "success")
    return redirect(url_for("main.assignments"))


@bp.route("/assignments/<int:assignment_id>/delete", methods=["POST"])
@login_required
def assignment_delete(assignment_id):
    db.session.delete(own_or_404(Assignment, assignment_id, current_user()))
    db.session.commit()
    flash("Assignment deleted.", "info")
    return redirect(url_for("main.assignments"))


# ------------------------------------------------------------ availability
@bp.route("/availability")
@login_required
def availability():
    slots = (Availability.query.filter_by(user_id=current_user().id)
             .order_by(Availability.weekday, Availability.start_time).all())
    return render_template("availability.html", slots=slots)


@bp.route("/availability/new", methods=["POST"])
@login_required
def availability_new():
    user = current_user()
    weekday = request.form.get("weekday", type=int)
    start, end = parse_time(request.form.get("start_time")), parse_time(request.form.get("end_time"))
    if weekday is None or not 0 <= weekday <= 6 or not start or not end:
        flash("Pick a weekday and valid start/end times.", "danger")
    elif end <= start:
        flash("End time must be after start time.", "danger")
    else:
        overlaps = Availability.query.filter_by(user_id=user.id, weekday=weekday).filter(
            Availability.start_time < end, Availability.end_time > start).first()
        if overlaps:
            flash(f"That overlaps an existing {WEEKDAYS[weekday]} slot "
                  f"({overlaps.start_time:%H:%M}-{overlaps.end_time:%H:%M}).", "danger")
        else:
            db.session.add(Availability(user_id=user.id, weekday=weekday,
                                        start_time=start, end_time=end))
            db.session.commit()
            flash("Availability slot added.", "success")
    return redirect(url_for("main.availability"))


@bp.route("/availability/<int:slot_id>/delete", methods=["POST"])
@login_required
def availability_delete(slot_id):
    db.session.delete(own_or_404(Availability, slot_id, current_user()))
    db.session.commit()
    flash("Availability slot deleted.", "info")
    return redirect(url_for("main.availability"))


# ------------------------------------------------------ schedule & sessions
@bp.route("/schedule")
@login_required
def schedule():
    user = current_user()
    sessions = (StudySession.query.filter(
        StudySession.user_id == user.id,
        StudySession.session_date >= date.today() - timedelta(days=7))
        .order_by(StudySession.session_date, StudySession.start_time).all())
    grouped = defaultdict(list)
    for s in sessions:
        grouped[s.session_date].append(s)
    return render_template("schedule.html", grouped=dict(sorted(grouped.items())),
                           today=date.today(),
                           has_availability=bool(Availability.query.filter_by(user_id=user.id).first()),
                           has_subjects=bool(Subject.query.filter_by(user_id=user.id).first()))


@bp.route("/schedule/generate", methods=["POST"])
@login_required
def schedule_generate():
    user = current_user()
    if not Subject.query.filter_by(user_id=user.id).first():
        flash("Add at least one subject first.", "warning")
        return redirect(url_for("main.subjects"))
    if not Availability.query.filter_by(user_id=user.id).first():
        flash("Add at least one weekly availability slot first.", "warning")
        return redirect(url_for("main.availability"))
    count = generate_schedule(user)
    flash(f"Schedule generated: {count} study sessions over the next 7 days. "
          "Completed/missed history was kept.", "success")
    return redirect(url_for("main.schedule"))


@bp.route("/sessions/<int:session_id>/status", methods=["POST"])
@login_required
def session_status(session_id):
    user = current_user()
    study_session = own_or_404(StudySession, session_id, user)
    new_status = request.form.get("status")
    if study_session.kind != "study" or new_status not in ("Scheduled", "Completed", "Missed"):
        flash("Invalid session update.", "danger")
        return redirect(url_for("main.schedule"))
    previous = study_session.status
    study_session.status = new_status
    db.session.commit()

    if new_status == "Completed" and previous != "Completed" and study_session.subject:
        subject = study_session.subject
        gain = max(1, round(study_session.duration_minutes / 60 * 4))
        subject.preparation = min(100, subject.preparation + gain)
        db.session.add(ProgressLog(
            user_id=user.id, subject_id=subject.id,
            minutes_studied=study_session.duration_minutes,
            preparation_after=subject.preparation,
            note=f"Completed session on {study_session.session_date}"))
        db.session.commit()
        flash(f"Nice work! {subject.name} preparation is now {subject.preparation:.0f}%.", "success")
    elif new_status == "Missed" and previous != "Missed":
        # Adaptive re-planning: slot a replacement into a future free gap.
        replacement_note = f"Replacement for session {study_session.id}"
        already = StudySession.query.filter_by(user_id=user.id, note=replacement_note).first()
        if already:
            flash("Session marked Missed. A replacement is already in your plan.", "info")
        else:
            availability_rows = Availability.query.filter_by(user_id=user.id).all()
            existing = StudySession.query.filter(
                StudySession.user_id == user.id,
                StudySession.session_date > date.today()).all()
            found = find_replacement_slot(
                study_session.duration_minutes, availability_rows, existing, date.today())
            if found:
                rep_date, rep_start, rep_end = found
                db.session.add(StudySession(
                    user_id=user.id, subject_id=study_session.subject_id,
                    session_date=rep_date, start_time=rep_start, end_time=rep_end,
                    kind="study", status="Scheduled", note=replacement_note))
                db.session.commit()
                name = study_session.subject.name if study_session.subject else "Study"
                flash(f"Session marked Missed. Adaptive re-plan: a replacement {name} "
                      f"session was added on {rep_date} at {rep_start:%H:%M}.", "warning")
            else:
                count = generate_schedule(user)
                flash("Session marked Missed. No free gap was found, so your future "
                      f"plan was regenerated ({count} sessions) to re-allocate the work.", "warning")
    else:
        flash(f"Session marked {new_status}.", "info")
    return redirect(request.referrer or url_for("main.schedule"))


# ---------------------------------------------------------------- progress
@bp.route("/progress")
@login_required
def progress():
    user = current_user()
    today = date.today()
    rows = []
    for row in subject_rows(user):
        subject = row["subject"]
        completed = StudySession.query.filter_by(
            user_id=user.id, subject_id=subject.id, kind="study", status="Completed").all()
        missed = StudySession.query.filter_by(
            user_id=user.id, subject_id=subject.id, kind="study", status="Missed").count()
        rows.append({**row, "completed": len(completed), "missed": missed,
                     "minutes": sum(s.duration_minutes for s in completed)})
    week = []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        sessions = StudySession.query.filter_by(
            user_id=user.id, session_date=day, kind="study", status="Completed").all()
        week.append({"label": day.strftime("%a %d %b"),
                     "minutes": sum(s.duration_minutes for s in sessions)})
    chart = {
        "labels": [r["subject"].name for r in rows],
        "preparation": [r["subject"].preparation for r in rows],
        "completed": [r["completed"] for r in rows],
        "missed": [r["missed"] for r in rows],
        "week_labels": [w["label"] for w in week],
        "week_minutes": [w["minutes"] for w in week],
    }
    logs = (ProgressLog.query.filter_by(user_id=user.id)
            .order_by(ProgressLog.created_at.desc()).limit(10).all())
    return render_template("progress.html", rows=rows, chart=chart, logs=logs,
                           weekly_minutes=sum(w["minutes"] for w in week))


# --------------------------------------------------------------- assistant
@bp.route("/assistant", methods=["GET", "POST"])
@login_required
def assistant():
    user = current_user()
    answer, question, mode_used, sources = None, "", None, []
    if request.method == "POST":
        question = request.form.get("question", "").strip()
        mode = request.form.get("mode", "auto")
        if not question:
            flash("Type a question first.", "warning")
        else:
            chunks = DocumentChunk.query.filter_by(user_id=user.id).all()
            retrieved = rag.retrieve(question, chunks) if chunks else []
            use_pdf = mode == "pdf" or (mode == "auto" and retrieved and retrieved[0]["score"] >= 0.05)
            if mode == "pdf" and not chunks:
                answer = "Upload a lecture PDF first, then ask in PDF mode."
                mode_used = "PDF (no documents yet)"
            elif use_pdf and retrieved:
                sources = retrieved
                if llm.llm_configured():
                    context = "\n\n".join(
                        f"[{h['document_name']}, p. {h['page_number']}] {h['content']}"
                        for h in retrieved)
                    try:
                        answer = llm.ask_llm(question, context=context)
                        mode_used = "PDF + LLM (RAG)"
                    except Exception:
                        answer = rag.extractive_answer(question, retrieved)
                        mode_used = "PDF (local extractive RAG; LLM call failed)"
                else:
                    answer = rag.extractive_answer(question, retrieved)
                    mode_used = "PDF (local extractive RAG)"
            elif use_pdf:
                answer = rag.extractive_answer(question, [])
                mode_used = "PDF (local extractive RAG)"
            else:
                if llm.llm_configured():
                    try:
                        answer = llm.ask_llm(question)
                        mode_used = "General (LLM)"
                    except Exception:
                        answer = llm.local_coach_answer(question)
                        mode_used = "General (local study coach; LLM call failed)"
                else:
                    answer = llm.local_coach_answer(question)
                    mode_used = "General (local study coach — no LLM key configured)"
    documents = (UploadedDocument.query.filter_by(user_id=user.id)
                 .order_by(UploadedDocument.created_at.desc()).all())
    return render_template("assistant.html", documents=documents, answer=answer,
                           question=question, mode_used=mode_used, sources=sources,
                           llm_configured=llm.llm_configured())


@bp.route("/assistant/upload", methods=["POST"])
@login_required
def assistant_upload():
    user = current_user()
    file = request.files.get("pdf")
    if not file or not file.filename:
        flash("Choose a PDF file to upload.", "warning")
        return redirect(url_for("main.assistant"))
    if not file.filename.lower().endswith(".pdf"):
        flash("Only PDF files are supported.", "danger")
        return redirect(url_for("main.assistant"))
    display_name = secure_filename(file.filename)
    user_dir = os.path.join(current_app.config["UPLOAD_FOLDER"], str(user.id))
    os.makedirs(user_dir, exist_ok=True)
    stored_path = os.path.join(user_dir, f"{uuid.uuid4().hex}_{display_name}")
    file.save(stored_path)
    try:
        pages, page_count = rag.extract_pdf_pages(stored_path)
    except Exception:
        pages, page_count = [], 0
    chunks = rag.chunk_pages(pages)
    if not chunks:
        os.remove(stored_path)
        flash("No readable text was found in that PDF (it may be scanned images).", "danger")
        return redirect(url_for("main.assistant"))
    document = UploadedDocument(user_id=user.id, filename=display_name,
                                stored_path=stored_path, page_count=page_count)
    db.session.add(document)
    db.session.flush()
    for index, chunk in enumerate(chunks):
        db.session.add(DocumentChunk(
            document_id=document.id, user_id=user.id, chunk_index=index,
            page_number=chunk["page_number"], content=chunk["content"]))
    db.session.commit()
    flash(f"Uploaded {display_name}: {page_count} pages, {len(chunks)} chunks indexed. "
          "Ask a question in PDF mode.", "success")
    return redirect(url_for("main.assistant"))


@bp.route("/documents/<int:document_id>/delete", methods=["POST"])
@login_required
def document_delete(document_id):
    document = own_or_404(UploadedDocument, document_id, current_user())
    if os.path.exists(document.stored_path):
        os.remove(document.stored_path)
    db.session.delete(document)
    db.session.commit()
    flash("Document and its chunks deleted.", "info")
    return redirect(url_for("main.assistant"))


# --------------------------------------------------------------------- api
@bp.route("/health")
def health():
    return jsonify({"status": "ok", "app": "AI Study Planner"})


@bp.route("/api/stats")
@login_required
def api_stats():
    user = current_user()
    return jsonify({
        "subjects": [
            {"name": r["subject"].name, "difficulty": r["subject"].difficulty,
             "preparation": r["subject"].preparation,
             "priority_score": r["score"], "priority": r["label"]}
            for r in subject_rows(user)
        ],
        "completed_sessions": StudySession.query.filter_by(
            user_id=user.id, kind="study", status="Completed").count(),
        "missed_sessions": StudySession.query.filter_by(
            user_id=user.id, kind="study", status="Missed").count(),
        "documents": UploadedDocument.query.filter_by(user_id=user.id).count(),
    })
