"""Reusable UI building blocks: cards, KPI tiles, Plotly charts and the shared
recommendation view used by students and faculty."""
import html
from typing import Dict, List, Optional

import plotly.graph_objects as go
import streamlit as st

from .. import config
from . import theme

esc = html.escape

_LAYOUT = dict(
    template="plotly_white",
    font=dict(family="Inter, Segoe UI, sans-serif", size=13, color=theme.NAVY),
    margin=dict(l=10, r=10, t=40, b=10),
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    colorway=theme.PALETTE,
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
)


def _style(fig: go.Figure, title: str = "", height: int = 340) -> go.Figure:
    fig.update_layout(title=dict(text=title, x=0, font=dict(size=15)), height=height, **_LAYOUT)
    return fig


# ------------------------------------------------------------ layout bits
def page_header(title: str, subtitle: str = "") -> None:
    st.markdown(f'<div class="page-header"><h1>{esc(title)}</h1>'
                f'{f"<p>{esc(subtitle)}</p>" if subtitle else ""}</div>', unsafe_allow_html=True)


def kpi(label: str, value, sub: str = "", color: str = theme.BLUE) -> str:
    return (f'<div class="kpi" style="border-left-color:{color}"><div class="label">{esc(str(label))}</div>'
            f'<div class="value">{esc(str(value))}</div><div class="sub">{esc(str(sub))}</div></div>')


def kpi_row(items: List[tuple]) -> None:
    cols = st.columns(len(items))
    for col, it in zip(cols, items):
        label, value = it[0], it[1]
        sub = it[2] if len(it) > 2 else ""
        color = it[3] if len(it) > 3 else theme.BLUE
        col.markdown(kpi(label, value, sub, color), unsafe_allow_html=True)
    st.markdown("<div style='height:.6rem'></div>", unsafe_allow_html=True)


def badge(text: str, kind: str = "info") -> str:
    return f'<span class="badge {kind}">{esc(str(text))}</span>'


def callout(kind: str, title: str, body: str = "") -> None:
    st.markdown(f'<div class="callout {kind}"><div class="t">{esc(title)}</div>{esc(body)}</div>',
                unsafe_allow_html=True)


def steps(items: List[tuple]) -> None:
    """items: [(title, done_bool)]"""
    parts = []
    for i, (title, done) in enumerate(items, start=1):
        cls = "done" if done else "todo"
        mark = "Done" if done else "Pending"
        parts.append(f'<div class="step {cls}"><div class="n">STEP {i} · {mark}</div>'
                     f'<div class="s">{esc(title)}</div></div>')
    st.markdown(f'<div class="steps">{"".join(parts)}</div>', unsafe_allow_html=True)


def score_bar(score: float, color: str) -> str:
    pct = max(0, min(100, round(score * 100)))
    return f'<div class="bar"><span style="width:{pct}%;background:{color}"></span></div>'


def flash(kind: str, message: str) -> None:
    st.session_state.setdefault("flash", []).append((kind, message))


def show_flash() -> None:
    for kind, msg in st.session_state.pop("flash", []):
        {"ok": st.success, "warn": st.warning, "bad": st.error}.get(kind, st.info)(msg)


# ----------------------------------------------------------------- charts
def fig_marks_vs_avg(strengths: List[dict], title: str = "Your marks vs batch average") -> go.Figure:
    names = [s["subject"] for s in strengths]
    fig = go.Figure()
    fig.add_bar(name="You", x=names, y=[s["value"] for s in strengths], marker_color=theme.BLUE,
                text=[f"{s['value']:.0f}" for s in strengths], textposition="outside")
    fig.add_bar(name="Batch average", x=names, y=[s["batch_average"] for s in strengths],
                marker_color="#B8C4D6", text=[f"{s['batch_average']:.0f}" for s in strengths],
                textposition="outside")
    fig.update_layout(barmode="group", yaxis=dict(range=[0, 110], title="Marks"))
    return _style(fig, title)


def fig_radar(values: Dict[str, float], reference: Optional[Dict[str, float]] = None,
              ref_name: str = "Batch average", title: str = "Subject profile") -> go.Figure:
    cats = list(values)
    fig = go.Figure()
    fig.add_trace(go.Scatterpolar(r=list(values.values()) + [list(values.values())[0]],
                                  theta=cats + [cats[0]], fill="toself", name="You",
                                  line=dict(color=theme.BLUE)))
    if reference:
        fig.add_trace(go.Scatterpolar(r=[reference[c] for c in cats] + [reference[cats[0]]],
                                      theta=cats + [cats[0]], name=ref_name,
                                      line=dict(color=theme.AMBER, dash="dot")))
    fig.update_layout(polar=dict(radialaxis=dict(visible=True, range=[0, 100])))
    return _style(fig, title)


