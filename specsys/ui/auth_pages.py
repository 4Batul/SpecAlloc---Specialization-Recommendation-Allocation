"""Login / registration screen and the account (change password) page."""
import streamlit as st

from .. import config
from ..security import auth, rbac
from . import components as ui


def login_page() -> None:
    left, right = st.columns([1.15, 1], gap="large")
    with left:
        st.markdown(f"""
<div class="hero">
  <div style="font-size:.8rem;letter-spacing:.12em;opacity:.8">{ui.esc(config.INSTITUTION.upper())}</div>
  <h1>Student Specialization<br>Recommendation &amp; Allocation</h1>
  <p>Choose the right specialization with explainable AI guidance, and get a fair, merit-based
  allocation, on a platform built with security first.</p>
  <div class="feat"><div class="ic">🧠</div><div><b>AI-based recommendations</b><br>
     <span>A Decision Tree analyses your CGPA, marks, skills and interests and explains every result.</span></div></div>
  <div class="feat"><div class="ic">👥</div><div><b>Student clustering</b><br>
     <span>K-Means shows which peer group your academic profile belongs to.</span></div></div>
  <div class="feat"><div class="ic">⚖️</div><div><b>Transparent allocation</b><br>
     <span>Eligibility, merit, your ranked preferences and available seats decide the final result.</span></div></div>
  <div class="feat"><div class="ic">🔒</div><div><b>Protected records</b><br>
     <span>bcrypt passwords, role-based access, encrypted student data and a full audit trail.</span></div></div>
</div>""", unsafe_allow_html=True)

    with right:
        st.markdown("### Welcome")
        ui.show_flash()
        tab_in, tab_reg = st.tabs(["Sign in", "Student registration"])
        with tab_in:
            with st.form("login_form"):
                uid = st.text_input("User ID", max_chars=20, placeholder="e.g. STU0030")
                pw = st.text_input("Password", type="password", max_chars=1024)
                go_btn = st.form_submit_button("Sign in", type="primary")
            if go_btn:
                res = auth.authenticate(uid, pw)
                if res["ok"]:
                    from . import session_state
                    session_state.start_session(res["user"])
                    st.rerun()
                else:
                    st.error(res["message"])
            st.caption("Students, faculty and administrators sign in here. Five failed attempts lock "
                       f"the account for {config.LOCKOUT_MINUTES} minutes.")
        with tab_reg:
            with st.form("register_form"):
                sid = st.text_input("Student ID", max_chars=20, key="reg_id")
                name = st.text_input("Full name", max_chars=80, key="reg_name")
                email = st.text_input("Email", max_chars=120, key="reg_email")
                p1 = st.text_input("Password", type="password", max_chars=config.PASSWORD_MAX_LEN, key="reg_p1")
                p2 = st.text_input("Confirm password", type="password", max_chars=config.PASSWORD_MAX_LEN, key="reg_p2")
                reg_btn = st.form_submit_button("Create account", type="primary")
            st.caption(f"Password: {config.PASSWORD_MIN_LEN}-{config.PASSWORD_MAX_LEN} characters with an "
                       "upper-case letter, a lower-case letter and a digit. Faculty enter your marks after "
                       "registration. Faculty and administrator accounts are created by an administrator.")
            if reg_btn:
                if p1 != p2:
                    st.error("Passwords do not match.")
                else:
                    ok, msgs = auth.register_student(sid, name, email, p1)
                    for m in msgs:
                        (st.success if ok else st.error)(m)
    _footer()


def _footer() -> None:
    team = " · ".join(f"{n} ({r})" for n, r in config.TEAM)
    st.markdown(
        f'<div style="text-align:center;color:#5B6B82;font-size:.8rem;margin-top:1.2rem">'
        f'{ui.esc(config.INSTITUTION)}<br>{ui.esc(config.FACULTY)} · {ui.esc(config.DEPARTMENT)}<br>'
        f'Project by {ui.esc(team)} · Section {ui.esc(config.SECTION)}</div>',
        unsafe_allow_html=True)


def account_page(user: dict) -> None:
    ui.page_header("My Account", "Password and access rights")
    ui.show_flash()
    c1, c2 = st.columns([1, 1.2], gap="large")
    with c1:
        st.markdown("#### Change password")
        with st.form("pw_form"):
            cur = st.text_input("Current password", type="password", max_chars=config.PASSWORD_MAX_LEN)
            n1 = st.text_input("New password", type="password", max_chars=config.PASSWORD_MAX_LEN)
            n2 = st.text_input("Confirm new password", type="password", max_chars=config.PASSWORD_MAX_LEN)
            sub = st.form_submit_button("Update password", type="primary")
        if sub:
            if n1 != n2:
                st.error("New passwords do not match.")
            else:
                ok, msgs = auth.change_password(user, cur, n1)
                for m in msgs:
                    (st.success if ok else st.error)(m)
        st.caption("Passwords are stored only as bcrypt hashes. Nobody, including administrators, can read them.")
    with c2:
        st.markdown(f"#### What your role ({user['role'].title()}) can do")
        rows = []
        for label, action in rbac.MATRIX_ROWS:
            allowed = rbac.can(user["role"], action)
            rows.append(f"{'✅' if allowed else '⛔'} &nbsp; {label}")
        st.markdown("<br>".join(rows), unsafe_allow_html=True)
        st.caption("Access is enforced on the server for every request, not only by hiding menu items.")
