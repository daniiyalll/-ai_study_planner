from app.services.priority import priority_label, priority_score, urgency_for_days


def test_proposal_sample_profile():
    # Sample table from the proposal (no deadlines attached).
    assert priority_label(priority_score("High", 40)) == "High"      # AI
    assert priority_label(priority_score("High", 50)) == "High"      # Web Tech
    assert priority_label(priority_score("Medium", 65)) == "Medium"  # Databases


def test_harder_and_less_prepared_scores_higher():
    assert priority_score("High", 20) > priority_score("Low", 20)
    assert priority_score("Medium", 10) > priority_score("Medium", 90)


def test_deadline_urgency_raises_priority():
    assert priority_score("Medium", 50, days_to_deadline=1) > \
        priority_score("Medium", 50, days_to_deadline=60)
    assert urgency_for_days(0) == 1.0
    assert urgency_for_days(None) < urgency_for_days(2)


def test_preparation_is_clamped():
    assert priority_score("High", 150) == priority_score("High", 100)
    assert 0 <= priority_score("Low", 100, 90) <= 100
