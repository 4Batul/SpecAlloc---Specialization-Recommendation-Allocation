"""Generate the synthetic dataset, train the Decision Tree and K-Means models
and write evaluation metrics to models/metrics.json."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from specsys import config  # noqa: E402
from specsys.ml import train  # noqa: E402


def main() -> None:
    out_csv = config.BASE_DIR / "data" / "synthetic_students.csv"
    out_csv.parent.mkdir(exist_ok=True)
    m = train.train_all(n=1000, seed=42, save_dataset=str(out_csv))
    t, k = m["decision_tree"], m["kmeans"]
    print("Dataset checks :", m["dataset"])
    print(f"Decision Tree  : test accuracy {t['test_accuracy']:.3f} | macro F1 {t['macro_f1']:.3f} | "
          f"top-3 accuracy {t['top3_accuracy']:.3f} | baseline {t['baseline_majority_accuracy']:.3f}")
    print(f"                 train accuracy {t['train_accuracy']:.3f} | best params {t['best_params']}")
    print(f"K-Means        : k={k['k']} silhouette={k['silhouette']:.3f}")
    print("Note: synthetic data - these numbers demonstrate the method, not real-world accuracy.")
    print("Saved to", config.models_dir())


if __name__ == "__main__":
    main()
