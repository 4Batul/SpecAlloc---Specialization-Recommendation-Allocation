"""Training pipeline: Decision Tree (Features 1-2) and K-Means (Feature 3).

Run with:  python scripts/train_model.py
Evaluation is honest: metrics come from a held-out stratified test set and
are reported as obtained. The data is synthetic, so the numbers show that the
method works, not how it would perform on real students.
"""
import json
from typing import Optional

import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import (accuracy_score, confusion_matrix, precision_recall_fscore_support,
                             silhouette_score)
from sklearn.model_selection import GridSearchCV, StratifiedKFold, train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

from .. import config
from . import data_gen, schema

MODEL_FILE = "decision_tree.joblib"
CLUSTER_FILE = "kmeans.joblib"
METRICS_FILE = "metrics.json"
SEED = 42


def train_decision_tree(X: pd.DataFrame, y: pd.Series, seed: int = SEED) -> dict:
    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=0.20, stratify=y, random_state=seed)

    grid = {
        "max_depth": [3, 4, 5, 6, 7, 8],
        "min_samples_leaf": [5, 10, 20],
        "criterion": ["gini", "entropy"],
    }
    search = GridSearchCV(
        DecisionTreeClassifier(random_state=seed),
        grid, cv=StratifiedKFold(5, shuffle=True, random_state=seed),
        scoring="f1_macro", n_jobs=1,
    )
    search.fit(X_tr, y_tr)  # tuning uses the training set only
    tree = search.best_estimator_

    pred = tree.predict(X_te)
    classes = list(tree.classes_)
    prec, rec, f1, sup = precision_recall_fscore_support(
        y_te, pred, labels=classes, zero_division=0)
    macro = precision_recall_fscore_support(y_te, pred, average="macro", zero_division=0)
    proba = tree.predict_proba(X_te)
    top3 = np.argsort(-proba, axis=1)[:, :3]
    class_arr = np.array(classes)
    top3_acc = float(np.mean([y_te.iloc[i] in class_arr[top3[i]] for i in range(len(y_te))]))
    majority = y_tr.value_counts().idxmax()

    metrics = {
        "test_accuracy": float(accuracy_score(y_te, pred)),
        "train_accuracy": float(accuracy_score(y_tr, tree.predict(X_tr))),
        "baseline_majority_accuracy": float(np.mean(y_te == majority)),
        "top3_accuracy": top3_acc,
        "macro_precision": float(macro[0]), "macro_recall": float(macro[1]),
        "macro_f1": float(macro[2]),
        "per_class": {c: {"precision": float(prec[i]), "recall": float(rec[i]),
                          "f1": float(f1[i]), "support": int(sup[i])}
                      for i, c in enumerate(classes)},
        "confusion_matrix": confusion_matrix(y_te, pred, labels=classes).tolist(),
        "classes": classes,
        "cv_best_macro_f1": float(search.best_score_),
        "best_params": {k: (v if not isinstance(v, np.generic) else v.item())
                        for k, v in search.best_params_.items()},
        "train_size": int(len(X_tr)), "test_size": int(len(X_te)),
        "tree_depth": int(tree.get_depth()), "tree_leaves": int(tree.get_n_leaves()),
        "feature_importance": {c: float(v) for c, v in
                               sorted(zip(X.columns, tree.feature_importances_),
                                      key=lambda t: -t[1]) if v > 0},
    }
    bundle = {
        "tree": tree,
        "feature_columns": list(X.columns),
        "classes": classes,
        "feature_means": X.mean().to_dict(),
        "feature_stds": X.std(ddof=0).replace(0, 1).to_dict(),
    }
    return {"bundle": bundle, "metrics": metrics}


def _name_cluster(z: pd.Series) -> str:
    strong = [config.SUBJECTS[k] for k in schema.SUBJECT_KEYS if z[f"{k}_marks"] > 0.35]
    strong_sorted = sorted(strong, key=lambda s: -z[f"{[k for k, v in config.SUBJECTS.items() if v == s][0]}_marks"])
    if z["cgpa"] > 0.5:
        tier = "High performers"
    elif z["cgpa"] < -0.5:
        tier = "Developing foundations"
    else:
        tier = "Mid-range profile"
    if strong_sorted:
        return f"{tier}: strong in " + " & ".join(strong_sorted[:2])
    return f"{tier}: balanced across subjects"


def train_kmeans(feat: pd.DataFrame, tree_bundle: dict, seed: int = SEED) -> dict:
    cf = schema.features_to_cluster_frame(feat)
    scaler = StandardScaler().fit(cf)
    Xs = scaler.transform(cf)

    elbow = []
    for k in range(2, 9):
        km = KMeans(n_clusters=k, n_init=10, random_state=seed).fit(Xs)
        elbow.append({"k": k, "inertia": float(km.inertia_),
                      "silhouette": float(silhouette_score(Xs, km.labels_))})
    # Expected range is 3-5 clusters: pick the best silhouette inside it.
    candidates = [e for e in elbow if 3 <= e["k"] <= 5]
    best_k = max(candidates, key=lambda e: e["silhouette"])["k"]
    km = KMeans(n_clusters=best_k, n_init=10, random_state=seed).fit(Xs)

    labels = km.labels_
    overall_mean, overall_std = cf.mean(), cf.std(ddof=0).replace(0, 1)
    preds = tree_bundle["tree"].predict(feat[tree_bundle["feature_columns"]])
    info = {}
    for c in range(best_k):
        mask = labels == c
        mean = cf[mask].mean()
        z = (mean - overall_mean) / overall_std
        top_spec = pd.Series(preds[mask]).value_counts()
        info[c] = {
            "id": int(c),
            "name": _name_cluster(z),
            "size": int(mask.sum()),
            "share": float(mask.mean()),
            "mean_profile": {k: float(v) for k, v in mean.items()},
            "typical_specialization": str(top_spec.idxmax()),
            "typical_share": float(top_spec.max() / mask.sum()),
        }
    return {
        "bundle": {"scaler": scaler, "kmeans": km, "columns": schema.CLUSTER_COLUMNS,
                   "info": info, "overall_mean": overall_mean.to_dict(),
                   "overall_std": overall_std.to_dict()},
        "metrics": {"k": int(best_k), "silhouette": float(silhouette_score(Xs, labels)),
                    "inertia": float(km.inertia_), "elbow": elbow,
                    "clusters": list(info.values())},
    }


def train_all(n: int = 1000, seed: int = SEED, out_dir=None,
              save_dataset: Optional[str] = None) -> dict:
    out_dir = out_dir or config.models_dir()
    out_dir.mkdir(parents=True, exist_ok=True)

    df = data_gen.generate_dataset(n=n, seed=seed)
    checks = data_gen.validate_dataset(df)
    if save_dataset:
        df.to_csv(save_dataset, index=False)

    X = data_gen.dataset_to_features(df)
    y = df["specialization_label"]
    tree_res = train_decision_tree(X, y, seed)
    km_res = train_kmeans(X, tree_res["bundle"], seed)

    metrics = {"dataset": checks, "decision_tree": tree_res["metrics"],
               "kmeans": km_res["metrics"], "seed": seed,
               "note": "Synthetic dataset. Metrics demonstrate the method, not real-world accuracy."}
    joblib.dump(tree_res["bundle"], out_dir / MODEL_FILE)
    joblib.dump(km_res["bundle"], out_dir / CLUSTER_FILE)
    (out_dir / METRICS_FILE).write_text(json.dumps(metrics, indent=2))
    return metrics
