from datetime import date, time

from app.services.scheduling import allocate, find_replacement_slot

MONDAY = date(2026, 12, 21)  # a Monday
SUBJECTS = [
    {"id": 1, "name": "AI", "priority": 90},
    {"id": 2, "name": "Databases", "priority": 40},
]


def minutes(block):
    return (block["end"].hour * 60 + block["end"].minute) - \
           (block["start"].hour * 60 + block["start"].minute)


def test_blocks_capped_at_90_with_breaks():
    slots = [{"date": MONDAY, "start": time(17, 0), "end": time(20, 0)}]
    result = allocate(SUBJECTS, slots)
    study = [r for r in result if r["kind"] == "study"]
    breaks = [r for r in result if r["kind"] == "break"]
    assert study and all(minutes(b) <= 90 for b in study)
    assert breaks, "a 3-hour window should contain a break"
    # No overlaps and everything inside the window.
    ordered = sorted(result, key=lambda r: r["start"])
    for prev, nxt in zip(ordered, ordered[1:]):
        assert prev["end"] <= nxt["start"]
    assert ordered[0]["start"] >= time(17, 0)
    assert ordered[-1]["end"] <= time(20, 0)


def test_high_priority_gets_first_and_more_time():
    slots = [{"date": MONDAY, "start": time(17, 0), "end": time(20, 0)},
             {"date": date(2026, 12, 22), "start": time(17, 0), "end": time(20, 0)}]
    result = allocate(SUBJECTS, slots)
    study = [r for r in result if r["kind"] == "study"]
    assert study[0]["subject_id"] == 1
    ai_minutes = sum(minutes(b) for b in study if b["subject_id"] == 1)
    db_minutes = sum(minutes(b) for b in study if b["subject_id"] == 2)
    assert ai_minutes >= db_minutes > 0


def test_busy_sessions_are_not_overlapped():
    slots = [{"date": MONDAY, "start": time(17, 0), "end": time(20, 0)}]
    busy = [{"date": MONDAY, "start": time(17, 0), "end": time(18, 30)}]
    result = allocate(SUBJECTS, slots, busy=busy)
    assert result and all(r["start"] >= time(18, 30) for r in result)


def test_empty_inputs():
    assert allocate([], [{"date": MONDAY, "start": time(9), "end": time(10)}]) == []
    assert allocate(SUBJECTS, []) == []


class FakeAvailability:
    def __init__(self, weekday, start, end):
        self.weekday, self.start_time, self.end_time = weekday, start, end


def test_find_replacement_slot_skips_busy_time():
    availability = [FakeAvailability(1, time(17, 0), time(20, 0))]  # Tuesdays
    existing = [{"date": date(2026, 12, 22), "start": time(17, 0), "end": time(18, 30)}]
    found = find_replacement_slot(60, availability, existing, MONDAY)
    assert found is not None
    rep_date, rep_start, rep_end = found
    assert rep_date == date(2026, 12, 22)
    assert rep_start >= time(18, 30)
    assert (rep_end.hour * 60 + rep_end.minute) - (rep_start.hour * 60 + rep_start.minute) == 60