def fig_donut(labels: List[str], values: List[float], title: str = "", colors: Optional[List[str]] = None) -> go.Figure:
    fig = go.Figure(go.Pie(labels=labels, values=values, hole=0.58, sort=False,
                           marker=dict(colors=colors or theme.PALETTE[:len(labels)]),
                           textinfo="percent"))
    fig.update_layout(legend=dict(orientation="v", x=1.02, y=0.5))
    return _style(fig, title, height=320)


def fig_bar(x: List[str], series: Dict[str, List[float]], title: str = "", colors: Optional[List[str]] = None,
            barmode: str = "group", height: int = 340, y_title: str = "") -> go.Figure:
    fig = go.Figure()
    for i, (name, ys) in enumerate(series.items()):
        c = (colors or theme.PALETTE)[i % len(colors or theme.PALETTE)]
        fig.add_bar(name=name, x=x, y=ys, marker_color=c)
    fig.update_layout(barmode=barmode, yaxis=dict(title=y_title))
    return _style(fig, title, height)


def fig_hbar(labels: List[str], values: List[float], title: str = "", color: str = theme.BLUE,
             height: int = 340) -> go.Figure:
    order = list(reversed(range(len(labels))))
    fig = go.Figure(go.Bar(x=[values[i] for i in order], y=[labels[i] for i in order],
                           orientation="h", marker_color=color,
                           text=[f"{values[i]:.2f}" for i in order], textposition="outside"))
    fig.update_layout(xaxis=dict(range=[0, max(values) * 1.25 if values else 1]))
    return _style(fig, title, height)


def fig_hist(values: List[float], title: str, nbins: int = 14, color: str = theme.BLUE, x_title: str = "") -> go.Figure:
    fig = go.Figure(go.Histogram(x=values, nbinsx=nbins, marker_color=color))
    fig.update_layout(xaxis=dict(title=x_title), yaxis=dict(title="Students"), bargap=0.05)
    return _style(fig, title, 300)


def fig_confusion(cm: List[List[int]], classes: List[str]) -> go.Figure:
    short = [c.replace("Artificial Intelligence", "AI").replace("Software Engineering", "SE")
              .replace("Cyber Security", "CS").replace("Data Science", "DS") for c in classes]
    fig = go.Figure(go.Heatmap(z=cm, x=short, y=short, colorscale="Blues", text=cm,
                               texttemplate="%{text}", showscale=False))
    fig.update_layout(xaxis=dict(title="Predicted"), yaxis=dict(title="Actual", autorange="reversed"))
    return _style(fig, "Confusion matrix (test set)", 340)


def fig_elbow(elbow: List[dict], chosen_k: int) -> go.Figure:
    ks = [e["k"] for e in elbow]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=ks, y=[e["inertia"] for e in elbow], mode="lines+markers",
                             name="Inertia (elbow)", line=dict(color=theme.BLUE)))
    fig.add_trace(go.Scatter(x=ks, y=[e["silhouette"] for e in elbow], mode="lines+markers",
                             name="Silhouette", yaxis="y2", line=dict(color=theme.AMBER)))
    fig.update_layout(xaxis=dict(title="k (number of clusters)", dtick=1),
                      yaxis=dict(title="Inertia"),
                      yaxis2=dict(title="Silhouette", overlaying="y", side="right", showgrid=False))
    fig.add_vline(x=chosen_k, line_dash="dash", line_color=theme.GREEN,
                  annotation_text=f"chosen k={chosen_k}")
    return _style(fig, "Choosing k: elbow and silhouette", 340)


def fig_scatter(df, x: str, y: str, color: str, title: str, hover: str = "student_id") -> go.Figure:
    fig = go.Figure()
    for i, (name, g) in enumerate(df.groupby(color)):
        fig.add_trace(go.Scatter(x=g[x], y=g[y], mode="markers", name=name, text=g[hover],
                                 marker=dict(size=9, color=theme.PALETTE[i % len(theme.PALETTE)],
                                             opacity=.8)))
    fig.update_layout(xaxis=dict(title="Component 1"), yaxis=dict(title="Component 2"),
                      legend=dict(orientation="v", x=1.02, y=1))
    return _style(fig, title, 380)


