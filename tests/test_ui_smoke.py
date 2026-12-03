"""Smoke test for the Streamlit pages.

Streamlit and Plotly are replaced by lightweight fakes, so this checks that
every page function runs against a real seeded database for every role
(no NameError, wrong service call, permission mistake, ...). It does NOT
render anything and cannot detect Streamlit/Plotly API mismatches; run the
real app (`streamlit run app.py`) for that.
"""
import importlib
import runpy
import sys
from unittest.mock import MagicMock

import pytest

from tests.conftest import REAL_BCRYPT  # noqa: F401  (ensures the bcrypt fallback is installed)


class FakeSt(MagicMock):
    pass


def make_fake_streamlit(press: bool):
    st = FakeSt()
    st.session_state = {}
    st.columns.side_effect = lambda spec, **kw: [st for _ in range(spec if isinstance(spec, int) else len(spec))]
    st.tabs.side_effect = lambda labels: [st for _ in labels]
    st.button.return_value = press
    st.form_submit_button.return_value = press
    st.text_input.side_effect = lambda label, value="", **kw: value
    st.text_area.side_effect = lambda label, value="", **kw: value
    st.number_input.side_effect = lambda label, min_value=0, max_value=100, value=0, *a, **kw: value
    st.checkbox.side_effect = lambda label, value=False, **kw: value
    st.multiselect.side_effect = lambda label, options, default=None, **kw: list(default or [])
    st.selectbox.side_effect = lambda label, options, index=0, **kw: list(options)[index]
    st.radio.side_effect = lambda label, options, **kw: list(options)[0]
    from datetime import date
    st.date_input.side_effect = lambda *a, **kw: (date.today(), date.today())
    return st


@pytest.fixture()
def demo(tmp_path, monkeypatch):
    from specsys import config
    from specsys.security import crypto
    monkeypatch.setenv("SSRS_DB_PATH", str(tmp_path / "demo.db"))
    monkeypatch.setenv("SSRS_KEY_FILE", str(tmp_path / "key"))
    monkeypatch.setenv("SSRS_MODELS_DIR", str(tmp_path / "models"))
    monkeypatch.setattr(config, "BCRYPT_COST", 4)
    crypto.reset_cache()
    monkeypatch.setattr(sys, "argv", ["setup_demo.py"])
    runpy.run_path(str(config.BASE_DIR / "scripts" / "setup_demo.py"), run_name="__main__")
    from specsys.ml import inference
    inference.clear_cache()
    return tmp_path


def load_ui(monkeypatch, press):
    st = make_fake_streamlit(press)
    monkeypatch.setitem(sys.modules, "streamlit", st)
    go = MagicMock()
    monkeypatch.setitem(sys.modules, "plotly", MagicMock(graph_objects=go))
    monkeypatch.setitem(sys.modules, "plotly.graph_objects", go)
    for name in [n for n in sys.modules if n.startswith("specsys.ui")]:
        del sys.modules[name]
    mods = {n: importlib.import_module(f"specsys.ui.{n}") for n in
            ("student_pages", "faculty_pages", "admin_pages", "analytics_pages", "auth_pages")}
    return st, mods


def login(uid, pw):
    from specsys.security import auth
    return auth.authenticate(uid, pw)["user"]


STUDENT_PAGES = ["dashboard", "profile_page", "recommendation_page", "preferences_page", "allocation_page"]


@pytest.mark.parametrize("press", [False, True])
@pytest.mark.parametrize("sid", ["STU0030", "STU0001", "STU0010"])  # full, no marks, no preferences
def test_student_pages(demo, monkeypatch, sid, press):
    st, m = load_ui(monkeypatch, press)
    user = login(sid, "Student@123")
    for page in STUDENT_PAGES:
        getattr(m["student_pages"], page)(user)
    m["auth_pages"].account_page(user)


@pytest.mark.parametrize("press", [False, True])
def test_faculty_pages(demo, monkeypatch, press):
    st, m = load_ui(monkeypatch, press)
    user = login("FAC001", "Faculty@123")
    m["faculty_pages"].dashboard(user)
    m["faculty_pages"].records_page(user)
    m["faculty_pages"].allocation_view(user)
    m["analytics_pages"].analytics_page(user)


@pytest.mark.parametrize("press", [False, True])
def test_admin_pages(demo, monkeypatch, press):
    st, m = load_ui(monkeypatch, press)
    user = login("ADMIN001", "Admin@12345")
    a = m["admin_pages"]
    a.dashboard(user)
    a.specializations_page(user)
    a.allocation_page(user)     # with press=True this runs the allocation
    a.allocation_page(user)     # second render shows results and the manual-change form
    a.users_page(user)
    a.audit_page(user)
    m["analytics_pages"].analytics_page(user)


def test_pages_after_finalized_allocation(demo, monkeypatch):
    st, m = load_ui(monkeypatch, True)
    admin = login("ADMIN001", "Admin@12345")
    m["admin_pages"].allocation_page(admin)
    from specsys.services import allocation_service as al
    al.set_final(admin, True)
    st2, m2 = load_ui(monkeypatch, False)
    for sid in ("STU0030", "STU0040"):
        u = login(sid, "Student@123")
        m2["student_pages"].allocation_page(u)
        m2["student_pages"].preferences_page(u)
        m2["student_pages"].dashboard(u)
    m2["faculty_pages"].allocation_view(login("FAC001", "Faculty@123"))


def test_login_page_renders(demo, monkeypatch):
    st, m = load_ui(monkeypatch, False)
    m["auth_pages"].login_page()
    st.markdown.assert_any_call  # login page rendered without error
    text = " ".join(str(c) for c in st.markdown.call_args_list)
    assert "Hyderabad Institute" in text and "24BSCS131" in text
