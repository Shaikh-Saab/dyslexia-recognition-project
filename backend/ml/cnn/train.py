"""Trains HandwritingRiskCNN on the processed Dysgraphia Handwriting Dataset.

Prerequisite: run `python -m ml.data_prep.split_dataset` first (from backend/,
venv active) to materialize data/processed/{train,val,test}/<class>/ from
data/raw/. This script reads only data/processed/{train,val}/ -- it never
touches data/processed/test/ or data/raw/.

Run from backend/ with the venv active:
    python -m ml.cnn.train

Outputs:
    models/cnn/handwriting_cnn_best.pt   -- best checkpoint (by validation loss)
    results/training/training_history.json
    results/training/training_config.json
"""

import argparse
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn, optim
from torch.utils.data import DataLoader
from torchvision.datasets import ImageFolder

from ml.cnn.model import build_model
from ml.cnn.preprocessing import build_eval_transform, build_train_transform
from ml.config_loader import load_dataset_config, load_model_config

_REPO_ROOT = Path(__file__).resolve().parents[3]


def _set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def _resolve(relative_to_configs: str) -> Path:
    return (_REPO_ROOT / "configs" / relative_to_configs).resolve()


def _build_loaders(processed_root: Path, class_names: list[str], image_size, batch_size: int):
    train_dir = processed_root / "train"
    val_dir = processed_root / "val"

    if not train_dir.exists() or not any(train_dir.glob("*/*")) or not val_dir.exists():
        print(
            f"No processed dataset found at {processed_root}.\n"
            "Run `python -m ml.data_prep.split_dataset` first to build "
            "data/processed/{train,val,test}/ from data/raw/. Exiting without error.",
            file=sys.stderr,
        )
        sys.exit(1)

    train_ds = ImageFolder(train_dir, transform=build_train_transform(image_size))
    val_ds = ImageFolder(val_dir, transform=build_eval_transform(image_size))

    # ImageFolder assigns class indices by sorted folder name. Assert this
    # matches configs/dataset_config.yaml's documented 0/1 mapping so a
    # config edit can never silently flip the labels.
    expected = sorted(class_names)
    if train_ds.classes != expected or val_ds.classes != expected:
        raise RuntimeError(
            f"ImageFolder class order {train_ds.classes} does not match "
            f"configs/dataset_config.yaml class_names {class_names} (sorted: {expected})."
        )

    class_counts = [0] * len(train_ds.classes)
    for _, label in train_ds.samples:
        class_counts[label] += 1
    class_weights = torch.tensor([len(train_ds) / (len(class_counts) * max(c, 1)) for c in class_counts], dtype=torch.float32)

    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True)
    val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False)
    return train_loader, val_loader, class_weights, train_ds.classes, class_counts


def _run_epoch(model, loader, criterion, optimizer=None) -> tuple[float, float]:
    is_train = optimizer is not None
    model.train(mode=is_train)

    total_loss, correct, total = 0.0, 0, 0
    for images, labels in loader:
        if is_train:
            optimizer.zero_grad()

        with torch.set_grad_enabled(is_train):
            logits = model(images)
            loss = criterion(logits, labels)
            if is_train:
                loss.backward()
                optimizer.step()

        total_loss += loss.item() * images.size(0)
        correct += (torch.argmax(logits, dim=1) == labels).sum().item()
        total += images.size(0)

    return total_loss / total, correct / total


