"""Priority engine.

Score (0-100) = difficulty (max 35) + preparation gap (max 45) + deadline
urgency (max 20). With no deadline, urgency contributes a small baseline so
the proposal's sample profile ranks as published:
  Artificial Intelligence  High   40% -> 65 (High)
  Web Technologies         High   50% -> 60.5 (High)
  Database Systems         Medium 65% -> 42 (Medium)
"""
from datetime import date

DIFFICULTY_WEIGHT = {"Low": 1, "Medium": 2, "High": 3}


def urgency_for_days(days):
    """Urgency 0..1 from days until the nearest deadline (None = no deadline)."""
    if days is None:
        return 0.15
    if days < 0:
        return 1.0
    if days <= 1:
        return 1.0
    if days <= 3:
        return 0.85
    if days <= 7:
        return 0.65
    if days <= 14:
        return 0.45
    if days <= 30:
        return 0.25
    return 0.10


def priority_score(difficulty, preparation, days_to_deadline=None):
    weight = DIFFICULTY_WEIGHT.get(str(difficulty).title(), 2)
    prep = max(0.0, min(100.0, float(preparation or 0)))
    score = 35 * (weight / 3) + 45 * ((100 - prep) / 100) + 20 * urgency_for_days(days_to_deadline)
    return round(score, 1)


def priority_label(score):
    if score >= 60:
        return "High"
    if score >= 35:
        return "Medium"
    return "Low"


def nearest_deadline_days(subject, today=None):
    """Days to the subject's nearest future exam / pending assignment."""
    today = today or date.today()
    candidates = []
    for exam in getattr(subject, "exams", []) or []:
        if exam.exam_date and exam.exam_date >= today:
            candidates.append((exam.exam_date - today).days)
    for assignment in getattr(subject, "assignments", []) or []:
        if assignment.due_date and assignment.due_date >= today and assignment.status != "Completed":
            candidates.append((assignment.due_date - today).days)
    return min(candidates) if candidates else None


def subject_priority(subject, today=None):
    """Return (score, label, days_to_deadline) for a Subject model instance."""
    days = nearest_deadline_days(subject, today)
    score = priority_score(subject.difficulty, subject.preparation, days)
    return score, priority_label(score), days
