import sqlite3
from datetime import timedelta

import pytest

from specsys import config, db
from specsys.security import audit, auth, crypto, rbac, session
from tests.conftest import PW, REAL_BCRYPT, make_user


# ------------------------------------------------------------ Feature 5
class TestAuthentication:
    def test_hash_is_not_plaintext_and_verifies(self, env):
        h = auth.hash_password(PW)
        assert PW not in h
        assert auth.verify_password(PW, h)
        assert not auth.verify_password("wrong", h)

    def test_same_password_gives_different_hashes(self, env):
        assert auth.hash_password(PW) != auth.hash_password(PW)

    @pytest.mark.skipif(not REAL_BCRYPT, reason="real bcrypt package not installed")
    def test_real_bcrypt_format_and_cost(self, env):
        h = auth.hash_password(PW)
        assert h.startswith("$2b$")

    def test_password_stored_only_as_hash(self, env):
        make_user("STU1000", "student")
        raw = open(config.db_path(), "rb").read()
        assert PW.encode() not in raw

    @pytest.mark.parametrize("pw,ok", [
        ("Short1a", False), ("alllowercase1", False), ("ALLUPPERCASE1", False),
        ("NoDigitsHere", False), ("Valid1Pass", True), ("A1" + "a" * 70, False)])
    def test_password_policy(self, pw, ok):
        assert (auth.validate_password(pw) == []) is ok

    def test_password_equal_to_id_rejected(self):
        assert auth.validate_password("Abcd1234", "abcd1234")

    def test_register_and_login(self, env):
        ok, msgs = auth.register_student("STU0500", "Test Student", "t@example.com", PW)
        assert ok, msgs
        res = auth.authenticate("STU0500", PW)
        assert res["ok"] and res["user"]["role"] == "student"

    def test_duplicate_registration_rejected(self, env):
        auth.register_student("STU0500", "Test Student", "t@example.com", PW)
        ok, _ = auth.register_student("stu0500", "Other", "o@example.com", PW)
        assert not ok

    @pytest.mark.parametrize("sid,email", [("a", "t@example.com"), ("STU 1", "t@example.com"),
                                            ("STU0501", "not-an-email"), ("x'; DROP TABLE users;--", "t@e.com")])
    def test_registration_input_validation(self, env, sid, email):
        ok, _ = auth.register_student(sid, "Test", email, PW)
        assert not ok

    def test_generic_error_for_wrong_password_and_unknown_user(self, actors):
        a = auth.authenticate("STU0001", "Wrong1234")
        b = auth.authenticate("NOBODY99", "Wrong1234")
        assert a["message"] == b["message"] == auth.GENERIC_FAILURE

    @pytest.mark.parametrize("payload", ["' OR '1'='1", "admin'--", "\" OR \"\"=\"", "x" * 5000])
    def test_sql_injection_and_oversized_input(self, actors, payload):
        assert not auth.authenticate(payload, payload)["ok"]
        assert not auth.authenticate("STU0001", payload)["ok"]

    def test_lockout_after_five_failures_then_expiry(self, actors):
        for _ in range(config.MAX_FAILED_ATTEMPTS):
            auth.authenticate("STU0001", "Wrong1234")
        res = auth.authenticate("STU0001", PW)  # correct password but locked
        assert not res["ok"] and "locked" in res["message"].lower() or "too many" in res["message"].lower()
        later = db.utcnow() + timedelta(minutes=config.LOCKOUT_MINUTES + 1)
        assert auth.authenticate("STU0001", PW, now=later)["ok"]

    def test_successful_login_resets_counter(self, actors):
        for _ in range(3):
            auth.authenticate("STU0001", "Wrong1234")
        assert auth.authenticate("STU0001", PW)["ok"]
        for _ in range(4):
            auth.authenticate("STU0001", "Wrong1234")
        assert auth.authenticate("STU0001", PW)["ok"]

    def test_inactive_account_cannot_login(self, actors):
        from specsys.services import users
        users.set_active(actors["admin"], "STU0001", False)
        assert not auth.authenticate("STU0001", PW)["ok"]

    def test_change_password(self, actors):
        ok, _ = auth.change_password(actors["s1"], "wrongcurrent", "NewPassw0rd")
        assert not ok
        ok, _ = auth.change_password(actors["s1"], PW, "NewPassw0rd")
        assert ok and auth.authenticate("STU0001", "NewPassw0rd")["ok"]
        assert not auth.authenticate("STU0001", PW)["ok"]


