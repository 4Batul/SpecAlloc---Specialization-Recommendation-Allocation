"""Student pages: dashboard, profile, AI recommendation, preferences, result."""
import streamlit as st

from .. import config
from ..services import allocation_service as al
from ..services import recommendations, specializations, students
from .. import timeutil
from . import components as ui
from . import theme


def _guard_marks(profile: dict) -> bool:
    if profile["has_academic"]:
        return True
    ui.callout("warn", "Your marks are not entered yet",
               "Faculty enter and verify your CGPA and subject marks. Recommendations and "
               "preferences become available once that is done.")
    return False


# -------------------------------------------------------------- dashboard
def dashboard(user: dict) -> None:
    sid = user["user_id"]
    profile = students.get_profile(user, sid)
    ui.page_header(f"Welcome, {user['full_name'].split()[0]}",
                   "Your specialization journey at a glance")
    ui.show_flash()

    prefs = students.get_preferences(user, sid)
    alloc = al.get_my_allocation(user, sid)
    rec = recommendations.get_recommendation(user, sid) if profile["has_academic"] else None
    profile_done = bool(profile["skills"]) and bool(profile["interests"])
    ui.steps([("Complete your profile", profile_done),
              ("Faculty enter marks", profile["has_academic"]),
              ("Review AI recommendation", rec is not None),
              ("Submit preferences", bool(prefs)),
              ("Final result published", alloc.get("published", False))])

    if rec:
        top = rec["recommendations"][0]
        status = "Pending"
        if alloc.get("published"):
            status = alloc.get("specialization") or "Unallocated"
        ui.kpi_row([
            ("CGPA", f"{profile['cgpa']:.2f}", "out of 4.00", theme.BLUE),
            ("Top recommendation", top["specialization"], f"model score {top['score'] * 100:.0f}%", theme.INDIGO),
            ("Peer group", rec["cluster"]["name"].split(":")[0], rec["cluster"]["name"].split(":")[-1].strip(), theme.TEAL),
            ("Allocation", status, "published result" if alloc.get("published") else "not published yet", theme.AMBER),
        ])
        c1, c2 = st.columns([1.2, 1])
        s = rec["explanation"]["strengths"]
        c1.plotly_chart(ui.fig_marks_vs_avg(s), key="dash_bar")
        c2.plotly_chart(ui.fig_radar({x["subject"]: x["value"] for x in s},
                                     {x["subject"]: x["batch_average"] for x in s}), key="dash_radar")
        ui.callout("info", "Why " + top["specialization"] + "?", rec["explanation"]["summary"])
    else:
        ui.kpi_row([("CGPA", "—", "waiting for faculty", theme.BLUE),
                    ("Top recommendation", "—", "available after marks entry", theme.INDIGO),
                    ("Peer group", "—", "", theme.TEAL),
                    ("Allocation", "Pending", "", theme.AMBER)])
        _guard_marks(profile)


# ---------------------------------------------------------------- profile
def profile_page(user: dict) -> None:
    sid = user["user_id"]
    p = students.get_profile(user, sid)
    ui.page_header("My Profile", "Personal details, skills and interests")
    ui.show_flash()

    c1, c2 = st.columns([1.2, 1], gap="large")
    with c1:
        with st.form("profile_form"):
            st.markdown("#### Details you maintain")
            email = st.text_input("Email", value=p["email"], max_chars=120)
            phone = st.text_input("Phone (optional)", value=p["phone"], max_chars=20)
            st.markdown("**Skills** (choose all that apply)")
            skills = []
            for area, items in config.SKILL_AREAS.items():
                sel = st.multiselect(config.SUBJECTS[area] + " area", items,
                                     default=[s for s in items if s in p["skills"]], key=f"sk_{area}")
                skills += sel
            interests = st.multiselect("Interests", config.INTERESTS,
                                       default=[i for i in config.INTERESTS if i in p["interests"]])
            saved = st.form_submit_button("Save profile", type="primary")
        if saved:
            ok, msgs = students.update_personal(user, sid, email, phone, skills, interests)
            for m in msgs:
                (st.success if ok else st.error)(m)
            if ok:
                st.rerun()
    with c2:
        st.markdown("#### Academic record (read-only)")
        if p["has_academic"]:
            ui.kpi_row([("CGPA", f"{p['cgpa']:.2f}", "verified by faculty")])
            for k, label in config.SUBJECTS.items():
                v = p["marks"][k]
                st.markdown(f"**{label}** &nbsp; {v:.0f} / 100", unsafe_allow_html=True)
                st.progress(min(1.0, v / 100))
            st.caption(f"Last updated {timeutil.fmt_local(p['marks_updated_at'], '%d %b %Y, %I:%M %p')} "
                       f"({timeutil.tz_label()}) by faculty.")
        else:
            _guard_marks(p)
        st.caption("Marks and CGPA are entered by faculty so that merit values cannot be changed by students.")


