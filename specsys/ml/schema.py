"""Feature definitions shared by data generation, training and inference."""
from typing import Dict, List

import numpy as np
import pandas as pd

from .. import config

SPECS = config.SPECIALIZATIONS
SUBJECT_KEYS = list(config.SUBJECT_KEYS)
MARK_COLS = [f"{k}_marks" for k in SUBJECT_KEYS]
SKILL_COLS = ["skill_" + s for s in config.SKILLS]
INTEREST_COLS = ["interest_" + i for i in config.INTERESTS]
FEATURE_COLUMNS: List[str] = ["cgpa"] + MARK_COLS + SKILL_COLS + INTEREST_COLS
CLUSTER_COLUMNS: List[str] = ["cgpa"] + MARK_COLS + [f"{a}_skills" for a in SUBJECT_KEYS]

# How strongly each subject relates to each specialization. These weights are
# the documented rule used to label the synthetic data AND to pick "related
# strengths" for explanations.
SUBJECT_WEIGHTS: Dict[str, Dict[str, float]] = {
    "Artificial Intelligence": {"mathematics": 0.40, "programming": 0.35, "database": 0.15, "networking": 0.10},
    "Software Engineering":   {"programming": 0.50, "database": 0.25, "mathematics": 0.15, "networking": 0.10},
    "Cyber Security":         {"networking": 0.50, "programming": 0.20, "mathematics": 0.15, "database": 0.15},
    "Data Science":           {"mathematics": 0.35, "database": 0.35, "programming": 0.20, "networking": 0.10},
}
SKILL_MATCH: Dict[str, List[str]] = {
    "Artificial Intelligence": ["Python Programming", "Problem Solving", "Statistics & Data Analysis"],
    "Software Engineering":   ["Python Programming", "Web Development", "SQL & Database Design"],
    "Cyber Security":         ["Computer Networks", "Cyber Security Basics", "Problem Solving"],
    "Data Science":           ["Statistics & Data Analysis", "SQL & Database Design", "Data Visualization"],
}
INTEREST_MATCH: Dict[str, str] = {
    "Artificial Intelligence": "AI & Machine Learning",
    "Software Engineering": "Software Development",
    "Cyber Security": "Cyber Security",
    "Data Science": "Data Analysis",
}

FEATURE_LABELS: Dict[str, str] = {"cgpa": "CGPA"}
for k, v in config.SUBJECTS.items():
    FEATURE_LABELS[f"{k}_marks"] = f"{v} marks"
for s in config.SKILLS:
    FEATURE_LABELS["skill_" + s] = f"Skill: {s}"
for i in config.INTERESTS:
    FEATURE_LABELS["interest_" + i] = f"Interest: {i}"


def profile_to_features(profile: dict) -> pd.DataFrame:
    """Turn a student profile dict into a one-row feature frame.

    profile needs: cgpa, marks{programming,...}, skills[list], interests[list].
    """
    row = {"cgpa": float(profile["cgpa"])}
    for k in SUBJECT_KEYS:
        row[f"{k}_marks"] = float(profile["marks"][k])
    skills = set(profile.get("skills", []))
    interests = set(profile.get("interests", []))
    for s in config.SKILLS:
        row["skill_" + s] = 1 if s in skills else 0
    for i in config.INTERESTS:
        row["interest_" + i] = 1 if i in interests else 0
    return pd.DataFrame([row], columns=FEATURE_COLUMNS)


def features_to_cluster_frame(feat: pd.DataFrame) -> pd.DataFrame:
    """Add the four skill-area counts used by K-Means."""
    out = feat[["cgpa"] + MARK_COLS].copy()
    for area, skills in config.SKILL_AREAS.items():
        out[f"{area}_skills"] = feat[["skill_" + s for s in skills]].sum(axis=1)
    return out[CLUSTER_COLUMNS]


def validate_profile(profile: dict) -> List[str]:
    errors = []
    try:
        cg = float(profile["cgpa"])
        if not 0 <= cg <= config.CGPA_MAX:
            errors.append(f"CGPA must be between 0 and {config.CGPA_MAX}.")
    except (KeyError, TypeError, ValueError):
        errors.append("CGPA is missing or invalid.")
    for k in SUBJECT_KEYS:
        try:
            m = float(profile["marks"][k])
            if not 0 <= m <= 100 or np.isnan(m):
                errors.append(f"{config.SUBJECTS[k]} marks must be between 0 and 100.")
        except (KeyError, TypeError, ValueError):
            errors.append(f"{config.SUBJECTS[k]} marks are missing or invalid.")
    return errors
