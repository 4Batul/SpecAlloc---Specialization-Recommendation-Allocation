import numpy as np
import pytest

from specsys import config
from specsys.ml import data_gen, inference, schema, train


def profile(cgpa=3.2, p=75, m=70, d=65, n=60, skills=(), interests=()):
    return {"cgpa": cgpa, "marks": {"programming": p, "mathematics": m, "database": d, "networking": n},
            "skills": list(skills), "interests": list(interests)}


class TestDataset:
    def test_dataset_valid(self):
        df = data_gen.generate_dataset(500, seed=1)
        chk = data_gen.validate_dataset(df)
        assert chk["missing_values"] == 0 and chk["duplicate_ids"] == 0
        assert chk["marks_in_range"] and chk["cgpa_in_range"]
        assert set(df.specialization_label) == set(config.SPECIALIZATIONS)

    def test_dataset_reproducible(self):
        a, b = data_gen.generate_dataset(100, seed=3), data_gen.generate_dataset(100, seed=3)
        assert a.equals(b)

    def test_labels_are_not_perfectly_separable(self):
        # ~7% label noise means a perfect score on the rule alone is impossible
        df = data_gen.generate_dataset(2000, seed=5)
        assert df.specialization_label.value_counts(normalize=True).max() < 0.5

    def test_features_shape(self):
        df = data_gen.generate_dataset(50, seed=2)
        X = data_gen.dataset_to_features(df)
        assert list(X.columns) == schema.FEATURE_COLUMNS
        assert set(np.unique(X.drop(columns=schema.MARK_COLS + ["cgpa"]).values)) <= {0, 1}


class TestTraining:
    def test_metrics_and_split(self, models_dir):
        m = inference.load_metrics()["decision_tree"]
        assert m["train_size"] + m["test_size"] == 600
        assert abs(m["test_size"] / 600 - 0.2) < 0.01
        assert m["test_accuracy"] > m["baseline_majority_accuracy"]
        assert m["top3_accuracy"] >= m["test_accuracy"]
        assert len(m["confusion_matrix"]) == 4
        assert set(m["per_class"]) == set(config.SPECIALIZATIONS)

    def test_kmeans_k_in_expected_range(self, models_dir):
        k = inference.load_metrics()["kmeans"]
        assert 3 <= k["k"] <= 5 and len(k["elbow"]) == 7
        assert sum(c["size"] for c in k["clusters"]) == 600


class TestRecommendation:
    def test_top3_sorted_and_valid(self, models_dir):
        r = inference.recommend(profile(skills=["Python Programming"], interests=["AI & Machine Learning"]))
        assert len(r) == 3 and [x["rank"] for x in r] == [1, 2, 3]
        scores = [x["score"] for x in r]
        assert scores == sorted(scores, reverse=True) and sum(scores) <= 1.0001
        assert all(x["specialization"] in config.SPECIALIZATIONS for x in r)
        assert len({x["specialization"] for x in r}) == 3

    def test_clear_profiles_get_sensible_results(self, models_dir):
        net = profile(2.9, 55, 50, 58, 92, ["Computer Networks", "Cyber Security Basics"], ["Cyber Security"])
        assert inference.recommend(net)[0]["specialization"] == "Cyber Security"
        ai = profile(3.7, 90, 92, 60, 55, ["Python Programming", "Problem Solving"], ["AI & Machine Learning"])
        assert inference.recommend(ai)[0]["specialization"] == "Artificial Intelligence"

    @pytest.mark.parametrize("bad", [{"cgpa": 5, "marks": profile()["marks"]},
                                      {"cgpa": 3, "marks": {"programming": 120, "mathematics": 1, "database": 1, "networking": 1}},
                                      {"cgpa": 3, "marks": {"programming": 50}}])
    def test_invalid_input_rejected(self, models_dir, bad):
        with pytest.raises(ValueError):
            inference.recommend({**bad, "skills": [], "interests": []})


class TestExplanation:
    def test_every_condition_is_true_for_the_student(self, models_dir):
        rng = np.random.default_rng(0)
        for _ in range(80):
            p = profile(round(rng.uniform(1.5, 4), 2), *rng.integers(30, 100, 4).tolist(),
                        skills=list(rng.choice(config.SKILLS, size=rng.integers(0, 5), replace=False)),
                        interests=list(rng.choice(config.INTERESTS, size=rng.integers(1, 3), replace=False)))
            e = inference.explain(p)
            assert e["path_verified"] and len(e["decision_path"]) >= 1

    def test_explanation_content(self, models_dir):
        e = inference.explain(profile(3.6, 90, 88, 50, 50, ["Python Programming"], ["AI & Machine Learning"]))
        assert e["summary"] and len(e["alternatives"]) == 3 and e["feature_importance"]
        assert all(set(s) >= {"subject", "value", "batch_average", "is_strength"} for s in e["strengths"])
        assert "synthetic" in e["disclaimer"].lower()

    def test_cluster_assignment(self, models_dir):
        c = inference.assign_cluster(profile())
        assert c["name"] and c["typical_specialization"] in config.SPECIALIZATIONS

    def test_batch_matches_single(self, models_dir):
        ps = [profile(3.0, 60, 70, 80, 55), profile(3.8, 92, 90, 70, 60)]
        b = inference.predict_batch(ps)
        for i, p in enumerate(ps):
            assert b.loc[i, "top_recommendation"] == inference.recommend(p)[0]["specialization"]
