import pytest

from specsys.allocation import engine

SPECS = {
    1: {"name": "AI", "seats": 2, "min_cgpa": 3.0, "key_subject": "mathematics", "min_key_marks": 60},
    2: {"name": "SE", "seats": 1, "min_cgpa": 2.0, "key_subject": "programming", "min_key_marks": 0},
}


def st(sid, cgpa, math=70, prog=70, t="2026-01-01T10:00:00"):
    return {"student_id": sid, "cgpa": cgpa,
            "marks": {"mathematics": math, "programming": prog, "database": 60, "networking": 60},
            "submitted_at": t}


def by_id(res):
    return {r["student_id"]: r for r in res}


def test_merit_order_gets_first_choice():
    res = by_id(engine.allocate([st("A", 3.9), st("B", 3.5), st("C", 3.1)], SPECS,
                                {"A": [1], "B": [1], "C": [1, 2]}))
    assert res["A"]["spec_id"] == 1 and res["B"]["spec_id"] == 1
    assert res["C"]["spec_id"] == 2 and res["C"]["pref_rank"] == 2  # AI full, falls to 2nd choice


def test_seats_never_exceeded():
    students = [st(f"S{i}", 4.0 - i * 0.05) for i in range(10)]
    prefs = {s["student_id"]: [1, 2] for s in students}
    res = engine.allocate(students, SPECS, prefs)
    for sid, spec in SPECS.items():
        assert sum(r["spec_id"] == sid for r in res) <= spec["seats"]
    assert len(res) == 10  # every student has a result


def test_ineligible_not_allocated():
    res = by_id(engine.allocate([st("A", 2.5), st("B", 3.5, math=40)], SPECS, {"A": [1], "B": [1]}))
    assert res["A"]["status"] == "Unallocated" and "CGPA" in res["A"]["remarks"]
    assert res["B"]["status"] == "Unallocated" and "marks below" in res["B"]["remarks"]


def test_no_preferences_unallocated():
    res = by_id(engine.allocate([st("A", 3.9)], SPECS, {}))
    assert res["A"]["status"] == "Unallocated" and "No preferences" in res["A"]["remarks"]


def test_tie_broken_by_key_subject_then_time():
    res = by_id(engine.allocate([st("A", 3.5, prog=60), st("B", 3.5, prog=90)], SPECS, {"A": [2], "B": [2]}))
    assert res["B"]["status"] == "Allocated" and res["A"]["status"] == "Unallocated"
    res = by_id(engine.allocate([st("A", 3.5, t="2026-01-01T12:00"), st("B", 3.5, t="2026-01-01T09:00")],
                                SPECS, {"A": [2], "B": [2]}))
    assert res["B"]["status"] == "Allocated"


def test_deterministic():
    students = [st(f"S{i}", 3.0 + (i % 5) * 0.2) for i in range(20)]
    prefs = {s["student_id"]: [1, 2] for s in students}
    assert engine.allocate(students, SPECS, prefs) == engine.allocate(list(reversed(students)), SPECS, prefs)
