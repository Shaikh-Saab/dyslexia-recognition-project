"""Fine-tuning script for a text classification head on top of the pretrained
transformer configured in configs/model_config.yaml.

NOT RUNNABLE YET: expects a CSV at the path configured in
configs/dataset_config.yaml (text.samples_csv) with columns:

    text,label

where `label` is one of the class names in dataset_config.yaml's
text.class_names. No such dataset exists in this project yet (see
data/README.md). Running this script today exits early with a clear message.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from datasets import Dataset
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    Trainer,
    TrainingArguments,
)

from ml.config_loader import load_dataset_config, load_model_config


def compute_metrics(eval_pred) -> dict:
    logits, labels = eval_pred
    preds = np.argmax(logits, axis=-1)
    return {
        "accuracy": accuracy_score(labels, preds),
        "f1_macro": f1_score(labels, preds, average="macro", zero_division=0),
    }


def train() -> None:
    dataset_cfg = load_dataset_config()["text"]
    model_cfg = load_model_config()["nlp"]

    csv_path = (Path(__file__).resolve().parents[2] / dataset_cfg["samples_csv"]).resolve()
    if not csv_path.exists():
        print(
            f"No dataset found at {csv_path}.\n"
            "This script is scaffolded but not runnable until a labeled text-sample "
            "CSV (columns: text,label) is placed there (see data/README.md for "
            "expected schema and candidate public datasets). Exiting without error.",
            file=sys.stderr,
        )
        sys.exit(1)

    df = pd.read_csv(csv_path)
    class_names = dataset_cfg["class_names"]
    label_to_id = {name: idx for idx, name in enumerate(class_names)}
    df["label"] = df["label"].map(label_to_id)

    train_df, holdout_df = train_test_split(df, test_size=0.3, stratify=df["label"], random_state=42)
    val_df, test_df = train_test_split(holdout_df, test_size=0.5, stratify=holdout_df["label"], random_state=42)

    tokenizer = AutoTokenizer.from_pretrained(model_cfg["hf_model_name"])
    model = AutoModelForSequenceClassification.from_pretrained(
        model_cfg["hf_model_name"], num_labels=len(class_names)
    )

    def tokenize(batch: dict) -> dict:
        return tokenizer(batch["text"], truncation=True, padding="max_length", max_length=model_cfg["max_sequence_length"])

    train_ds = Dataset.from_pandas(train_df[["text", "label"]], preserve_index=False).map(tokenize, batched=True)
    val_ds = Dataset.from_pandas(val_df[["text", "label"]], preserve_index=False).map(tokenize, batched=True)
    test_ds = Dataset.from_pandas(test_df[["text", "label"]], preserve_index=False).map(tokenize, batched=True)

    checkpoint_dir = Path(__file__).resolve().parents[3] / "models" / "nlp"
    training_args = TrainingArguments(
        output_dir=str(checkpoint_dir / "checkpoints"),
        eval_strategy="epoch",
        save_strategy="epoch",
        num_train_epochs=3,
        per_device_train_batch_size=16,
        per_device_eval_batch_size=16,
        load_best_model_at_end=True,
        metric_for_best_model="f1_macro",
    )

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        compute_metrics=compute_metrics,
    )
    trainer.train()

    test_metrics = trainer.evaluate(test_ds)
    print("Final test metrics:", test_metrics)

    final_dir = checkpoint_dir / "final"
    final_dir.mkdir(parents=True, exist_ok=True)
    trainer.save_model(str(final_dir))
    tokenizer.save_pretrained(str(final_dir))
    print(f"Saved fine-tuned model to {final_dir}")


if __name__ == "__main__":
    train()
