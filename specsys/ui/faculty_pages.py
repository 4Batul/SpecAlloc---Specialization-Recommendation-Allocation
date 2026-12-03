"""Faculty pages: dashboard, student records with marks entry, allocation view."""
import streamlit as st

from .. import config
from ..services import allocation_service as al
from ..services import analytics, recommendations, students
from . import components as ui
from . import theme


def dashboard(user: dict) -> None:
    ui.page_header(f"Welcome, {user['full_name']}", "Faculty overview")
    ui.show_flash()
    k = analytics.kpis(user)
    pending = k["students_registered"] - k["marks_entered"]
    ui.kpi_row([("Registered students", k["students_registered"], "", theme.BLUE),
                ("Marks entered", k["marks_entered"], f"{pending} pending", theme.TEAL),
                ("Preferences submitted", k["preferences_submitted"], "", theme.INDIGO),
                ("Allocation", "Final" if k["final"] else "Not final", "results published" if k["final"] else "in progress", theme.AMBER)])
    if pending:
        ui.callout("warn", f"{pending} student(s) are waiting for marks entry",
                   "Open Student Records and filter by 'Marks pending'.")
    df = analytics.cohort(user)
    if not df.empty:
        c1, c2 = st.columns(2)
        c1.plotly_chart(ui.fig_hist(df["cgpa"].tolist(), "CGPA distribution", 16, x_title="CGPA"), key="fd_hist")
        sizes = df["cluster_name"].value_counts()
        c2.plotly_chart(ui.fig_donut(list(sizes.index), list(sizes.values), "Student clusters"), key="fd_cl")


def records_page(user: dict) -> None:
    ui.page_header("Student Records", "Search students, enter marks and review AI results")
    ui.show_flash()
    df = students.profiles_dataframe(user)
    if df.empty:
        st.info("No students registered yet.")
        return

    c1, c2 = st.columns([2, 1])
    q = c1.text_input("Search by ID or name", placeholder="Type to filter...")
    flt = c2.selectbox("Show", ["All students", "Marks pending", "Marks entered"])
    view = df.copy()
    if q:
        ql = q.lower()
        view = view[view["student_id"].str.lower().str.contains(ql, regex=False)
                    | view["full_name"].str.lower().str.contains(ql, regex=False)]
    if flt == "Marks pending":
        view = view[~view["has_academic"]]
    elif flt == "Marks entered":
        view = view[view["has_academic"]]

    table = view[["student_id", "full_name", "cgpa", "programming_marks", "mathematics_marks",
                  "database_marks", "networking_marks", "has_academic"]].rename(columns={
        "student_id": "ID", "full_name": "Name", "cgpa": "CGPA", "programming_marks": "Programming",
        "mathematics_marks": "Mathematics", "database_marks": "Database", "networking_marks": "Networking",
        "has_academic": "Marks entered"})
    st.dataframe(table, hide_index=True)
    st.caption(f"{len(view)} of {len(df)} students shown.")
    if view.empty:
        return

    st.divider()
    labels = {r["student_id"]: f"{r['student_id']}  ·  {r['full_name']}" for _, r in view.iterrows()}
    sid = st.selectbox("Select a student", list(labels), format_func=lambda x: labels[x])
    p = students.get_profile(user, sid)
    t1, t2, t3 = st.tabs(["Enter / update marks", "AI recommendation", "Profile"])

    with t1:
        with st.form(f"marks_form_{sid}"):
            st.markdown(f"**{p['full_name']}** ({sid})")
            cg = st.number_input("CGPA", 0.0, config.CGPA_MAX, float(p["cgpa"] if p["cgpa"] is not None else 2.5), 0.01, format="%.2f")
            cols = st.columns(4)
            marks = {}
            for col, (k, label) in zip(cols, config.SUBJECTS.items()):
                marks[k] = col.number_input(f"{label} marks", 0.0, 100.0,
                                            float(p["marks"][k] if p["marks"][k] is not None else 60.0), 1.0, format="%.0f")
            saved = st.form_submit_button("Save marks and CGPA", type="primary")
        if saved:
            ok, msgs = students.update_marks(user, sid, cg, marks)
            for m in msgs:
                (st.success if ok else st.error)(m)
            if ok:
                st.rerun()
        st.caption("Changes are written to the audit log (field names only, never the values).")

    with t2:
        if not p["has_academic"]:
            ui.callout("warn", "Marks not entered", "Enter marks first to see the AI recommendation.")
        else:
            rec = recommendations.get_recommendation(user, sid)
            ui.render_recommendation(rec, key=f"fac_{sid}")

    with t3:
        c1, c2 = st.columns(2)
        c1.markdown(f"**Name:** {p['full_name']}  \n**ID:** {sid}  \n**Email:** {p['email'] or '—'}  \n**Phone:** {p['phone'] or '—'}")
        c2.markdown("**Skills:** " + (", ".join(p["skills"]) or "—") + "  \n**Interests:** " + (", ".join(p["interests"]) or "—"))


def allocation_view(user: dict) -> None:
    ui.page_header("Allocation Results", "Read-only view of the current allocation")
    k = analytics.kpis(user)
    df = al.allocations_dataframe(user)
    if df.empty:
        ui.callout("info", "Allocation has not been run yet", "Results appear here after the administrator runs the allocation.")
        return
    ui.callout("ok" if k["final"] else "warn", "Final and published" if k["final"] else "Provisional",
               "Students can see their result." if k["final"] else "Students cannot see these results yet.")
    ui.kpi_row([("Allocated", k["allocated"], "", theme.GREEN), ("Unallocated", k["unallocated"], "", theme.AMBER)])
    f = st.selectbox("Filter", ["All"] + sorted(df["specialization"].replace("", "Unallocated").unique().tolist()))
    view = df if f == "All" else df[df["specialization"].replace("", "Unallocated") == f]
    st.dataframe(view[["student_id", "full_name", "merit_cgpa", "status", "specialization", "pref_rank", "remarks"]],
                 hide_index=True)
