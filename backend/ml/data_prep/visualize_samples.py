"""Saves a grid of representative sample images from each class for visual inspection.

Read-only against data/raw/. No participant-identifying information (filenames,
metadata) is drawn onto the image -- only the class label is shown.

Run from backend/ with the venv active:
    python -m ml.data_prep.visualize_samples
"""

import random
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

from ml.data_prep.inspect_dataset import CLASS_FOLDER_TO_SLUG, DEFAULT_DATASET_ROOT, DEFAULT_REPORT_DIR

SAMPLES_PER_CLASS = 4
RANDOM_SEED = 42


def save_sample_grid(dataset_root: Path = DEFAULT_DATASET_ROOT, output_dir: Path = DEFAULT_REPORT_DIR) -> Path:
    rng = random.Random(RANDOM_SEED)
    output_dir.mkdir(parents=True, exist_ok=True)

    class_slugs = list(CLASS_FOLDER_TO_SLUG.items())
    fig, axes = plt.subplots(len(class_slugs), SAMPLES_PER_CLASS, figsize=(4 * SAMPLES_PER_CLASS, 4 * len(class_slugs)))

    for row, (folder_name, class_slug) in enumerate(class_slugs):
        folder = dataset_root / folder_name
        files = sorted(p for p in folder.iterdir() if p.is_file())
        chosen = rng.sample(files, min(SAMPLES_PER_CLASS, len(files)))

        for col in range(SAMPLES_PER_CLASS):
            ax = axes[row, col]
            ax.axis("off")
            if col < len(chosen):
                with Image.open(chosen[col]) as img:
                    ax.imshow(img, cmap="gray")
            if col == 0:
                ax.set_title(class_slug, loc="left", fontsize=12, fontweight="bold")

    fig.suptitle("Representative samples (randomly selected, seed=42) -- no filenames/PII shown", fontsize=10)
    fig.tight_layout()

    output_path = output_dir / "sample_grid.png"
    fig.savefig(output_path, dpi=120)
    plt.close(fig)
    return output_path


if __name__ == "__main__":
    path = save_sample_grid()
    print(f"Saved sample grid to {path}")