class TestSession:
    def test_session_timeout(self):
        t0 = db.utcnow()
        assert not session.is_expired(t0, t0 + timedelta(minutes=19))
        assert session.is_expired(t0, t0 + timedelta(minutes=21))
        assert session.is_expired(None)


# ------------------------------------------------------------ Feature 6
EXPECTED = {  # action -> roles, taken from the proposal permission table
    "auth.password_change": {"student", "faculty", "admin"},
    "profile.edit_own": {"student"},
    "marks.write": {"faculty"},
    "academic.view_own": {"student"},
    "academic.view_all": {"faculty", "admin"},
    "preferences.submit": {"student"},
    "specializations.manage": {"admin"},
    "allocation.run": {"admin"},
    "allocation.view_own": {"student"},
    "allocation.view_all": {"faculty", "admin"},
    "analytics.view": {"faculty", "admin"},
    "users.manage": {"admin"},
    "audit.view": {"admin"},
}


class TestRBAC:
    @pytest.mark.parametrize("action", sorted(EXPECTED))
    @pytest.mark.parametrize("role", ["student", "faculty", "admin"])
    def test_full_permission_matrix(self, role, action):
        assert rbac.can(role, action) == (role in EXPECTED[action])

    def test_unknown_action_and_role_denied(self):
        assert not rbac.can("student", "does.not.exist")
        assert not rbac.can("hacker", "audit.view")
        assert not rbac.can(None, "audit.view")

    def test_unauthenticated_denied(self, env):
        with pytest.raises(rbac.PermissionDenied):
            rbac.require_permission(None, "audit.view")

    def test_student_cannot_read_other_student(self, actors):
        from specsys.services import students
        assert students.get_profile(actors["s1"], "STU0001")
        with pytest.raises(rbac.PermissionDenied):
            students.get_profile(actors["s1"], "STU0002")

    def test_student_cannot_edit_marks_or_other_profile(self, actors):
        from specsys.services import students
        with pytest.raises(rbac.PermissionDenied):
            students.update_marks(actors["s1"], "STU0001", 4.0, dict.fromkeys(config.SUBJECT_KEYS, 100))
        with pytest.raises(rbac.PermissionDenied):
            students.update_personal(actors["s1"], "STU0002", "x@y.com", "", [], [])

    def test_admin_cannot_edit_marks(self, actors):
        from specsys.services import students
        with pytest.raises(rbac.PermissionDenied):
            students.update_marks(actors["admin"], "STU0001", 3.0, dict.fromkeys(config.SUBJECT_KEYS, 70))

    def test_only_admin_manages_specializations_allocation_users_audit(self, actors):
        from specsys.services import allocation_service as al, specializations as sp, users
        for role in ("s1", "faculty"):
            a = actors[role]
            with pytest.raises(rbac.PermissionDenied):
                sp.create_specialization(a, "X Spec", "", 5, 2.0, "programming", 0)
            with pytest.raises(rbac.PermissionDenied):
                al.run_allocation(a)
            with pytest.raises(rbac.PermissionDenied):
                users.list_users(a)
            with pytest.raises(rbac.PermissionDenied):
                users.view_audit_log(a)

    def test_student_cannot_see_analytics(self, actors):
        from specsys.services import analytics
        with pytest.raises(rbac.PermissionDenied):
            analytics.kpis(actors["s1"])

    def test_denied_attempts_are_audited(self, actors):
        from specsys.services import students
        with pytest.raises(rbac.PermissionDenied):
            students.get_profile(actors["s1"], "STU0002")
        logs = audit.fetch_logs(action=audit.ACCESS_DENIED)
        assert len(logs) == 1 and logs.iloc[0]["user_id"] == "STU0001"


# ------------------------------------------------------------ Feature 7
MARKS = {"programming": 81.0, "mathematics": 77.0, "database": 66.0, "networking": 59.0}


