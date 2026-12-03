"""Analytics and reports (faculty and administrators). Decrypted values are
processed in memory only for the duration of the call; nothing is cached
between users."""
import pandas as pd

from .. import config
from ..ml import inference
from ..security import rbac
from . import allocation_service, specializations, students


def cohort(actor: dict) -> pd.DataFrame:
    """One row per student with complete marks, plus AI outputs and allocation."""
    rbac.require_permission(actor, "analytics.view")
    # analytics.view holders (faculty/admin) also hold academic.view_all
    profiles = [p for p in students.list_profiles(actor) if p["has_academic"] and p["is_active"]]
    if not profiles:
        return pd.DataFrame()
    base = pd.DataFrame([{
        "student_id": p["student_id"], "full_name": p["full_name"], "cgpa": p["cgpa"],
        **{f"{k}_marks": p["marks"][k] for k in config.SUBJECT_KEYS}} for p in profiles])
    ai = inference.predict_batch([{"cgpa": p["cgpa"], "marks": p["marks"], "skills": p["skills"],
                                   "interests": p["interests"]} for p in profiles])
    df = pd.concat([base, ai], axis=1)

    specs = specializations.spec_map()
    prefs = students.get_all_preferences(actor)
    df["first_preference"] = df["student_id"].map(
        lambda s: specs[prefs[s]["spec_ids"][0]]["name"] if s in prefs else "")
    alloc = allocation_service.allocations_dataframe(actor)
    if not alloc.empty:
        df = df.merge(alloc[["student_id", "status", "specialization"]]
                      .rename(columns={"status": "allocation_status",
                                       "specialization": "allocated_specialization"}),
                      on="student_id", how="left")
    else:
        df["allocation_status"], df["allocated_specialization"] = None, None
    return df


def kpis(actor: dict) -> dict:
    rbac.require_permission(actor, "analytics.view")
    all_profiles = students.list_profiles(actor)
    seats = specializations.seat_summary()
    prefs = students.get_all_preferences(actor)
    alloc = allocation_service.allocations_dataframe(actor)
    return {
        "students_registered": len(all_profiles),
        "marks_entered": sum(p["has_academic"] for p in all_profiles),
        "preferences_submitted": len(prefs),
        "total_seats": int(seats["seats"].sum()) if not seats.empty else 0,
        "allocated": int((alloc["status"] == "Allocated").sum()) if not alloc.empty else 0,
        "unallocated": int((alloc["status"] == "Unallocated").sum()) if not alloc.empty else 0,
        "final": specializations.is_allocation_final(),
        "preferences_open": specializations.get_preferences_open(),
    }


def demand_vs_seats(actor: dict) -> pd.DataFrame:
    """Per specialization: seats, first-choice demand, AI top recommendation count, allocated."""
    rbac.require_permission(actor, "analytics.view")
    seats = specializations.seat_summary()
    df = cohort(actor)
    out = seats[["name", "seats", "allocated"]].rename(columns={"name": "specialization"}).copy()
    if df.empty:
        out["first_choice"], out["ai_recommended"] = 0, 0
        return out
    out["first_choice"] = out["specialization"].map(df["first_preference"].value_counts()).fillna(0).astype(int)
    out["ai_recommended"] = out["specialization"].map(df["top_recommendation"].value_counts()).fillna(0).astype(int)
    return out


def preference_agreement(actor: dict) -> dict:
    """How often a student's first preference equals the AI top recommendation."""
    df = cohort(actor)
    if df.empty:
        return {"students": 0, "agree": 0, "rate": 0.0}
    sub = df[df["first_preference"] != ""]
    if sub.empty:
        return {"students": 0, "agree": 0, "rate": 0.0}
    agree = int((sub["first_preference"] == sub["top_recommendation"]).sum())
    return {"students": len(sub), "agree": agree, "rate": agree / len(sub)}


def cluster_summary(actor: dict) -> pd.DataFrame:
    df = cohort(actor)
    if df.empty:
        return pd.DataFrame()
    g = df.groupby("cluster_name").agg(
        students=("student_id", "count"), avg_cgpa=("cgpa", "mean"),
        programming=("programming_marks", "mean"), mathematics=("mathematics_marks", "mean"),
        database=("database_marks", "mean"), networking=("networking_marks", "mean"),
        most_common_recommendation=("top_recommendation", lambda s: s.value_counts().idxmax()),
    ).reset_index()
    return g.round(2)


def model_report(actor: dict) -> dict:
    rbac.require_permission(actor, "analytics.view")
    return inference.load_metrics()


def cluster_scatter(actor: dict) -> pd.DataFrame:
    """2-D PCA view of the cluster features (for visualisation only)."""
    from sklearn.decomposition import PCA
    from ..ml import schema
    df = cohort(actor)
    if len(df) < 3:
        return pd.DataFrame()
    cb = inference._cluster_bundle()
    profiles = students.list_profiles(actor)
    prof = {p["student_id"]: p for p in profiles}
    feats = pd.concat([schema.profile_to_features(
        {"cgpa": prof[s]["cgpa"], "marks": prof[s]["marks"], "skills": prof[s]["skills"],
         "interests": prof[s]["interests"]}) for s in df["student_id"]], ignore_index=True)
    cf = schema.features_to_cluster_frame(feats)[cb["columns"]]
    xy = PCA(n_components=2, random_state=0).fit_transform(cb["scaler"].transform(cf))
    out = df[["student_id", "cluster_name", "top_recommendation"]].copy()
    out["pc1"], out["pc2"] = xy[:, 0], xy[:, 1]
    return out
