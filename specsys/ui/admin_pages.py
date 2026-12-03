"""Administrator pages: dashboard, specializations & seats, allocation,
users & roles, audit log."""
from datetime import date, datetime, timedelta, timezone

import streamlit as st

from .. import config
from ..security import audit, rbac
from ..services import allocation_service as al
from ..services import analytics, specializations as sp, users
from .. import timeutil
from . import components as ui
from . import theme


# -------------------------------------------------------------- dashboard
def dashboard(user: dict) -> None:
    ui.page_header(f"Welcome, {user['full_name']}", "Administration dashboard")
    ui.show_flash()
    k = analytics.kpis(user)
    ui.kpi_row([("Registered students", k["students_registered"], f"{k['marks_entered']} with marks", theme.BLUE),
                ("Preferences submitted", k["preferences_submitted"], "preference window " + ("open" if k["preferences_open"] else "closed"), theme.INDIGO),
                ("Total seats", k["total_seats"], "across active specializations", theme.TEAL),
                ("Allocated / unallocated", f"{k['allocated']} / {k['unallocated']}", "final" if k["final"] else "provisional", theme.AMBER)])
    ui.steps([("Students registered", k["students_registered"] > 0),
              ("Faculty marks entered", k["marks_entered"] > 0),
              ("Preferences collected", k["preferences_submitted"] > 0),
              ("Allocation run", (k["allocated"] + k["unallocated"]) > 0),
              ("Results finalized", k["final"])])

    c1, c2 = st.columns([1.3, 1])
    seats = sp.seat_summary()
    if not seats.empty:
        c1.plotly_chart(ui.fig_bar(list(seats["name"]), {"Seats": list(seats["seats"]), "Allocated": list(seats["allocated"])},
                                   "Seat utilisation", [theme.BLUE, theme.TEAL]), key="ad_seats")
    with c2:
        st.markdown("#### Security overview (last 24 hours)")
        since = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(timespec="milliseconds")
        logs = users.view_audit_log(user, date_from=since, limit=2000)
        failed = int((logs["action"] == audit.LOGIN_FAILURE).sum()) if not logs.empty else 0
        locked = int((logs["action"] == audit.ACCOUNT_LOCKED).sum()) if not logs.empty else 0
        denied = int((logs["action"] == audit.ACCESS_DENIED).sum()) if not logs.empty else 0
        ui.kpi_row([("Failed logins", failed, "", theme.RED), ("Lockouts", locked, "", theme.AMBER),
                    ("Access denied", denied, "", theme.INDIGO)])
        st.markdown("**Latest activity**")
        if not logs.empty:
            recent = logs[["ts_utc", "user_id", "action", "outcome"]].head(6).copy()
            recent["ts_utc"] = recent["ts_utc"].map(lambda v: timeutil.fmt_local(v, "%d %b, %I:%M %p"))
            st.dataframe(recent.rename(columns={"ts_utc": f"Time ({timeutil.tz_label()})"}), hide_index=True)


