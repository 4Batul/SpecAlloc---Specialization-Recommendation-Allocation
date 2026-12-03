"""Synthetic student dataset generator.

Real university records are not available, so a synthetic dataset is created.
It does NOT represent real student performance.

How it is made
1. Each student gets a hidden "profile type" (strong in programming+maths,
   networking, databases, balanced, ...). Marks are drawn from normal
   distributions that depend on the type, clipped to 0-100.
2. CGPA (4.0 scale) is derived from the average mark plus random variation.
3. Skills and interests are sampled with probabilities that depend on the
   type, so they relate to marks without being identical to them.
4. The specialization label is the highest of four scores built from weighted
   marks, skill matches and interest matches plus random noise (see
   schema.SUBJECT_WEIGHTS). Finally ~7% of labels are replaced at random so
   classes overlap and are not perfectly separable.
Because the label rule is written by us, the Decision Tree partly relearns it.
"""
import numpy as np
import pandas as pd

from .. import config
from . import schema

# profile type -> mean marks (programming, mathematics, database, networking)
PROFILE_TYPES = {
    "prog_math":  (80, 78, 62, 58),
    "network":    (62, 58, 60, 82),
    "database":   (64, 66, 82, 60),
    "software":   (82, 62, 72, 60),
    "balanced":   (68, 68, 68, 68),
    "weak":       (52, 50, 52, 50),
}
TYPE_FOCUS = {  # which skills/interests the type tends to have
    "prog_math": (["Python Programming", "Problem Solving", "Statistics & Data Analysis"], "AI & Machine Learning"),
    "network":   (["Computer Networks", "Cyber Security Basics"], "Cyber Security"),
    "database":  (["SQL & Database Design", "Data Visualization", "Statistics & Data Analysis"], "Data Analysis"),
    "software":  (["Python Programming", "Web Development", "SQL & Database Design"], "Software Development"),
    "balanced":  ([], None),
    "weak":      ([], None),
}
TYPE_PROBS = [0.20, 0.17, 0.17, 0.20, 0.16, 0.10]
LABEL_NOISE = 0.07


def generate_dataset(n: int = 1000, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    types = list(PROFILE_TYPES)
    drawn = rng.choice(types, size=n, p=TYPE_PROBS)
    rows = []
    for i, t in enumerate(drawn):
        means = np.array(PROFILE_TYPES[t], dtype=float)
        marks = np.clip(rng.normal(means, 9.0), 25, 100).round(0)
        avg = marks.mean()
        cgpa = float(np.clip(avg / 100 * 4.0 + rng.normal(0.0, 0.18), 1.0, 4.0).round(2))

        focus_skills, focus_interest = TYPE_FOCUS[t]
        skills = []
        for s in config.SKILLS:
            p = 0.72 if s in focus_skills else 0.22
            if rng.random() < p:
                skills.append(s)
        interests = []
        for it in config.INTERESTS:
            p = 0.70 if it == focus_interest else 0.18
            if rng.random() < p:
                interests.append(it)
        if not interests:
            interests = [str(rng.choice(config.INTERESTS))]

        rows.append({
            "student_id": f"SYN{i + 1:04d}",
            "cgpa": cgpa,
            "programming_marks": marks[0], "mathematics_marks": marks[1],
            "database_marks": marks[2], "networking_marks": marks[3],
            "skills": "|".join(skills), "interests": "|".join(interests),
        })
    df = pd.DataFrame(rows)
    df["specialization_label"] = _assign_labels(df, rng)
    df["preferred_specialization"] = _assign_preferences(df, rng)
    return df


def _scores(df: pd.DataFrame, rng) -> np.ndarray:
    scores = np.zeros((len(df), len(schema.SPECS)))
    skills = df["skills"].str.split("|")
    interests = df["interests"].str.split("|")
    for j, spec in enumerate(schema.SPECS):
        w = schema.SUBJECT_WEIGHTS[spec]
        marks_part = sum(w[k] * df[f"{k}_marks"] for k in schema.SUBJECT_KEYS) / 100.0
        skill_part = skills.apply(lambda lst: sum(s in lst for s in schema.SKILL_MATCH[spec]))
        interest_part = interests.apply(lambda lst: schema.INTEREST_MATCH[spec] in lst)
        scores[:, j] = marks_part + 0.08 * skill_part + 0.15 * interest_part
    scores += rng.normal(0, 0.05, size=scores.shape)
    return scores


def _assign_labels(df: pd.DataFrame, rng) -> np.ndarray:
    best = _scores(df, rng).argmax(axis=1)
    labels = np.array(schema.SPECS)[best]
    flip = rng.random(len(df)) < LABEL_NOISE
    labels[flip] = rng.choice(schema.SPECS, size=int(flip.sum()))
    return labels


def _assign_preferences(df: pd.DataFrame, rng) -> np.ndarray:
    """Students' own choice: matches the label ~60% of the time."""
    prefs = df["specialization_label"].to_numpy().copy()
    other = rng.random(len(df)) > 0.60
    prefs[other] = rng.choice(schema.SPECS, size=int(other.sum()))
    return prefs


def dataset_to_features(df: pd.DataFrame) -> pd.DataFrame:
    """Convert the raw dataset (pipe-separated skills) to model features."""
    out = pd.DataFrame(index=df.index)
    out["cgpa"] = df["cgpa"].astype(float)
    for col in schema.MARK_COLS:
        out[col] = df[col].astype(float)
    skills = df["skills"].str.split("|")
    interests = df["interests"].str.split("|")
    for s in config.SKILLS:
        out["skill_" + s] = skills.apply(lambda lst, s=s: int(s in lst))
    for it in config.INTERESTS:
        out["interest_" + it] = interests.apply(lambda lst, it=it: int(it in lst))
    return out[schema.FEATURE_COLUMNS]


def validate_dataset(df: pd.DataFrame) -> dict:
    """Basic cleaning checks reported in the training log."""
    return {
        "rows": int(len(df)),
        "missing_values": int(df.isna().sum().sum()),
        "duplicate_ids": int(df["student_id"].duplicated().sum()),
        "marks_in_range": bool(df[schema.MARK_COLS].apply(lambda c: c.between(0, 100)).all().all()),
        "cgpa_in_range": bool(df["cgpa"].between(0, 4).all()),
        "class_distribution": df["specialization_label"].value_counts().to_dict(),
    }
