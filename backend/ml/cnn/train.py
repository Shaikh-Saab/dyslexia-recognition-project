"""Training script for HandwritingRiskCNN.

NOT RUNNABLE YET: this script expects labeled images under the directory
configured in configs/dataset_config.yaml (handwriting.root_dir), laid out as

    <root_dir>/train/<class_name>/*.jpg
    <root_dir>/val/<class_name>/*.jpg
    <root_dir>/test/<class_name>/*.jpg

No such dataset exists in this project yet (see data/README.md for candidate
public datasets to source). Running this script today will exit early with a
clear message rather than failing on missing-file errors deep in training.

Once a dataset is in place, this performs: stratified train/val/test split
(via ImageFolder, assuming the split is already reflected in the directory
structure above), class-weighted loss to handle imbalance, an Adam training
loop, and evaluation with accuracy/precision/recall/F1/confusion matrix.
"""

import sys
from pathlib import Path

import torch
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from torch import nn, optim
from torch.utils.data import DataLoader
from torchvision import transforms
from torchvision.datasets import ImageFolder

from ml.cnn.model import HandwritingRiskCNN
from ml.config_loader import load_dataset_config, load_model_config

_IMAGENET_MEAN = [0.485, 0.456, 0.406]
_IMAGENET_STD = [0.229, 0.224, 0.225]


def _build_dataloaders(root_dir: Path, image_size: tuple[int, int], batch_size: int):
    transform = transforms.Compose(
        [
            transforms.Resize(image_size),
            transforms.ToTensor(),
            transforms.Normalize(mean=_IMAGENET_MEAN, std=_IMAGENET_STD),
        ]
    )
    train_ds = ImageFolder(root_dir / "train", transform=transform)
    val_ds = ImageFolder(root_dir / "val", transform=transform)
    test_ds = ImageFolder(root_dir / "test", transform=transform)

    # Class-imbalance handling: weight the loss inversely to class frequency.
    class_counts = [0] * len(train_ds.classes)
    for _, label in train_ds.samples:
        class_counts[label] += 1
    class_weights = torch.tensor([1.0 / max(c, 1) for c in class_counts], dtype=torch.float32)

    return (
        DataLoader(train_ds, batch_size=batch_size, shuffle=True),
        DataLoader(val_ds, batch_size=batch_size),
        DataLoader(test_ds, batch_size=batch_size),
        class_weights,
        train_ds.classes,
    )


def evaluate(model: nn.Module, loader: DataLoader) -> dict:
    model.eval()
    all_preds, all_labels = [], []
    with torch.no_grad():
        for images, labels in loader:
            logits = model(images)
            preds = torch.argmax(logits, dim=1)
            all_preds.extend(preds.tolist())
            all_labels.extend(labels.tolist())

    return {
        "accuracy": accuracy_score(all_labels, all_preds),
        "precision_macro": precision_score(all_labels, all_preds, average="macro", zero_division=0),
        "recall_macro": recall_score(all_labels, all_preds, average="macro", zero_division=0),
        "f1_macro": f1_score(all_labels, all_preds, average="macro", zero_division=0),
        "confusion_matrix": confusion_matrix(all_labels, all_preds).tolist(),
        "report": classification_report(all_labels, all_preds, zero_division=0),
    }


def train(epochs: int = 10, lr: float = 1e-4) -> None:
    dataset_cfg = load_dataset_config()["handwriting"]
    model_cfg = load_model_config()["cnn"]

    root_dir = (Path(__file__).resolve().parents[2] / dataset_cfg["root_dir"]).resolve()
    if not root_dir.exists() or not any(root_dir.glob("train/*/*")):
        print(
            f"No dataset found at {root_dir}.\n"
            "This script is scaffolded but not runnable until a labeled handwriting "
            "dataset is placed there (see data/README.md for expected structure and "
            "candidate public datasets). Exiting without error.",
            file=sys.stderr,
        )
        sys.exit(1)

    image_size = tuple(dataset_cfg.get("image_size", model_cfg.get("image_size", (224, 224))))
    train_loader, val_loader, test_loader, class_weights, class_names = _build_dataloaders(
        root_dir, image_size, dataset_cfg.get("batch_size", 32)
    )

    model = HandwritingRiskCNN(
        num_classes=len(class_names),
        head_hidden_dim=model_cfg["head_hidden_dim"],
        dropout=model_cfg["dropout"],
    )
    criterion = nn.CrossEntropyLoss(weight=class_weights)
    optimizer = optim.Adam(model.parameters(), lr=lr)

    for epoch in range(epochs):
        model.train()
        running_loss = 0.0
        for images, labels in train_loader:
            optimizer.zero_grad()
            loss = criterion(model(images), labels)
            loss.backward()
            optimizer.step()
            running_loss += loss.item()

        val_metrics = evaluate(model, val_loader)
        print(f"epoch {epoch + 1}/{epochs} train_loss={running_loss / len(train_loader):.4f} "
              f"val_accuracy={val_metrics['accuracy']:.4f} val_f1_macro={val_metrics['f1_macro']:.4f}")

    test_metrics = evaluate(model, test_loader)
    print("Final test metrics:", test_metrics)

    checkpoint_dir = Path(__file__).resolve().parents[3] / "models" / "cnn"
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), checkpoint_dir / "handwriting_cnn.pt")
    print(f"Saved checkpoint to {checkpoint_dir / 'handwriting_cnn.pt'}")


if __name__ == "__main__":
    train()