# ------------------------------------------------- specializations & seats
def specializations_page(user: dict) -> None:
    ui.page_header("Specializations & Seats", "Seat capacity, eligibility rules and the preference window")
    ui.show_flash()
    seats = sp.seat_summary()
    if not seats.empty:
        view = seats.copy()
        view["key_subject"] = view["key_subject"].map(config.SUBJECTS)
        view["is_active"] = view["is_active"].map({1: "Active", 0: "Inactive"})
        st.dataframe(view.rename(columns={"name": "Specialization", "seats": "Seats", "allocated": "Allocated",
                                          "remaining": "Remaining", "min_cgpa": "Min CGPA",
                                          "key_subject": "Key subject", "min_key_marks": "Min key marks",
                                          "is_active": "Status"}).drop(columns=["spec_id"]), hide_index=True)

    st.markdown("#### Preference window")
    is_open = sp.get_preferences_open()
    c1, c2 = st.columns([3, 1])
    c1.markdown(ui.badge("OPEN" if is_open else "CLOSED", "ok" if is_open else "warn") +
                "  Students can change their preferences only while the window is open.", unsafe_allow_html=True)
    if c2.button("Close window" if is_open else "Open window"):
        sp.set_preferences_open(user, not is_open)
        st.rerun()

    st.markdown("#### Edit a specialization")
    all_specs = sp.list_specializations(active_only=False)
    if all_specs:
        choice = st.selectbox("Specialization", [s["spec_id"] for s in all_specs],
                              format_func=lambda i: next(s["name"] for s in all_specs if s["spec_id"] == i))
        s = next(x for x in all_specs if x["spec_id"] == choice)
        with st.form(f"edit_spec_{choice}"):
            desc = st.text_area("Description", s["description"], max_chars=300)
            c1, c2, c3 = st.columns(3)
            seats_n = c1.number_input("Seats", 0, 1000, int(s["seats"]), 1)
            min_cg = c2.number_input("Minimum CGPA", 0.0, config.CGPA_MAX, float(s["min_cgpa"]), 0.05, format="%.2f")
            active = c3.checkbox("Active", value=bool(s["is_active"]))
            c4, c5 = st.columns(2)
            key_subj = c4.selectbox("Key subject", list(config.SUBJECT_KEYS),
                                    index=list(config.SUBJECT_KEYS).index(s["key_subject"]),
                                    format_func=lambda k: config.SUBJECTS[k])
            min_key = c5.number_input("Minimum key-subject marks", 0.0, 100.0, float(s["min_key_marks"]), 1.0, format="%.0f")
            saved = st.form_submit_button("Save changes", type="primary")
        if saved:
            ok, msgs = sp.update_specialization(user, choice, desc, int(seats_n), min_cg, key_subj, min_key, active)
            for m in msgs:
                (st.success if ok else st.error)(m)
            if ok:
                st.rerun()

    with st.expander("Add a new specialization"):
        with st.form("new_spec"):
            name = st.text_input("Name", max_chars=60)
            desc = st.text_area("Description", max_chars=300, key="ns_desc")
            c1, c2 = st.columns(2)
            n_seats = c1.number_input("Seats", 0, 1000, 20, 1, key="ns_seats")
            n_cg = c2.number_input("Minimum CGPA", 0.0, config.CGPA_MAX, 2.0, 0.05, format="%.2f", key="ns_cg")
            c3, c4 = st.columns(2)
            n_key = c3.selectbox("Key subject", list(config.SUBJECT_KEYS), format_func=lambda k: config.SUBJECTS[k], key="ns_key")
            n_min = c4.number_input("Minimum key-subject marks", 0.0, 100.0, 40.0, 1.0, format="%.0f", key="ns_min")
            created = st.form_submit_button("Create specialization")
        if created:
            ok, msgs = sp.create_specialization(user, name, desc, int(n_seats), n_cg, n_key, n_min)
            for m in msgs:
                (st.success if ok else st.error)(m)
            if ok:
                st.rerun()
    st.caption("New or changed specializations affect the next allocation run. The AI model still recommends "
               "from the specializations it was trained on.")


