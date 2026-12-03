"""Inference: recommendation (Feature 1), cluster assignment (Feature 3) and
explanations (Feature 4). Models are trained offline and loaded here once."""
import json
from functools import lru_cache
from typing import Dict, List

import joblib
import numpy as np
import pandas as pd

from .. import config
from . import schema, train


class ModelNotTrained(RuntimeError):
    pass


@lru_cache(maxsize=4)
def _load(path_str: str):
    return joblib.load(path_str)


def clear_cache() -> None:
    _load.cache_clear()


def _tree_bundle() -> dict:
    p = config.models_dir() / train.MODEL_FILE
    if not p.exists():
        raise ModelNotTrained("Models not found. Run `python scripts/train_model.py` first.")
    return _load(str(p))


def _cluster_bundle() -> dict:
    p = config.models_dir() / train.CLUSTER_FILE
    if not p.exists():
        raise ModelNotTrained("Models not found. Run `python scripts/train_model.py` first.")
    return _load(str(p))


def load_metrics() -> dict:
    p = config.models_dir() / train.METRICS_FILE
    if not p.exists():
        raise ModelNotTrained("Training metrics not found.")
    return json.loads(p.read_text())


def models_ready() -> bool:
    d = config.models_dir()
    return all((d / f).exists() for f in (train.MODEL_FILE, train.CLUSTER_FILE, train.METRICS_FILE))


# ------------------------------------------------------- recommendation
def recommend(profile: dict, top_n: int = 3) -> List[dict]:
    """Top-N specializations with the model's probability score."""
    errors = schema.validate_profile(profile)
    if errors:
        raise ValueError("; ".join(errors))
    b = _tree_bundle()
    feat = schema.profile_to_features(profile)[b["feature_columns"]]
    proba = b["tree"].predict_proba(feat)[0]
    order = np.argsort(-proba)[:top_n]
    return [{"rank": i + 1, "specialization": str(b["classes"][j]),
             "score": float(proba[j])} for i, j in enumerate(order)]


# --------------------------------------------------------------- cluster
def assign_cluster(profile: dict) -> dict:
    cb = _cluster_bundle()
    feat = schema.profile_to_features(profile)
    cf = schema.features_to_cluster_frame(feat)[cb["columns"]]
    cid = int(cb["kmeans"].predict(cb["scaler"].transform(cf))[0])
    info = dict(cb["info"][cid])
    info["student_values"] = {k: float(v) for k, v in cf.iloc[0].items()}
    return info


# ---------------------------------------------------------- explanation
def _sentence(feature: str, left: bool, value: float, thr: float) -> str:
    label = schema.FEATURE_LABELS.get(feature, feature)
    if feature.startswith("skill_"):
        name = feature[len("skill_"):]
        return f"You {'did not select' if left else 'selected'} the skill \"{name}\"."
    if feature.startswith("interest_"):
        name = feature[len("interest_"):]
        return f"You {'did not select' if left else 'selected'} the interest \"{name}\"."
    shown = f"{value:.2f}" if feature == "cgpa" else f"{value:g}"
    cmp_ = "is at most" if left else "is above"
    thr_s = f"{thr:.2f}" if feature == "cgpa" else f"{thr:.1f}"
    return f"{label} ({shown}) {cmp_} {thr_s}."


def decision_path(profile: dict) -> List[dict]:
    b = _tree_bundle()
    tree = b["tree"]
    frame = schema.profile_to_features(profile)[b["feature_columns"]]
    X = frame.values.astype(np.float32)
    node_idx = tree.decision_path(frame.astype(np.float32)).indices
    t = tree.tree_
    steps = []
    for node in node_idx:
        if t.children_left[node] == t.children_right[node]:  # leaf
            continue
        f = b["feature_columns"][t.feature[node]]
        thr = float(t.threshold[node])
        val = float(X[0, t.feature[node]])
        left = val <= thr
        steps.append({"feature": f, "op": "<=" if left else ">", "threshold": thr,
                      "value": val, "text": _sentence(f, left, val, thr)})
    return steps


def verify_path(steps: List[dict]) -> bool:
    """True when every condition shown in an explanation is true for the student."""
    for s in steps:
        v32, t32 = np.float32(s["value"]), np.float32(s["threshold"])
        if s["op"] == "<=" and not v32 <= t32:
            return False
        if s["op"] == ">" and not v32 > t32:
            return False
    return True


