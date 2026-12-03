"""Student Specialization Recommendation and Allocation System - Streamlit entry point.

Run:  streamlit run app.py
"""
import streamlit as st

from specsys import config, db
from specsys.ml import inference
from specsys.security import crypto, rbac
from specsys.ui import (admin_pages, analytics_pages, auth_pages, components as ui,
                        faculty_pages, session_state, student_pages, theme)

st.set_page_config(page_title=config.APP_SHORT, page_icon="🎓", layout="wide",
                   initial_sidebar_state="expanded")
theme.inject_css()

PAGES = {
    "student": {
        "🏠  Dashboard": student_pages.dashboard,
        "👤  My Profile": student_pages.profile_page,
        "🧠  AI Recommendation": student_pages.recommendation_page,
        "🎯  Preferences": student_pages.preferences_page,
        "🏁  My Allocation": student_pages.allocation_page,
        "🔑  Account": auth_pages.account_page,
    },
    "faculty": {
        "🏠  Dashboard": faculty_pages.dashboard,
        "📚  Student Records": faculty_pages.records_page,
        "🏁  Allocation Results": faculty_pages.allocation_view,
        "📊  Analytics": analytics_pages.analytics_page,
        "🔑  Account": auth_pages.account_page,
    },
    "admin": {
        "🏠  Dashboard": admin_pages.dashboard,
        "🧩  Specializations & Seats": admin_pages.specializations_page,
        "⚖️  Allocation": admin_pages.allocation_page,
        "📊  Analytics": analytics_pages.analytics_page,
        "👥  Users & Roles": admin_pages.users_page,
        "🧾  Audit Log": admin_pages.audit_page,
        "🔑  Account": auth_pages.account_page,
    },
}


def setup_check() -> bool:
    """The app refuses to run without the encryption key, database and models."""
    problems = []
    try:
        crypto.get_fernet()
    except crypto.KeyMissingError as exc:
        problems.append(str(exc))
    if not config.db_path().exists():
        problems.append("Database not found.")
    if not inference.models_ready():
        problems.append("Trained models not found.")
    if problems:
        st.error("The system is not set up yet.")
        for p in problems:
            st.write("• " + p)
        st.code("python scripts/setup_demo.py", language="bash")
        return False
    return True


def sidebar(user: dict, pages: dict) -> str:
    with st.sidebar:
        st.markdown(f'<div class="brand"><div class="logo">🎓</div><div><div class="name">{config.APP_SHORT}</div>'
                    f'<div class="sub">Specialization Recommendation<br>&amp; Allocation</div></div></div>',
                    unsafe_allow_html=True)
        st.markdown(f'<div class="usercard"><div class="uname">{ui.esc(user["full_name"])}</div>'
                    f'<div class="uid">{ui.esc(user["user_id"])} · {ui.esc(user["role"].title())}</div></div>',
                    unsafe_allow_html=True)
        choice = st.radio("Navigation", list(pages), label_visibility="collapsed", key="nav")
        st.divider()
        st.caption(f"Session ends after {config.SESSION_TIMEOUT_MINUTES} min of inactivity.")
        if st.button("Sign out"):
            session_state.end_session("logout")
            st.rerun()
    return choice


def main() -> None:
    if not setup_check():
        return
    db.init_db()  # creates missing tables only

    if not session_state.enforce_timeout():
        auth_pages.login_page()
        return

    user = session_state.current_user()
    pages = PAGES.get(user["role"], {})
    choice = sidebar(user, pages)

    # leaving the audit page lets the next visit be audited again
    if choice != "🧾  Audit Log":
        st.session_state.pop("_audit_viewed", None)

    try:
        pages[choice](user)
    except rbac.PermissionDenied as exc:
        st.error(str(exc))
    except crypto.DecryptionError:
        st.error("A stored record failed its integrity check (wrong key or modified data). "
                 "Please contact the administrator.")
    except inference.ModelNotTrained as exc:
        st.error(str(exc))


main()