# ------------------------------------------------------------- allocation
def allocation_page(user: dict) -> None:
    ui.page_header("Allocation", "Merit and preference based allocation with seat limits")
    ui.show_flash()
    k = analytics.kpis(user)
    final = k["final"]
    df = al.allocations_dataframe(user)

    ui.callout("info", "How allocation works",
               "Eligible students are ordered by CGPA (ties: key-subject marks, then preference submission time). "
               "Each student receives the highest-ranked preference that is eligible and has a free seat. "
               "The AI recommendation is not used here.")
    c1, c2, c3 = st.columns(3)
    if c1.button("Run allocation", type="primary", disabled=final):
        try:
            s = al.run_allocation(user)
            ui.flash("ok", f"Allocation complete: {s['allocated']} allocated, {s['unallocated']} unallocated.")
        except ValueError as e:
            ui.flash("bad", str(e))
        st.rerun()
    if not final:
        if c2.button("Finalize and publish", disabled=df.empty):
            try:
                al.set_final(user, True)
                ui.flash("ok", "Allocation finalized. Students can now see their results.")
            except ValueError as e:
                ui.flash("bad", str(e))
            st.rerun()
    else:
        if c2.button("Re-open allocation"):
            al.set_final(user, False)
            ui.flash("warn", "Allocation re-opened. Results are hidden from students.")
            st.rerun()
    c3.markdown(ui.badge("FINAL" if final else "PROVISIONAL", "ok" if final else "warn"), unsafe_allow_html=True)

    if df.empty:
        st.info("No allocation results yet. Collect preferences and run the allocation.")
        return

    ui.kpi_row([("Allocated", k["allocated"], "", theme.GREEN), ("Unallocated", k["unallocated"], "", theme.AMBER),
                ("First preference", int((df["pref_rank"] == 1).sum()), "got their 1st choice", theme.BLUE),
                ("Lower preference", int((df["pref_rank"] > 1).sum()), "got 2nd or 3rd choice", theme.INDIGO)])
    seats = sp.seat_summary()
    ca, cb = st.columns(2)
    ca.plotly_chart(ui.fig_bar(list(seats["name"]), {"Seats": list(seats["seats"]), "Allocated": list(seats["allocated"])},
                               "Seat utilisation", [theme.BLUE, theme.TEAL]), key="al_seats")
    ranks = df[df["status"] == "Allocated"]["pref_rank"].fillna(0).astype(int).map(
        lambda r: f"Preference {r}" if r else "Manual").value_counts()
    cb.plotly_chart(ui.fig_donut(list(ranks.index), list(ranks.values), "Allocation by preference rank"), key="al_ranks")

    f = st.selectbox("Filter results", ["All"] + sorted(df["specialization"].replace("", "Unallocated").unique().tolist()))
    view = df if f == "All" else df[df["specialization"].replace("", "Unallocated") == f]
    st.dataframe(view[["student_id", "full_name", "merit_cgpa", "status", "specialization", "pref_rank", "remarks", "modified_by"]],
                 hide_index=True)
    st.download_button("Download results (CSV)",
                       df.assign(allocated_at=df["allocated_at"].map(lambda v: timeutil.fmt_local(v))).to_csv(index=False).encode("utf-8"),
                       "allocation_results.csv", "text/csv")

    st.markdown("#### Manual change")
    st.caption("Use only for exceptional cases. The old and new values and your reason are written to the audit log.")
    spec_map = sp.spec_map(active_only=True)
    with st.form("change_alloc"):
        sid = st.selectbox("Student", df["student_id"].tolist())
        target = st.selectbox("New specialization", [0] + list(spec_map),
                              format_func=lambda i: "Unallocated" if i == 0 else spec_map[i]["name"])
        reason = st.text_input("Reason (required)", max_chars=150)
        go_btn = st.form_submit_button("Apply change")
    if go_btn:
        ok, msgs = al.change_allocation(user, sid, target or None, reason)
        for m in msgs:
            (st.success if ok else st.error)(m)
        if ok:
            st.rerun()


# ------------------------------------------------------------------ users
def users_page(user: dict) -> None:
    ui.page_header("Users & Roles", "Accounts and role-based permissions")
    ui.show_flash()
    t1, t2 = st.tabs(["Accounts", "Role permissions"])
    with t1:
        df = users.list_users(user)
        counts = df["role"].value_counts()
        ui.kpi_row([("Students", int(counts.get("student", 0))), ("Faculty", int(counts.get("faculty", 0)), "", theme.TEAL),
                    ("Administrators", int(counts.get("admin", 0)), "", theme.INDIGO),
                    ("Locked now", int(df["locked"].sum()), "", theme.RED)])
        q = st.text_input("Search users", placeholder="ID or name")
        view = df if not q else df[df["user_id"].str.contains(q, case=False, regex=False)
                                   | df["full_name"].str.contains(q, case=False, regex=False)]
        st.dataframe(view[["user_id", "full_name", "role", "is_active", "locked", "failed_attempts", "created_at"]],
                     hide_index=True)
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("#### Create staff account")
            with st.form("new_staff"):
                uid = st.text_input("User ID", max_chars=20)
                name = st.text_input("Full name", max_chars=80)
                role = st.selectbox("Role", ["faculty", "admin"])
                pw = st.text_input("Initial password", type="password", max_chars=config.PASSWORD_MAX_LEN)
                created = st.form_submit_button("Create account", type="primary")
            if created:
                ok, msgs = users.create_staff(user, uid, name, role, pw)
                for m in msgs:
                    (st.success if ok else st.error)(m)
                if ok:
                    st.rerun()
        with c2:
            st.markdown("#### Manage an account")
            with st.form("manage_user"):
                target = st.selectbox("User", df["user_id"].tolist())
                action = st.radio("Action", ["Deactivate", "Activate", "Unlock"], horizontal=True)
                go_btn = st.form_submit_button("Apply")
            if go_btn:
                if action == "Unlock":
                    ok, msgs = users.unlock(user, target)
                else:
                    ok, msgs = users.set_active(user, target, action == "Activate")
                for m in msgs:
                    (st.success if ok else st.error)(m)
                if ok:
                    st.rerun()
    with t2:
        rows = [{"Action": label, "Student": rbac.can("student", a), "Faculty": rbac.can("faculty", a),
                 "Administrator": rbac.can("admin", a)} for label, a in rbac.MATRIX_ROWS]
        st.dataframe(rows, hide_index=True)
        st.caption("Default deny: anything not listed is refused. Student access to records is additionally limited "
                   "to the student's own data. Every refused attempt is written to the audit log.")


