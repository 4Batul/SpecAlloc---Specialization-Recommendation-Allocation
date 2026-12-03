import pytest

from specsys import config
from specsys.security import audit, rbac
from specsys.services import allocation_service as al, analytics, recommendations, specializations as sp, students, users
from tests.conftest import make_user, seed_specs

MARKS = {"programming": 85.0, "mathematics": 82.0, "database": 60.0, "networking": 55.0}


def prepare_student(actors, sid, cgpa, marks=MARKS, skills=("Python Programming",), interests=("AI & Machine Learning",)):
    actors.setdefault("STU0001", actors["s1"]); actors.setdefault("STU0002", actors["s2"])
    s = actors.get(sid) or make_user(sid, "student")
    actors[sid] = s
    ok, m = students.update_marks(actors["faculty"], sid, cgpa, marks)
    assert ok, m
    ok, m = students.update_personal(s, sid, f"{sid.lower()}@x.com", "", list(skills), list(interests))
    assert ok, m
    return s


def test_recommendation_flow_and_caching(actors, models_dir):
    s1 = actors["s1"]
    assert recommendations.get_recommendation(s1, "STU0001") is None  # marks missing
    prepare_student(actors, "STU0001", 3.6)
    r = recommendations.get_recommendation(s1, "STU0001")
    assert len(r["recommendations"]) == 3 and r["explanation"]["path_verified"] and r["cluster"]["name"]
    n = len(audit.fetch_logs(action=audit.RECOMMENDATION))
    recommendations.get_recommendation(s1, "STU0001")          # served from the encrypted store
    assert len(audit.fetch_logs(action=audit.RECOMMENDATION)) == n
    # stored payload is encrypted
    import sqlite3
    token = sqlite3.connect(config.db_path()).execute(
        "SELECT payload_enc FROM recommendations WHERE student_id='STU0001'").fetchone()[0]
    assert token.startswith("gAAAA") and "Artificial" not in token
    with pytest.raises(rbac.PermissionDenied):
        recommendations.get_recommendation(s1, "STU0002")
    assert recommendations.get_recommendation(actors["faculty"], "STU0001")


def test_marks_validation(actors):
    ok, msgs = students.update_marks(actors["faculty"], "STU0001", 4.5, {**MARKS, "database": 120})
    assert not ok and len(msgs) == 2


def test_preference_rules(actors):
    ids = seed_specs(actors["admin"])
    s1 = actors["s1"]
    ok, m = students.set_preferences(s1, "STU0001", [ids["Artificial Intelligence"]])
    assert not ok and "marks" in m[0].lower()
    prepare_student(actors, "STU0001", 3.5)
    assert not students.set_preferences(s1, "STU0001", [])[0]
    assert not students.set_preferences(s1, "STU0001", [ids["Software Engineering"]] * 2)[0]
    assert not students.set_preferences(s1, "STU0001", [999])[0]
    assert students.set_preferences(s1, "STU0001", list(ids.values()))[0]
    assert students.get_preferences(s1, "STU0001") == list(ids.values())
    sp.set_preferences_open(actors["admin"], False)
    ok, m = students.set_preferences(s1, "STU0001", [ids["Software Engineering"]])
    assert not ok and "closed" in m[0]


