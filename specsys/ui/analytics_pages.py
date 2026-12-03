"""Analytics and reports, shared by faculty and administrators."""
import streamlit as st

from .. import config
from ..services import analytics
from . import components as ui
from . import theme


def analytics_page(user: dict) -> None:
    ui.page_header("Analytics & Reports", "Cohort insights, clustering, demand and model evaluation")
    df = analytics.cohort(user)
    if df.empty:
        ui.callout("info", "No data yet", "Analytics appear once marks are entered for students.")
        return
    t1, t2, t3, t4 = st.tabs(["Cohort overview", "Student clusters", "Demand vs seats", "Model evaluation"])

    with t1:
        ui.kpi_row([("Students analysed", len(df), "with complete marks"),
                    ("Average CGPA", f"{df['cgpa'].mean():.2f}", f"median {df['cgpa'].median():.2f}", theme.TEAL),
                    ("Highest CGPA", f"{df['cgpa'].max():.2f}", "", theme.GREEN),
                    ("Lowest CGPA", f"{df['cgpa'].min():.2f}", "", theme.AMBER)])
        c1, c2 = st.columns(2)
        c1.plotly_chart(ui.fig_hist(df["cgpa"].tolist(), "CGPA distribution", 16, x_title="CGPA"), key="an_hist")
        avgs = {config.SUBJECTS[k]: float(df[f"{k}_marks"].mean()) for k in config.SUBJECT_KEYS}
        c2.plotly_chart(ui.fig_bar(list(avgs), {"Average marks": list(avgs.values())},
                                   "Average marks by subject", [theme.BLUE], height=300), key="an_subj")
        counts = df["top_recommendation"].value_counts()
        st.plotly_chart(ui.fig_donut(list(counts.index), list(counts.values),
                                     "AI top recommendation across the cohort",
                                     [theme.spec_color(n) for n in counts.index]), key="an_donut")

    with t2:
        summary = analytics.cluster_summary(user)
        c1, c2 = st.columns([1, 1.3])
        sizes = df["cluster_name"].value_counts()
        c1.plotly_chart(ui.fig_donut(list(sizes.index), list(sizes.values), "Students per cluster"),
                        key="an_cl_donut")
        scat = analytics.cluster_scatter(user)
        if not scat.empty:
            c2.plotly_chart(ui.fig_scatter(scat, "pc1", "pc2", "cluster_name",
                                           "Clusters in 2-D (PCA projection)"), key="an_cl_scatter")
        st.markdown("#### Cluster profiles")
        st.dataframe(summary.rename(columns={
            "cluster_name": "Cluster", "students": "Students", "avg_cgpa": "Avg CGPA",
            "programming": "Programming", "mathematics": "Mathematics", "database": "Database",
            "networking": "Networking", "most_common_recommendation": "Most common recommendation"}),
            hide_index=True)
        st.caption("K-Means (scikit-learn) groups students by CGPA, four subject marks and four skill-area counts. "
                   "Clusters are descriptive and do not affect recommendations or allocation.")

    with t3:
        d = analytics.demand_vs_seats(user)
        agree = analytics.preference_agreement(user)
        ui.kpi_row([("Preference vs AI agreement", f"{agree['rate'] * 100:.0f}%",
                     f"{agree['agree']} of {agree['students']} students' first choice equals the AI top match", theme.INDIGO)])
        st.plotly_chart(ui.fig_bar(list(d["specialization"]),
                                   {"Seats": list(d["seats"]), "First-choice demand": list(d["first_choice"]),
                                    "AI top recommendation": list(d["ai_recommended"]),
                                    "Allocated": list(d["allocated"])},
                                   "Seats, demand and recommendations", height=380), key="an_demand")
        st.dataframe(d.rename(columns={"specialization": "Specialization", "seats": "Seats",
                                       "first_choice": "First-choice demand",
                                       "ai_recommended": "AI top recommendation", "allocated": "Allocated"}),
                     hide_index=True)

    with t4:
        m = analytics.model_report(user)
        t, k = m["decision_tree"], m["kmeans"]
        ui.callout("warn", "Synthetic data", m["note"])
        ui.kpi_row([("Test accuracy", f"{t['test_accuracy'] * 100:.1f}%", f"baseline {t['baseline_majority_accuracy'] * 100:.1f}%", theme.BLUE),
                    ("Macro F1-score", f"{t['macro_f1']:.3f}", f"precision {t['macro_precision']:.2f} · recall {t['macro_recall']:.2f}", theme.INDIGO),
                    ("Top-3 accuracy", f"{t['top3_accuracy'] * 100:.1f}%", "true class among 3 suggestions", theme.TEAL),
                    ("Train accuracy", f"{t['train_accuracy'] * 100:.1f}%", f"depth {t['tree_depth']}, {t['tree_leaves']} leaves", theme.AMBER)])
        c1, c2 = st.columns(2)
        c1.plotly_chart(ui.fig_confusion(t["confusion_matrix"], t["classes"]), key="an_cm")
        imp = list(t["feature_importance"].items())[:8]
        from ..ml import schema
        c2.plotly_chart(ui.fig_hbar([schema.FEATURE_LABELS.get(a, a) for a, _ in imp], [b for _, b in imp],
                                    "Feature importance"), key="an_fi")
        st.markdown("#### Per-class results (held-out test set)")
        rows = [{"Specialization": c, "Precision": round(v["precision"], 3), "Recall": round(v["recall"], 3),
                 "F1-score": round(v["f1"], 3), "Test samples": v["support"]}
                for c, v in t["per_class"].items()]
        st.dataframe(rows, hide_index=True)
        st.markdown("#### Training setup")
        st.markdown(f"- Split: {t['train_size']} training / {t['test_size']} test (stratified 80/20, fixed seed)\n"
                    f"- Tuning: 5-fold stratified cross-validation on the training set "
                    f"(best macro F1 {t['cv_best_macro_f1']:.3f}); chosen parameters: `{t['best_params']}`\n"
                    f"- K-Means: k = {k['k']} (silhouette {k['silhouette']:.3f})")
        st.plotly_chart(ui.fig_elbow(k["elbow"], k["k"]), key="an_elbow")
        st.caption("A low silhouette score means clusters overlap; this is expected for synthetic, overlapping profiles.")
