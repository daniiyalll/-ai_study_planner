"""Schedule allocation: turn availability windows into study blocks.

Pure functions (dicts in, dicts out) so they are easy to unit-test.
Blocks are at most 90 minutes, with a 15-minute break between blocks when
the window allows. Subjects are chosen by priority divided by minutes
already allocated, so high-priority subjects get more (and earlier) time
without starving the rest.
"""
from datetime import datetime, time, timedelta

MAX_BLOCK = 90
BREAK = 15
MIN_BLOCK = 30


def _to_minutes(t):
    return t.hour * 60 + t.minute


def _to_time(minutes):
    minutes = max(0, min(23 * 60 + 59, int(minutes)))
    return time(minutes // 60, minutes % 60)


def subtract_busy(start_min, end_min, busy):
    """Return free [start, end) intervals after removing busy intervals."""
    free = [(start_min, end_min)]
    for b_start, b_end in busy:
        new_free = []
        for f_start, f_end in free:
            if b_end <= f_start or b_start >= f_end:
                new_free.append((f_start, f_end))
                continue
            if b_start > f_start:
                new_free.append((f_start, b_start))
            if b_end < f_end:
                new_free.append((b_end, f_end))
        free = new_free
    return [(s, e) for s, e in free if e - s >= MIN_BLOCK]


def allocate(subjects, slots, busy=None, now=None):
    """Allocate study blocks.

    subjects: [{'id': int, 'name': str, 'priority': float}, ...]
    slots:    [{'date': date, 'start': time, 'end': time}, ...]
    busy:     [{'date': date, 'start': time, 'end': time}, ...] preserved
              sessions that must not be overlapped.
    Returns [{'date', 'start', 'end', 'kind', 'subject_id'}, ...] sorted.
    """
    if not subjects or not slots:
        return []
    busy = busy or []
    allocated = {s["id"]: 0 for s in subjects}
    results = []

    for slot in sorted(slots, key=lambda s: (s["date"], s["start"])):
        start_min, end_min = _to_minutes(slot["start"]), _to_minutes(slot["end"])
        if now is not None and slot["date"] == now.date():
            # Don't schedule in the past today; round up to the next quarter hour.
            now_min = now.hour * 60 + now.minute
            start_min = max(start_min, ((now_min // 15) + 1) * 15)
        if slot["date"] < (now.date() if now else slot["date"]):
            continue
        day_busy = [
            (_to_minutes(b["start"]), _to_minutes(b["end"]))
            for b in busy if b["date"] == slot["date"]
        ]
        for free_start, free_end in subtract_busy(start_min, end_min, day_busy):
            cursor = free_start
            while free_end - cursor >= MIN_BLOCK:
                remaining = free_end - cursor
                block = min(MAX_BLOCK, remaining)
                # Avoid leaving a useless sliver after this block.
                if 0 < remaining - block < MIN_BLOCK:
                    block = remaining if remaining <= MAX_BLOCK + BREAK else MAX_BLOCK
                subject = max(
                    subjects,
                    key=lambda s: (s["priority"] / (allocated[s["id"]] + 60), s["priority"]),
                )
                results.append({
                    "date": slot["date"], "start": _to_time(cursor),
                    "end": _to_time(cursor + block), "kind": "study",
                    "subject_id": subject["id"],
                })
                allocated[subject["id"]] += block
                cursor += block
                # Break between blocks if another real block still fits.
                if free_end - cursor >= BREAK + MIN_BLOCK:
                    results.append({
                        "date": slot["date"], "start": _to_time(cursor),
                        "end": _to_time(cursor + BREAK), "kind": "break",
                        "subject_id": None,
                    })
                    cursor += BREAK
                elif 0 < free_end - cursor < MIN_BLOCK:
                    break
    return sorted(results, key=lambda r: (r["date"], r["start"]))


def slots_for_next_days(availability_rows, start_date, days=7):
    """Expand weekly availability rows into concrete dated slots."""
    slots = []
    for offset in range(days):
        day = start_date + timedelta(days=offset)
        for row in availability_rows:
            if row.weekday == day.weekday():
                slots.append({"date": day, "start": row.start_time, "end": row.end_time})
    return slots


def find_replacement_slot(duration_minutes, availability_rows, existing_sessions,
                          start_date, days=14, now=None):
    """First free gap (after today) that fits a replacement session.

    existing_sessions: objects/dicts with date/start/end. Returns
    (date, start_time, end_time) or None.
    """
    duration = max(MIN_BLOCK, min(MAX_BLOCK, int(duration_minutes or 60)))
    slots = slots_for_next_days(availability_rows, start_date + timedelta(days=1), days=days)
    busy = []
    for s in existing_sessions:
        if isinstance(s, dict):
            busy.append({"date": s["date"], "start": s["start"], "end": s["end"]})
        else:
            busy.append({"date": s.session_date, "start": s.start_time, "end": s.end_time})
    for slot in sorted(slots, key=lambda s: (s["date"], s["start"])):
        day_busy = [
            (_to_minutes(b["start"]), _to_minutes(b["end"]))
            for b in busy if b["date"] == slot["date"]
        ]
        for free_start, free_end in subtract_busy(
                _to_minutes(slot["start"]), _to_minutes(slot["end"]), day_busy):
            if free_end - free_start >= duration:
                return slot["date"], _to_time(free_start), _to_time(free_start + duration)
    return None
