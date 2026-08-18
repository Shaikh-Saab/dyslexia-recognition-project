"""Builds the before/after comparison between the original (potentially-leaky)
evaluation and the new leakage-controlled evaluation.

Run from backend/ with the venv active:
    python -m ml.analysis.compare_baselines

Output:
    results/leakage_free_evaluation/before_after_comparison.json
"""

import json
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]

_METRICS = ["accuracy", "precision", "recall", "f1_score", "roc_auc"]


def main() -> None:
    with open(_REPO_ROOT / "results" / "evaluation" / "test_metrics.json", encoding="utf-8") as f:
        old = json.load(f)
    with open(_REPO_ROOT / "results" / "leakage_free_evaluation" / "test_metrics.json", encoding="utf-8") as f:
        new = json.load(f)

    comparison = {
        "original_split": {
            "label": "Original split -- potentially affected by cross-split near-duplicate leakage",
            "checkpoint": old["checkpoint_used"],
            "test_set_size": old["test_set_size"],
            **{m: old[m] for m in _METRICS},
        },
        "leakage_controlled_split": {
            "label": "Leakage-controlled split",
            "checkpoint": new["checkpoint_used"],
            "test_set_size": new["test_set_size"],
            **{m: old_m for m, old_m in ((m, new[m]) for m in _METRICS)},
        },
        "delta": {m: (new[m] - old[m]) if new[m] is not None and old[m] is not None else None for m in _METRICS},
    }

    out_path = _REPO_ROOT / "results" / "leakage_free_evaluation" / "before_after_comparison.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(comparison, f, indent=2)

    print(f"{'Metric':<12}{'Original (leaky)':>20}{'Leakage-controlled':>22}{'Delta':>10}")
    for m in _METRICS:
        o, n, d = old[m], new[m], comparison["delta"][m]
        o_s = f"{o:.4f}" if o is not None else "n/a"
        n_s = f"{n:.4f}" if n is not None else "n/a"
        d_s = f"{d:+.4f}" if d is not None else "n/a"
        print(f"{m:<12}{o_s:>20}{n_s:>22}{d_s:>10}")
    print(f"{'test_samples':<12}{old['test_set_size']:>20}{new['test_set_size']:>22}")
    print(f"\nSaved to {out_path}")


if __name__ == "__main__":
    main()
