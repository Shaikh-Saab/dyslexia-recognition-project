# Phase 8 External Generalization Set (Gemini vs. CNN, Real-World Diversity)

This directory holds a **new, independent set of real-world handwriting images**, sourced for
`backend/ml/analysis/phase8_gemini_generalization.py` and documented in
`results/phase8_gemini_generalization/PHASE8_GEMINI_GENERALIZATION_REPORT.md`.

## What this is NOT

- **Not a training set.** Nothing here is added to `data/raw/`, used by any `ml/data_prep/split_dataset*.py`
  script, or used to train/fine-tune any model.
- **Not the Phase 7 dataset.** These images are deliberately distinct from
  `data/external_eval/white_background_black_ink/` — `build_phase8_dataset_inventory.py` perceptual-hashes
  every image here against that directory and hard-stops if any overlap is found.
- **Not ground truth.** Every label here is a `provisional_label` recorded in `metadata.csv` from the
  image's original source description (a Wikimedia Commons category, an educational site, a research figure,
  etc.), never independently clinically verified. Predictions made against these images are reported as
  predictions compared to provisional labels — never as "accuracy against ground truth."
- **Not licensed for redistribution beyond this research use unless individually verified.** Every image's
  `metadata.csv` row records its source URL and license as found; images are included only where the source
  states an open/reusable license (public domain, CC-BY, CC-BY-SA, CC0, or explicit "free to use for
  educational/research purposes").

## Directory structure

```
data/phase8_external_eval/
    normal/                 handwriting sourced/described as typical/unremarkable
    potential_dysgraphia/   handwriting sourced/described as showing dysgraphia-associated characteristics
    excluded/                images collected but excluded from primary metrics (screenshots, digital
                              fonts mimicking handwriting, duplicates, insufficient content, etc.) --
                              MOVED here with a recorded exclusion_reason in metadata.csv, never deleted
    google_exploratory/      a small, deliberately minimally-curated subset for the separate "uncurated
                              web image" spot-check (see report Section 19) -- kept OUT of the primary
                              dataset's accuracy metrics
    metadata.csv             one row per image (including excluded/exploratory), full provenance record
```

## Provenance and integrity

Every image's row in `metadata.csv` records `source_url`, `source_type`, `license`, `provenance_notes`, and
`collection_date_utc`. Run `python -m ml.data_prep.build_phase8_dataset_inventory` (from `backend/`, venv
active) after adding images to compute perceptual hashes, detect duplicates (including any accidental overlap
with the Phase 7 dataset), and back-fill the computed columns.

## Privacy note

All images here are sourced from public, openly-licensed sources — no personal photographs of real
individuals' private handwriting were solicited or included beyond what their original publisher already
made public under a reusable license.