def train(dataset_key: str = "handwriting") -> None:
    dataset_cfg = load_dataset_config()[dataset_key]
    model_cfg = load_model_config()["cnn"]
    train_cfg = model_cfg["training"]

    _set_seed(train_cfg["seed"])

    processed_root = _resolve(dataset_cfg["processed_root"])
    class_names = dataset_cfg["class_names"]
    image_size = tuple(dataset_cfg.get("image_size", model_cfg.get("image_size", (224, 224))))
    batch_size = dataset_cfg.get("batch_size", 16)

    train_loader, val_loader, class_weights, resolved_classes, class_counts = _build_loaders(
        processed_root, class_names, image_size, batch_size
    )
    print(f"Classes (index order): {resolved_classes}  |  train class counts: {class_counts}")
    print(f"Class weights (inverse frequency): {class_weights.tolist()}")
    print(f"Train batches: {len(train_loader)}  |  Val batches: {len(val_loader)}")

    model = build_model()
    trainable = list(model.trainable_parameters())
    n_trainable = sum(p.numel() for p in trainable)
    n_total = sum(p.numel() for p in model.parameters())
    print(f"Trainable parameters: {n_trainable:,} / {n_total:,} total (freeze_backbone={model.freeze_backbone})")

    criterion = nn.CrossEntropyLoss(weight=class_weights)
    optimizer = optim.Adam(trainable, lr=train_cfg["lr"], weight_decay=train_cfg["weight_decay"])

    checkpoint_dir = _REPO_ROOT / "models" / "cnn"
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = checkpoint_dir / dataset_cfg.get("checkpoint_filename", "handwriting_cnn_best.pt")

    results_dir = _resolve(dataset_cfg.get("training_results_dir", "../results/training"))
    results_dir.mkdir(parents=True, exist_ok=True)

    history = []
    best_val_loss = float("inf")
    best_epoch = -1
    epochs_without_improvement = 0
    patience = train_cfg["early_stopping_patience"]

    start_time = time.time()
    for epoch in range(1, train_cfg["epochs"] + 1):
        train_loss, train_acc = _run_epoch(model, train_loader, criterion, optimizer)
        val_loss, val_acc = _run_epoch(model, val_loader, criterion, optimizer=None)

        history.append(
            {"epoch": epoch, "train_loss": train_loss, "train_acc": train_acc, "val_loss": val_loss, "val_acc": val_acc}
        )
        print(
            f"epoch {epoch:>3}/{train_cfg['epochs']}  "
            f"train_loss={train_loss:.4f} train_acc={train_acc:.4f}  "
            f"val_loss={val_loss:.4f} val_acc={val_acc:.4f}"
        )

        if val_loss < best_val_loss:
            best_val_loss = val_loss
            best_epoch = epoch
            epochs_without_improvement = 0
            torch.save(model.state_dict(), checkpoint_path)
        else:
            epochs_without_improvement += 1
            if epochs_without_improvement >= patience:
                print(f"Early stopping: no val_loss improvement for {patience} epochs (best epoch {best_epoch}).")
                break

    elapsed = time.time() - start_time
    print(f"\nTraining finished in {elapsed:.1f}s. Best epoch: {best_epoch} (val_loss={best_val_loss:.4f}).")
    print(f"Best checkpoint saved to {checkpoint_path}")

    with open(results_dir / "training_history.json", "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)

    training_config = {
        "seed": train_cfg["seed"],
        "epochs_configured": train_cfg["epochs"],
        "epochs_run": len(history),
        "best_epoch": best_epoch,
        "best_val_loss": best_val_loss,
        "learning_rate": train_cfg["lr"],
        "weight_decay": train_cfg["weight_decay"],
        "early_stopping_patience": patience,
        "batch_size": batch_size,
        "image_size": list(image_size),
        "hf_checkpoint": model_cfg["hf_checkpoint"],
        "freeze_backbone": model_cfg.get("freeze_backbone", True),
        "num_classes": model_cfg["num_classes"],
        "class_names_index_order": resolved_classes,
        "train_class_counts": dict(zip(resolved_classes, class_counts, strict=True)),
        "class_weights": class_weights.tolist(),
        "checkpoint_path": str(checkpoint_path.relative_to(_REPO_ROOT)),
        "elapsed_seconds": round(elapsed, 1),
    }
    with open(results_dir / "training_config.json", "w", encoding="utf-8") as f:
        json.dump(training_config, f, indent=2)
    print(f"Training config saved to {results_dir / 'training_config.json'}")
    print(f"Training history saved to {results_dir / 'training_history.json'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset-key", default="handwriting", help="Top-level key in configs/dataset_config.yaml")
    args = parser.parse_args()
    train(dataset_key=args.dataset_key)