# ------------------------------------------------------------------ audit
def audit_page(user: dict) -> None:
    ui.page_header("Audit Log", "Who did what, and when")
    if st.session_state.get("_audit_viewed") is not True:
        users.record_audit_view(user)           # opening the log is itself audited
        st.session_state["_audit_viewed"] = True

    total = users.count_audit_entries(user)
    c1, c2, c3 = st.columns(3)
    uid = c1.text_input("User ID contains")
    action = c2.selectbox("Action", ["All"] + audit.ALL_ACTIONS)
    outcome = c3.selectbox("Outcome", ["All", audit.SUCCESS, audit.FAILURE])

    # Dates are optional and are interpreted in the display time zone.
    d_from = d_to = None
    if st.checkbox(f"Limit to a date range ({timeutil.tz_label()} dates)", value=False):
        today = timeutil.today_local()
        picked = st.date_input("Date range", value=(today - timedelta(days=7), today))
        if isinstance(picked, (tuple, list)):       # only the start date may be picked so far
            if len(picked) == 2:
                d_from, d_to = timeutil.local_range_to_utc(picked[0], picked[1])
            else:
                st.caption("Pick an end date to apply the range.")
        else:
            d_from, d_to = timeutil.local_range_to_utc(picked, picked)

    logs = users.view_audit_log(user, user_id=uid or None, action=None if action == "All" else action,
                                outcome=None if outcome == "All" else outcome,
                                date_from=d_from, date_to=d_to, limit=2000)
    if logs.empty and total:
        st.info(f"No entries match these filters. The log contains {total} entries in total.")
    ui.kpi_row([("Entries shown", len(logs), f"of {total} in the log"),
                ("Failures", int((logs["outcome"] == audit.FAILURE).sum()) if not logs.empty else 0, "", theme.RED),
                ("Allocation events", int(logs["action"].str.startswith("ALLOCATION").sum()) if not logs.empty else 0, "", theme.INDIGO)])
    tzl = timeutil.tz_label()
    shown = logs.copy()
    shown.insert(1, "time_local", shown["ts_utc"].map(lambda v: timeutil.fmt_local(v)))
    st.dataframe(shown.drop(columns=["ts_utc"]).rename(columns={
        "log_id": "ID", "time_local": f"Time ({tzl})", "user_id": "User", "role": "Role",
        "action": "Action", "target": "Target", "outcome": "Outcome", "details": "Details"}),
        hide_index=True)
    export = shown.rename(columns={"time_local": f"time_{tzl}", "ts_utc": "time_utc"})
    st.download_button("Download CSV", export.to_csv(index=False).encode("utf-8"), "audit_log.csv", "text/csv")
    st.caption(f"Times are shown in {tzl} (UTC{timeutil.to_local('2000-01-01T00:00:00+00:00').strftime('%z')[:3]}:00 offset). "
               "Entries can be added and read but never edited or deleted from the application. "
               "Passwords, hashes and mark values are never written to the log.")