# ------------------------------------------------ recommendation display
def render_recommendation(rec: dict, key: str = "rec") -> None:
    """Shared by the student and faculty views. `rec` comes from
    services.recommendations.get_recommendation."""
    recs = rec["recommendations"]
    expl = rec["explanation"]
    cluster = rec["cluster"]

    cols = st.columns(len(recs))
    for i, (col, r) in enumerate(zip(cols, recs)):
        color = theme.spec_color(r["specialization"])
        reasons = expl["alternatives"][i]["reasons"][:2]
        lis = "".join(f"<li>{esc(t)}</li>" for t in reasons)
        top = " top" if i == 0 else ""
        label = "BEST MATCH" if i == 0 else f"OPTION {r['rank']}"
        col.markdown(
            f'<div class="rec-card{top}"><span class="rec-rank" style="background:{color}">{label}</span>'
            f'<div class="rec-name">{esc(r["specialization"])}</div>{score_bar(r["score"], color)}'
            f'<div class="rec-score">Model score: <b>{r["score"] * 100:.0f}%</b></div><ul>{lis}</ul></div>',
            unsafe_allow_html=True)
    st.markdown("<div style='height:.8rem'></div>", unsafe_allow_html=True)
    st.caption("Scores are the Decision Tree's class probabilities. They are advisory, not guarantees, "
               "and do not decide the final allocation.")

    t1, t2, t3, t4 = st.tabs(["Why this recommendation", "Your strengths", "Model insights", "Your peer group"])
    with t1:
        callout("info", "Summary", expl["summary"])
        st.markdown("**Rules the model applied to your profile** (Decision Tree path)")
        parts = [f'<div class="pathstep"><div class="no">{i}</div><div>{esc(s["text"])}</div></div>'
                 for i, s in enumerate(expl["decision_path"], start=1)]
        st.markdown("".join(parts), unsafe_allow_html=True)
        st.caption("All conditions above were checked against your data: "
                   + ("verified." if expl.get("path_verified") else "verification failed."))
        with st.expander("Why not the other options?"):
            for alt in expl["alternatives"][1:]:
                st.markdown(f"**{alt['specialization']}** ({alt['score'] * 100:.0f}%)")
                for t in alt["reasons"] or ["No strong matching signals in your profile."]:
                    st.markdown(f"- {t}")
        st.caption(expl["disclaimer"])
    with t2:
        c1, c2 = st.columns(2)
        c1.plotly_chart(fig_marks_vs_avg(expl["strengths"]), key=f"{key}_bar")
        c2.plotly_chart(fig_radar({s["subject"]: s["value"] for s in expl["strengths"]},
                                  {s["subject"]: s["batch_average"] for s in expl["strengths"]}),
                        key=f"{key}_radar")
        rows = [f"- **{s['subject']}**: {s['value']:.0f} (batch average {s['batch_average']:.0f}), "
                f"importance for {expl['top_specialization']}: {s['relevance'] * 100:.0f}% "
                + ("— **strength**" if s["is_strength"] else "") for s in expl["strengths"]]
        st.markdown("\n".join(rows))
    with t3:
        imp = expl["feature_importance"]
        st.plotly_chart(fig_hbar([d["feature"] for d in imp], [d["importance"] for d in imp],
                                 "What matters most to the model overall"), key=f"{key}_imp")
        st.caption("Feature importance shows how much each attribute reduced uncertainty in the trained "
                   "Decision Tree across all students. It describes the model, not any single person.")
    with t4:
        c1, c2 = st.columns([1, 1.2])
        with c1:
            st.markdown(f"**{esc(cluster['name'])}**")
            share_txt = "%.0f%% of students" % (cluster["share"] * 100)
            cluster_txt = "Cluster %d" % (cluster["id"] + 1)
            st.markdown(badge(share_txt, "info") + " " + badge(cluster_txt, "muted"),
                        unsafe_allow_html=True)
            st.markdown(f"Students in this group are most often recommended **{cluster['typical_specialization']}** "
                        f"({cluster['typical_share'] * 100:.0f}% of the group).")
            st.caption("K-Means groups students with similar CGPA, marks and skills. Groups are descriptive; "
                       "they do not change your recommendation or allocation.")
        with c2:
            subj = {config.SUBJECTS[k]: cluster["student_values"][f"{k}_marks"] for k in config.SUBJECT_KEYS}
            ref = {config.SUBJECTS[k]: cluster["mean_profile"][f"{k}_marks"] for k in config.SUBJECT_KEYS}
            st.plotly_chart(fig_radar(subj, ref, "Group average", "You vs your peer group"), key=f"{key}_cl")