# --------------------------------------------------------- recommendation
def recommendation_page(user: dict) -> None:
    sid = user["user_id"]
    p = students.get_profile(user, sid)
    ui.page_header("AI Recommendation", "Decision Tree prediction with an explanation you can check")
    ui.show_flash()
    if not _guard_marks(p):
        return
    if not p["skills"] or not p["interests"]:
        ui.callout("info", "Tip", "Add your skills and interests in My Profile for a more complete recommendation.")
    force = st.button("Refresh recommendation")
    rec = recommendations.get_recommendation(user, sid, force=force)
    ui.render_recommendation(rec, key="stu_rec")


# ------------------------------------------------------------ preferences
def preferences_page(user: dict) -> None:
    sid = user["user_id"]
    p = students.get_profile(user, sid)
    ui.page_header("Specialization Preferences", "Rank up to three specializations")
    ui.show_flash()
    if not _guard_marks(p):
        return

    is_open, final = specializations.get_preferences_open(), specializations.is_allocation_final()
    if final:
        ui.callout("bad", "Allocation is final", "Preferences can no longer be changed.")
    elif is_open:
        ui.callout("ok", "Preference window is open", "You can change your ranking until the administrator closes it.")
    else:
        ui.callout("warn", "Preference window is closed", "Your saved preferences will be used for allocation.")

    specs = specializations.list_specializations(active_only=True)
    seats = specializations.seat_summary().set_index("spec_id")
    current = students.get_preferences(user, sid)
    rec = recommendations.get_recommendation(user, sid)
    top = rec["recommendations"][0]["specialization"] if rec else None

    rows = []
    for s in specs:
        ok_cgpa = p["cgpa"] >= s["min_cgpa"]
        ok_key = p["marks"][s["key_subject"]] >= s["min_key_marks"]
        eligible = ok_cgpa and ok_key
        rows.append({
            "Specialization": s["name"],
            "Seats": int(s["seats"]),
            "Min CGPA": s["min_cgpa"],
            "Key subject": f"{config.SUBJECTS[s['key_subject']]} ≥ {s['min_key_marks']:g}",
            "You are": "Eligible" if eligible else "Not eligible",
            "AI says": "Best match" if s["name"] == top else "",
        })
    st.markdown("#### Available specializations")
    st.dataframe(rows, hide_index=True)

    names = {s["spec_id"]: s["name"] for s in specs}
    options = [0] + [s["spec_id"] for s in specs]
    fmt = lambda i: "— none —" if i == 0 else names[i]
    with st.form("pref_form"):
        picks = []
        for r in range(1, config.MAX_PREFERENCES + 1):
            default = current[r - 1] if len(current) >= r and current[r - 1] in options else 0
            picks.append(st.selectbox(f"Preference {r}" + (" (required)" if r == 1 else ""),
                                      options, index=options.index(default), format_func=fmt,
                                      key=f"pref_{r}", disabled=(final or not is_open)))
        submitted = st.form_submit_button("Save preferences", type="primary", disabled=(final or not is_open))
    if submitted:
        chosen = [x for x in picks if x != 0]
        if len(chosen) != len(set(chosen)):
            st.error("Each preference must be a different specialization.")
        elif picks[0] == 0:
            st.error("Please choose your first preference.")
        else:
            ok, msgs = students.set_preferences(user, sid, chosen)
            for m in msgs:
                (st.success if ok else st.error)(m)
            if ok:
                st.rerun()
    st.caption("Allocation uses eligibility, merit (CGPA), your ranking and seat availability. "
               "The AI recommendation is only a guide and is not used to allocate seats.")


# --------------------------------------------------------------- allocation
def allocation_page(user: dict) -> None:
    sid = user["user_id"]
    ui.page_header("My Allocation Result", "Final specialization allocation")
    ui.show_flash()
    res = al.get_my_allocation(user, sid)
    if not res.get("published"):
        ui.callout("info", "Results not published yet",
                   "The administrator will publish the final allocation after the preference window closes.")
        prefs = students.get_preferences(user, sid)
        names = specializations.spec_map()
        if prefs:
            st.markdown("**Your saved preferences**")
            for i, sp_id in enumerate(prefs, start=1):
                st.markdown(f"{i}. {names[sp_id]['name']}")
        return
    if res["status"] == "Allocated":
        if not st.session_state.get("balloons_shown"):
            st.balloons()
            st.session_state["balloons_shown"] = True
        color = theme.spec_color(res["specialization"])
        st.markdown(f"""
<div class="card" style="border-left:6px solid {color}">
  <div class="badge ok">ALLOCATED</div>
  <h2 style="margin:.4rem 0">{ui.esc(res['specialization'])}</h2>
  <div>{'Your preference number ' + str(res['pref_rank']) if res['pref_rank'] else 'Assigned by the administrator'}</div>
</div>""", unsafe_allow_html=True)
    else:
        ui.callout("warn", "You were not allocated a specialization",
                   "Please contact the administration office for the next steps.")
    st.markdown("#### Details")
    st.write(res.get("remarks") or "")