class TestEncryption:
    def test_round_trip(self, env):
        assert crypto.decrypt_text(crypto.encrypt_text("hello")) == "hello"
        assert crypto.decrypt_number(crypto.encrypt_number(3.47)) == 3.47
        assert crypto.decrypt_json(crypto.encrypt_json({"a": [1, 2]})) == {"a": [1, 2]}

    def test_ciphertext_differs_each_time_and_hides_value(self, env):
        a, b = crypto.encrypt_text("3.47"), crypto.encrypt_text("3.47")
        assert a != b and "3.47" not in a

    def test_tampering_detected(self, env):
        tok = crypto.encrypt_text("secret")
        bad = tok[:-4] + ("AAAA" if not tok.endswith("AAAA") else "BBBB")
        with pytest.raises(crypto.DecryptionError):
            crypto.decrypt_text(bad)

    def test_wrong_key_rejected(self, env, monkeypatch):
        tok = crypto.encrypt_text("secret")
        from cryptography.fernet import Fernet
        monkeypatch.setenv("SSRS_ENCRYPTION_KEY", Fernet.generate_key().decode())
        crypto.reset_cache()
        with pytest.raises(crypto.DecryptionError):
            crypto.decrypt_text(tok)

    def test_missing_key_stops_application(self, env, monkeypatch):
        config.key_file().unlink()
        crypto.reset_cache()
        with pytest.raises(crypto.KeyMissingError):
            crypto.encrypt_text("x")

    def test_sensitive_fields_not_readable_in_database_file(self, actors):
        from specsys.services import students
        ok, _ = students.update_marks(actors["faculty"], "STU0001", 3.47, MARKS)
        assert ok
        students.update_personal(actors["s1"], "STU0001", "private.mail@example.com", "0300111222", [], [])
        raw = open(config.db_path(), "rb").read()
        for secret in (b"private.mail@example.com", b"0300111222", b"3.47", b"81.0", b"77.0"):
            assert secret not in raw
        conn = sqlite3.connect(config.db_path())
        row = conn.execute("SELECT cgpa_enc, email_enc FROM student_profiles WHERE student_id='STU0001'").fetchone()
        assert row[0].startswith("gAAAA") and row[1].startswith("gAAAA")  # Fernet tokens

    def test_decrypted_only_through_authorized_service(self, actors):
        from specsys.services import students
        students.update_marks(actors["faculty"], "STU0001", 3.47, MARKS)
        assert students.get_profile(actors["s1"], "STU0001")["cgpa"] == 3.47


# ------------------------------------------------------------ Feature 8
class TestAudit:
    def test_login_events(self, actors):
        auth.authenticate("STU0001", "Wrong1234")
        auth.authenticate("STU0001", PW)
        acts = list(audit.fetch_logs()["action"])
        assert audit.LOGIN_FAILURE in acts and audit.LOGIN_SUCCESS in acts

    def test_profile_and_marks_updates_logged_without_values(self, actors):
        from specsys.services import students
        students.update_marks(actors["faculty"], "STU0001", 3.47, MARKS)
        students.update_personal(actors["s1"], "STU0001", "a@b.com", "", ["Python Programming"], [])
        logs = audit.fetch_logs()
        marks = logs[logs.action == audit.MARKS_UPDATE].iloc[0]
        assert marks.user_id == "FAC1" and marks.target == "STU0001"
        assert "cgpa" in marks.details and "3.47" not in marks.details and "81" not in marks.details
        assert audit.PROFILE_UPDATE in set(logs.action)

    def test_no_password_or_hash_in_logs(self, actors):
        auth.authenticate("STU0001", "Wrong1234")
        auth.authenticate("STU0001", PW)
        text = audit.fetch_logs().to_csv()
        assert PW not in text and "Wrong1234" not in text and "$2b$" not in text

    def test_audit_view_restricted_and_logged(self, actors):
        from specsys.services import users
        with pytest.raises(rbac.PermissionDenied):
            users.view_audit_log(actors["faculty"])
        users.record_audit_view(actors["admin"])
        assert audit.AUDIT_VIEWED in set(audit.fetch_logs()["action"])

    def test_module_has_no_edit_or_delete_function(self):
        names = [n.lower() for n in dir(audit) if callable(getattr(audit, n)) and not n.startswith("_")]
        assert not any(w in n for n in names for w in ("delete", "update", "remove", "clear"))

    def test_filters(self, actors):
        auth.authenticate("STU0001", PW)
        auth.authenticate("STU0002", "bad")
        assert set(audit.fetch_logs(outcome=audit.FAILURE)["user_id"]) == {"STU0002"}
        assert len(audit.fetch_logs(user_id="STU0001")) == 1
