# External Evaluation Set (Domain-Shift / Behavioral Audit Only)

This directory holds **website-style handwriting images** for the Phase 3
domain-shift audit (`backend/ml/analysis/domain_shift_audit.py`,
`results/domain_shift_audit/`).

## What this is NOT

- **Not a training set.** Nothing here is ever added to `data/raw/`, used by
  `ml/data_prep/split_dataset*.py`, or used to train/fine-tune any model.
- **Not an accuracy test set.** These images have no verified ground-truth
  label. Any prediction made on them is reported as a prediction, probability,
  or confidence value only — never as "accuracy," "correct," or "misclassified."
- **Not used to tune anything** — not thresholds, not preprocessing, not model
  selection. It exists purely to observe how the frozen model and pipeline
  behave on inputs shaped like real website uploads, as opposed to the curated
  training/test dataset.

## What images to add here

Images that resemble what a real user is expected to submit through the
website upload form or camera capture, e.g.:

- White/light paper background, dark handwriting (the opposite polarity of
  the training dataset's black-background/white-ink scans).
- Multiple lines of handwriting, realistic margins.
- Photographed with a phone camera where possible — natural lighting,
  shadows, mild perspective distortion, JPEG compression.
- A range of image dimensions/aspect ratios/resolutions, not a single
  standardized scan format.
- Different individual handwriting styles.

## Directory structure

```
data/external_eval/
    white_background_black_ink/   images resembling the primary expected
                                   website use case (paper photos)
    other/                        anything else worth evaluating (scans,
                                   screenshots, edge cases, etc.)
```

Both are currently empty (`.gitkeep` placeholders only) — no real external
images were available at the time this tooling was built. The domain-shift
audit script handles an empty directory gracefully: it reports
`n_external_images: 0` and explicitly states that no genuine external
validation has occurred yet, rather than fabricating a result. Add real
images to either subfolder and re-run
`python -m ml.analysis.domain_shift_audit` (from `backend/`, venv active) to
populate that section of the report.

## Privacy note

Do not add real students' handwriting samples here without appropriate
consent/authorization, for the same reasons `data/raw/` is gitignored (see
`data/README.md`). Prefer your own handwriting or samples you have clear
rights to use for this evaluation-only purpose.
