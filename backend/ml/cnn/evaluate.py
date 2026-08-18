"""One-shot evaluation of the trained CNN on the held-out test split.

This must be run exactly once, after training/model-selection is fully
finished (model selection uses only train/val -- see train.py). It reads
data/processed/test/ only, and does not touch train/ or val/.

Run from backend/ with the venv active:
    python -m ml.cnn.evaluate

Outputs (results/evaluation/):
    test_metrics.json         accuracy/precision/recall/F1/ROC-AUC + classification_report text
    confusion_matrix.png
"""

import argparse
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import torch
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from torch.utils.data import DataLoader
from torchvision.datasets import ImageFolder

from ml.cnn.model import build_model
from ml.cnn.preprocessing import build_eval_transform
from ml.config_loader import load_dataset_config, load_model_config

_REPO_ROOT = Path(__file__).resolve().parents[3]


def _resolve(relative_to_configs: str) -> Path:
    return (_REPO_ROOT / "configs" / relative_to_configs).resolve()


def evaluate(dataset_key: str = "handwriting") -> dict:
    dataset_cfg = load_dataset_config()[dataset_key]
    model_cfg = load_model_config()["cnn"]

    processed_root = _resolve(dataset_cfg["processed_root"])
    test_dir = processed_root / "test"
    if not test_dir.exists() or not any(test_dir.glob("*/*")):
        print(
            f"No test split found at {test_dir}. Run `python -m ml.data_prep.split_dataset` "
            "first, then `python -m ml.cnn.train`.",
            file=sys.stderr,
        )
        sys.exit(1)

    checkpoint_path = _REPO_ROOT / "models" / "cnn" / dataset_cfg.get("checkpoint_filename", "handwriting_cnn_best.pt")
    if not checkpoint_path.exists():
        print(
            f"No trained checkpoint found at {checkpoint_path}. Run `python -m ml.cnn.train` first.",
            file=sys.stderr,
        )
        sys.exit(1)

    image_size = tuple(dataset_cfg.get("image_size", model_cfg.get("image_size", (224, 224))))
    test_ds = ImageFolder(test_dir, transform=build_eval_transform(image_size))
    class_names = dataset_cfg["class_names"]
    expected = sorted(class_names)
    if test_ds.classes != expected:
        raise RuntimeError(f"ImageFolder class order {test_ds.classes} != expected {expected}")

    test_loader = DataLoader(test_ds, batch_size=dataset_cfg.get("batch_size", 16), shuffle=False)

    model = build_model(str(checkpoint_path))
    model.eval()

    all_labels, all_preds, all_probs_positive = [], [], []
    with torch.no_grad():
        for images, labels in test_loader:
            logits = model(images)
            probs = torch.softmax(logits, dim=1)
            preds = torch.argmax(probs, dim=1)
            all_labels.extend(labels.tolist())
            all_preds.extend(preds.tolist())
            all_probs_positive.extend(probs[:, 1].tolist())  # index 1 = potential_dysgraphia

    accuracy = accuracy_score(all_labels, all_preds)
    precision = precision_score(all_labels, all_preds, zero_division=0)
    recall = recall_score(all_labels, all_preds, zero_division=0)
    f1 = f1_score(all_labels, all_preds, zero_division=0)
    cm = confusion_matrix(all_labels, all_preds)
    report = classification_report(all_labels, all_preds, target_names=test_ds.classes, zero_division=0)

    roc_auc = None
    if len(set(all_labels)) == 2:
        roc_auc = roc_auc_score(all_labels, all_probs_positive)

    results_dir = _resolve(dataset_cfg.get("evaluation_results_dir", "../results/evaluation"))
    results_dir.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=(6, 5))
    ConfusionMatrixDisplay(confusion_matrix=cm, display_labels=test_ds.classes).plot(ax=ax, cmap="Blues", colorbar=False)
    ax.set_title("Test set confusion matrix")
    plt.xticks(rotation=20, ha="right")
    fig.tight_layout()
    cm_path = results_dir / "confusion_matrix.png"
    fig.savefig(cm_path, dpi=120)
    plt.close(fig)

    metrics = {
        "dataset": "Potential Dysgraphia Handwriting Dataset",
        "task": "Potential dysgraphia vs low potential dysgraphia (binary, research classification -- not a medical diagnosis)",
        "test_set_size": len(test_ds),
        "class_names_index_order": test_ds.classes,
        "accuracy": accuracy,
        "precision": precision,
        "recall": recall,
        "f1_score": f1,
        "roc_auc": roc_auc,
        "confusion_matrix": cm.tolist(),
        "classification_report": report,
        "checkpoint_used": str(checkpoint_path.relative_to(_REPO_ROOT)),
    }

    with open(results_dir / "test_metrics.json", "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)

    print(f"Test set size: {len(test_ds)}")
    print(f"Accuracy:  {accuracy:.4f}")
    print(f"Precision: {precision:.4f}")
    print(f"Recall:    {recall:.4f}")
    print(f"F1-score:  {f1:.4f}")
    print(f"ROC-AUC:   {roc_auc:.4f}" if roc_auc is not None else "ROC-AUC:   n/a")
    print(f"\n{report}")
    print(f"Confusion matrix image saved to {cm_path}")
    print(f"Metrics saved to {results_dir / 'test_metrics.json'}")

    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset-key", default="handwriting", help="Top-level key in configs/dataset_config.yaml")
    args = parser.parse_args()
    evaluate(dataset_key=args.dataset_key)