def test_full_allocation_cycle(actors):
    admin, fac = actors["admin"], actors["faculty"]
    ids = seed_specs(admin, seats=(1, 2))
    ai, se = ids["Artificial Intelligence"], ids["Software Engineering"]
    actors["STU0001"], actors["STU0002"] = actors["s1"], actors["s2"]
    prepare_student(actors, "STU0001", 3.9)
    prepare_student(actors, "STU0002", 3.4)
    s3 = prepare_student(actors, "STU0003", 3.0)
    for s, sid, prefs in ((actors["s1"], "STU0001", [ai, se]), (actors["s2"], "STU0002", [ai, se]), (s3, "STU0003", [ai, se])):
        assert students.set_preferences(s, sid, prefs)[0]

    summary = al.run_allocation(admin)
    assert summary["students"] == 3 and summary["allocated"] == 3
    df = al.allocations_dataframe(fac).set_index("student_id")
    assert df.loc["STU0001", "specialization"] == "Artificial Intelligence"
    assert df.loc["STU0002", "specialization"] == "Software Engineering" and df.loc["STU0002", "pref_rank"] == 2
    seats = sp.seat_summary().set_index("name")
    assert (seats["remaining"] >= 0).all()

    assert al.get_my_allocation(actors["s1"], "STU0001") == {"published": False}   # not published yet
    al.set_final(admin, True)
    mine = al.get_my_allocation(actors["s1"], "STU0001")
    assert mine["published"] and mine["specialization"] == "Artificial Intelligence"
    with pytest.raises(rbac.PermissionDenied):
        al.get_my_allocation(actors["s1"], "STU0002")
    with pytest.raises(ValueError):
        al.run_allocation(admin)                                                   # finalized
    assert not students.set_preferences(actors["s1"], "STU0001", [se])[0]

    # manual change is validated and logged with old/new values
    assert not al.change_allocation(admin, "STU0002", ai, "no seat free")[0]
    assert not al.change_allocation(admin, "STU0002", se, "x")[0]                  # reason too short
    ok, _ = al.change_allocation(admin, "STU0003", None, "withdrawn by student")
    assert ok
    log = audit.fetch_logs(action=audit.ALLOCATION_CHANGE).iloc[0]
    assert "->" in log.details and "Unallocated" in log.details and log.user_id == "ADMIN1"
    acts = set(audit.fetch_logs()["action"])
    assert {audit.ALLOCATION_RUN, audit.ALLOCATION_FINAL, audit.PREFERENCES_UPDATE, audit.MARKS_UPDATE} <= acts

    # merit values are encrypted in the database file
    assert b"3.9" not in open(config.db_path(), "rb").read()

    # analytics work for faculty/admin and give consistent numbers
    k = analytics.kpis(fac)
    assert k["students_registered"] == 3 and k["allocated"] == 2 and k["unallocated"] == 1 and k["final"]
    d = analytics.demand_vs_seats(admin)
    assert int(d["allocated"].sum()) == 2
    assert analytics.preference_agreement(admin)["students"] == 3
    assert not analytics.cluster_summary(admin).empty


def test_cannot_finalize_before_running(actors):
    with pytest.raises(ValueError):
        al.set_final(actors["admin"], True)


def test_specialization_management_logged(actors):
    admin = actors["admin"]
    ids = seed_specs(admin)
    ok, _ = sp.update_specialization(admin, ids["Software Engineering"], "SE", 10, 2.2, "programming", 45, True)
    assert ok
    log = audit.fetch_logs(action=audit.SPEC_UPDATE).iloc[0]
    assert "seats: 2 -> 10" in log.details
    assert not sp.create_specialization(admin, "Software Engineering", "", 5, 2, "programming", 0)[0]
    assert not sp.create_specialization(admin, "Bad", "", -3, 2, "programming", 0)[0]


def test_user_administration(actors):
    admin = actors["admin"]
    assert users.create_staff(admin, "FAC9", "New Faculty", "faculty", "Faculty9Pass")[0]
    assert not users.create_staff(admin, "FAC9", "Dup", "faculty", "Faculty9Pass")[0]
    assert not users.create_staff(admin, "STUX", "Bad Role", "student", "Faculty9Pass")[0]
    assert not users.set_active(admin, "ADMIN1", False)[0]          # cannot disable yourself
    df = users.list_users(admin)
    assert "password_hash" not in df.columns


def test_audit_viewer_counts_and_filters(actors):
    from specsys.security import auth
    from tests.conftest import PW
    auth.authenticate("STU0001", PW)
    auth.authenticate("STU0001", "Wrong1234")
    admin = actors["admin"]
    assert users.count_audit_entries(admin) == 2
    assert len(users.view_audit_log(admin)) == 2
    assert len(users.view_audit_log(admin, date_from=None, date_to=None)) == 2
    from datetime import datetime, timezone
    today = datetime.now(timezone.utc).date().isoformat()
    assert len(users.view_audit_log(admin, date_from=today, date_to=today)) == 2
    assert len(users.view_audit_log(admin, date_from="2000-01-01", date_to="2000-01-02")) == 0
    with pytest.raises(rbac.PermissionDenied):
        users.count_audit_entries(actors["faculty"])