def _strengths(profile: dict, spec: str, b: dict) -> List[dict]:
    out = []
    weights = schema.SUBJECT_WEIGHTS[spec]
    for k in schema.SUBJECT_KEYS:
        col = f"{k}_marks"
        val = float(profile["marks"][k])
        mean, std = b["feature_means"][col], b["feature_stds"][col]
        z = (val - mean) / std
        out.append({"subject": config.SUBJECTS[k], "key": k, "value": val,
                    "batch_average": float(mean), "z": float(z),
                    "relevance": weights[k], "is_strength": bool(z > 0.3)})
    out.sort(key=lambda d: -d["relevance"])
    return out


def _reasons_for(profile: dict, spec: str, b: dict) -> List[str]:
    reasons = []
    for s in _strengths(profile, spec, b)[:2]:
        diff = s["value"] - s["batch_average"]
        reasons.append(f"{s['subject']} marks are {abs(diff):.0f} "
                       f"{'above' if diff >= 0 else 'below'} the batch average "
                       f"and this subject is a key requirement for this specialization.")
    skills = [s for s in schema.SKILL_MATCH[spec] if s in profile.get("skills", [])]
    if skills:
        reasons.append("Matching skills: " + ", ".join(skills) + ".")
    if schema.INTEREST_MATCH[spec] in profile.get("interests", []):
        reasons.append(f"You selected the interest \"{schema.INTEREST_MATCH[spec]}\".")
    return reasons


def explain(profile: dict, recommendations: List[dict] = None) -> dict:
    """Plain-language explanation for the recommendation (XAI).

    Parts: (1) exact decision path of the Decision Tree for this student,
    (2) academic strengths compared with the batch, (3) reasons for the
    alternative specializations, (4) global feature importance.
    """
    b = _tree_bundle()
    recs = recommendations or recommend(profile)
    top = recs[0]["specialization"]
    steps = decision_path(profile)
    importance = load_metrics()["decision_tree"]["feature_importance"]
    imp = [{"feature": schema.FEATURE_LABELS.get(k, k), "importance": float(v)}
           for k, v in list(importance.items())[:8]]

    summary_strengths = [s for s in _strengths(profile, top, b) if s["is_strength"]][:2]
    if summary_strengths:
        names = " and ".join(s["subject"] for s in summary_strengths)
        summary = (f"{top} is the best match because your {names} "
                   f"result{'s' if len(summary_strengths) > 1 else ''} stand out and are "
                   f"important for this specialization.")
    else:
        summary = (f"{top} received the highest score from the model based on the "
                   f"combination of your marks, skills and interests.")
    return {
        "top_specialization": top,
        "summary": summary,
        "decision_path": steps,
        "path_verified": verify_path(steps),
        "strengths": _strengths(profile, top, b),
        "alternatives": [{"specialization": r["specialization"], "score": r["score"],
                          "reasons": _reasons_for(profile, r["specialization"], b)}
                         for r in recs],
        "feature_importance": imp,
        "disclaimer": ("This is an advisory result from a model trained on a synthetic "
                       "dataset. It explains the model's behaviour; it does not guarantee "
                       "that the recommendation is right for you."),
    }


def full_recommendation(profile: dict) -> dict:
    recs = recommend(profile)
    return {"recommendations": recs, "cluster": assign_cluster(profile),
            "explanation": explain(profile, recs)}


# ---------------------------------------------------------- batch helpers
def predict_batch(profiles: List[dict]) -> pd.DataFrame:
    """Top recommendation and cluster for many students (used by analytics)."""
    if not profiles:
        return pd.DataFrame(columns=["top_recommendation", "top_score", "cluster_id", "cluster_name"])
    b, cb = _tree_bundle(), _cluster_bundle()
    feat = pd.concat([schema.profile_to_features(p) for p in profiles], ignore_index=True)
    feat = feat[b["feature_columns"]]
    proba = b["tree"].predict_proba(feat)
    idx = proba.argmax(axis=1)
    cf = schema.features_to_cluster_frame(feat)[cb["columns"]]
    cid = cb["kmeans"].predict(cb["scaler"].transform(cf))
    return pd.DataFrame({
        "top_recommendation": [str(b["classes"][i]) for i in idx],
        "top_score": proba.max(axis=1),
        "cluster_id": cid.astype(int),
        "cluster_name": [cb["info"][int(c)]["name"] for c in cid],
    })
