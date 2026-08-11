# Data Directory

No dataset is included in this repository. This structure defines where a
dataset must be placed for the training scripts (`backend/ml/cnn/train.py`,
`backend/ml/nlp/train.py`) to run — paths and class names are read from
[`configs/dataset_config.yaml`](../configs/dataset_config.yaml), not hard-coded.

## Expected structure

```
data/
├── raw/
│   ├── handwriting/
│   │   ├── train/
│   │   │   ├── low_risk/*.jpg
│   │   │   ├── moderate_risk/*.jpg
│   │   │   └── high_risk/*.jpg
│   │   ├── val/<same class folders>
│   │   └── test/<same class folders>
│   └── text/
│       └── samples.csv          # columns: text,label (label in {low_risk, moderate_risk, high_risk})
└── processed/                    # optional cache for preprocessed tensors/features
```

Class names and split ratios are configurable in `configs/dataset_config.yaml`
— rename or add classes there and both training scripts pick it up
automatically, no code changes required.

## Candidate public datasets (for later literature review — none fetched here)

These are starting points to evaluate for suitability, licensing, and ethical
sourcing before use — not vetted or downloaded as part of this project:

- **Handwriting-based dyslexia detection datasets** referenced in academic
  literature (e.g. datasets built from the NIST Handwriting Sample Forms, or
  purpose-built dyslexia-handwriting collections shared on platforms such as
  Kaggle). Verify licensing and consent provenance before use.
- **Children's/learner handwriting corpora** used in HWR (handwritten word
  recognition) research, which can be relabeled for risk-tier classification
  if paired with appropriate ground truth.
- **Text/writing-sample corpora** used in dyslexia-related NLP research
  (spelling-error corpora, learner-English corpora) for the text pipeline.

Any dataset ultimately used should be reviewed for: licensing terms,
participant consent for research use, and whether re-labeling into
low/moderate/high risk tiers is scientifically defensible (ideally informed
by an actual clinical/educational literature review, not invented cutoffs).

## Privacy note

This project does not persist uploaded samples by default (see the backend's
`RETAIN_UPLOADS` setting). If you populate this folder with real student
samples for training, ensure informed consent was obtained and that files are
anonymized before they're committed to any shared storage — `data/raw/**` is
gitignored specifically to prevent accidental commits of sensitive data.
