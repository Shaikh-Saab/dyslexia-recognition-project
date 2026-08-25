# Early Risk Assessment System for Learning Disabilities

> **This is an AI-based preliminary risk screening tool, not a medical or clinical diagnosis.**
> It flags potential indicators associated with learning-related difficulties from handwriting
> and writing samples so a teacher or parent can decide whether to seek a **formal evaluation
> from a qualified professional**. It does not diagnose. See
> [Current Model Status](#current-model-status) for exactly what is and isn't trained today.
>
> The trained handwriting component specifically classifies **potential dysgraphia vs low
> potential dysgraphia** — a handwriting-based research classification task. This is
> deliberately not reframed as "dyslexia" or any other condition the underlying dataset does
> not support.

Solo undergraduate final year project (FYP), aligned with **UN SDG 4 — Quality Education**:
supporting earlier identification of students who may benefit from additional educational
or professional support.

## Architecture

- **Backend**: FastAPI (Python) — REST API, real-time inference, no persistence by default.
- **Handwriting analysis**: PyTorch, transfer learning on a frozen pretrained Swin-Tiny
  (Hugging Face `microsoft/swin-tiny-patch4-window7-224`) vision backbone, trained on the
  Potential Dysgraphia Handwriting Dataset (see below).
- **Text analysis**: Hugging Face Transformers (pretrained DistilBERT embeddings) + rule-based linguistic heuristics.
- **Fusion**: a simple, explicitly experimental weighted combination of both modalities.
- **Frontend**: React + TypeScript (Vite), Tailwind CSS.

See [`docs/architecture.md`](docs/architecture.md) for the full breakdown.

## Current Model Status

- **Handwriting CNN: trained**, on the real Potential Dysgraphia Handwriting Dataset (249
  images). See [Dataset](#dataset) and [Evaluation](#evaluation-results) below for exact,
  unedited numbers — nothing here is assumed or rounded up.
- **NLP pipeline: still untrained.** It uses off-the-shelf pretrained DistilBERT embeddings
  plus hand-picked (not learned) heuristic weights over real linguistic features (spelling,
  repetition, sentence structure). No text dataset has been sourced yet.
- **Fusion of the two modalities: still a naive, untrained heuristic** (weighted average),
  not a learned layer.

Every API response includes a `model_status` field (`untrained_backbone` / `fine_tuned` /
`pretrained_heuristic`) and a disclaimer so this is never silently hidden.

## Dataset

**Source:** Potential Dysgraphia Handwriting Dataset (provided locally at
`data/raw/Dataset_Dysgraphia_Handwriting/`). Full detail — inspection findings, the
participant-ID limitation, preprocessing rationale, augmentation policy — is in
[`DATASET.md`](DATASET.md).

| | Low Potential Dysgraphia | Potential Dysgraphia | Total |
|---|---|---|---|
| Images | 135 | 114 | **249** |

- **Classes:** `low_potential_dysgraphia` (index 0), `potential_dysgraphia` (index 1) — used
  verbatim throughout the codebase, never renamed.
- **Splitting:** stratified **image-level** split (70/15/15 → 174/37/38 images), fixed seed
  42. Participant-level splitting was required by the project spec but filenames (`LPD (N).jpg`
  / `PD (N).jpg`) carry no recoverable participant identity — no metadata file, no repeated or
  shared key across files — so no participant IDs were invented; this limitation is documented
  in `DATASET.md`. Leakage check (same file in >1 split): pass, none found.
- **Class balance:** mild (54%/46%), handled with a class-weighted training loss; no
  oversampling anywhere, no duplication of val/test samples.
- **Preprocessing:** letterbox resize (aspect-ratio preserved, padded to 224×224 — the dataset
  has extreme aspect-ratio variation, e.g. 396×59 up to 1377×360, so squashing would distort
  stroke proportions) + ImageNet normalization. No denoising (images are already clean scans;
  smoothing risks blurring the stroke irregularity that is the actual signal).
- **Augmentation (train split only):** small rotation (±5°), translation (±3%), scale
  (97–103%), brightness/contrast jitter (±15%). No flips — handwriting is not symmetric.
  Validation, test, and live inference all use the identical non-augmented transform.

## Vision model architecture & transfer learning

- Backbone: Hugging Face `microsoft/swin-tiny-patch4-window7-224` (a hierarchical Swin
  Transformer, ImageNet-pretrained), **frozen** (only the classification head is trained). With
  only ~250 total images, fully fine-tuning the ~27.5M-parameter backbone would overfit badly;
  freezing it and training just its head (~1.5K params) is the defensible choice for this
  dataset size, and matches the project's transfer-learning requirement — the backbone acts
  purely as a fixed feature extractor.
- Head: the model's own built-in classifier, `Linear(768→2)`, re-initialized via
  `AutoModelForImageClassification(..., num_labels=2, ignore_mismatched_sizes=True)`.
- Defined in [`backend/ml/cnn/model.py`](backend/ml/cnn/model.py); architecture/hyperparameters
  are configured in [`configs/model_config.yaml`](configs/model_config.yaml), not hard-coded.
- Normalization stats (mean/std) are read from the checkpoint's own
  `transformers.AutoImageProcessor` rather than assumed, so preprocessing always matches
  whichever backbone is configured (see [`backend/ml/cnn/preprocessing.py`](backend/ml/cnn/preprocessing.py)).
- Considered and rejected `naver-clova-ix/donut-base` (an OCR/document-understanding
  sequence-to-sequence model, ~200M params) for this role — its pretraining objective (reading
  document text/layout) is a weaker prior for graphomotor/stroke-quality assessment than a
  general vision backbone, and its size relative to ~250 training images would overfit far more
  severely than even the already-constrained setup above.

## Training configuration

From the actual run (`results/training/training_config.json` — not hand-typed):

| | |
|---|---|
| Seed | 42 |
| Epochs run | 30 / 30 configured (early stopping did not trigger) |
| Best epoch (by val loss) | 30 |
| Optimizer | Adam, lr=0.001, weight_decay=0.0001 (head params only) |
| Loss | Cross-entropy, class-weighted `[0.926, 1.087]` |
| Early stopping | patience=7 on val loss |
| Batch size | 16 |
| Trained on | `data/processed/train/` (174 images) + `data/processed/val/` (37 images) only |

`data/processed/test/` (38 images) was **never used** during training or model selection.

## Evaluation results

One-shot run on the held-out test set (`results/evaluation/test_metrics.json` +
`results/evaluation/confusion_matrix.png` — exact output of `ml/cnn/evaluate.py`, not
fabricated or rounded up):

| Metric | Value |
|---|---|
| Accuracy | 0.7632 |
| Precision | 0.8333 |
| Recall | 0.5882 |
| F1-score | 0.6897 |
| ROC-AUC | 0.8459 |

```
                          precision    recall  f1-score   support
low_potential_dysgraphia       0.73      0.90      0.81        21
    potential_dysgraphia       0.83      0.59      0.69        17
                accuracy                           0.76        38
```

These numbers are close to (and, on ROC-AUC, slightly better than) the prior ResNet18 backbone's
results on the same test set — swapping backbones did not meaningfully change in-distribution
performance, which is expected: the dataset size and domain (see caveat below) were always the
binding constraint, not the choice of pretrained backbone.

These numbers reflect a small (38-image) test set and a frozen-backbone model trained on
~250 images total — treat them as a first baseline, not a validated clinical tool.

## Setup

### Prerequisites

- Python 3.10+
- Node.js LTS (18+)

### Backend

```bash
cd backend
python -m venv .venv
./.venv/Scripts/activate        # Windows; use `source .venv/bin/activate` on macOS/Linux
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

Backend runs at `http://localhost:8000`. Interactive API docs at `http://localhost:8000/docs`.
The trained CNN checkpoint is picked up automatically at startup if present (see
[Inference](#running-inference--the-api) below) — the model is loaded once and reused, never
retrained on server start.

### Frontend

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Frontend runs at `http://localhost:5173` and talks to the backend via `VITE_API_BASE_URL`.

## Authentication

Login/Sign Up is handled entirely by [Supabase Auth](https://supabase.com/docs/guides/auth) from
the frontend — the FastAPI backend has no knowledge of accounts or sessions and is unaffected by
this section.

### Setup

1. Create a Supabase project (or use an existing one).
2. Run the migration in [`supabase/migrations/`](supabase/migrations/) once, via the Supabase
   dashboard's SQL Editor (there's no Supabase CLI project linked in this repo, so this is a
   manual copy-paste-run rather than `supabase db push`). It creates `public.profiles` (one row
   per user, auto-created on signup via a trigger), enables Row Level Security so a user can only
   read/update their own profile, and an optional `public.assessments` table (unused by the app
   today, RLS-scoped per user, kept for future assessment-history features).
3. In `frontend/.env` (copy from `frontend/.env.example`), set `VITE_SUPABASE_URL` and
   `VITE_SUPABASE_ANON_KEY` from your project's Settings > API page — **use the anon/publishable
   key, never the secret/service_role key** (see the warning in `.env.example`; the anon key is
   safe to ship in frontend code, the secret key is not).
4. Optional: in the Supabase dashboard under Auth > Providers > Email, decide whether "Confirm
   email" is on. Both settings work with the sign-up flow (unconfirmed accounts see a "check your
   email" message; confirmation-disabled accounts are signed in immediately).

### Public vs. protected routes

| Route | Access |
|---|---|
| `/` (landing/consent) | Public |
| `/login`, `/signup` | Public (redirects to `/` if already logged in) |
| `/input`, `/analysis`, `/results` | Requires login (redirects to `/login`, then back after signing in) |
| `/experimental/llm-assessment` | Requires login (feature-flagged, see `VITE_ENABLE_LLM_VISION` above) |

The landing/consent page stays public by design — it's informational and asks for the existing
non-diagnostic-use consent acknowledgment before anything else. The rest of the assessment flow
requires a signed-in user. If `VITE_SUPABASE_URL`/`VITE_SUPABASE_ANON_KEY` aren't set, the public
pages still work; the protected pages show a clear "authentication isn't configured" message
instead of the assessment UI.

## Running dataset preparation

Requires the dataset already placed at `data/raw/Dataset_Dysgraphia_Handwriting/` (never
modified by these scripts — copy-only). From `backend/`, with the venv active:

```bash
# Inspect the raw dataset: counts, formats, dimensions, corruption, participant-ID check
python -m ml.data_prep.inspect_dataset

# Save a representative sample grid (no filenames/PII) for visual inspection
python -m ml.data_prep.visualize_samples

# Build the stratified train/val/test split into data/processed/ (copy-only, reproducible)
python -m ml.data_prep.split_dataset
```

Outputs land in `results/dataset_inspection/` (`inspection_report.json`, `sample_grid.png`,
`split_manifest.csv`) and `data/processed/{train,val,test}/<class>/`.

## Running training

```bash
cd backend
./.venv/Scripts/python.exe -m ml.cnn.train
```

Trains only on `data/processed/{train,val}/`. Saves the best checkpoint (by validation loss)
to `models/cnn/handwriting_cnn_best.pt`, plus `results/training/training_history.json` and
`training_config.json`.

## Running evaluation

```bash
cd backend
./.venv/Scripts/python.exe -m ml.cnn.evaluate
```

Run this **exactly once**, after training is fully finished — it evaluates
`models/cnn/handwriting_cnn_best.pt` against the held-out `data/processed/test/` split (never
seen during training) and writes `results/evaluation/test_metrics.json` +
`results/evaluation/confusion_matrix.png`.

## Running inference / the API

```bash
cd backend
uvicorn app.main:app --reload
```

`POST /assess/handwriting` (multipart image upload) returns:

```json
{
  "predicted_class": "potential_dysgraphia",
  "risk_level": "high",
  "confidence": 0.83,
  "class_probabilities": { "low_potential_dysgraphia": 0.17, "potential_dysgraphia": 0.83 },
  "indicators": [ ... ],
  "model_status": "fine_tuned",
  "disclaimer": { "text": "..." }
}
```

`predicted_class` is the model's raw, unrenamed class label. `risk_level` is a derived
low/moderate/high badge kept only for UI/multimodal-fusion compatibility — it is not a
separate claim. Preprocessing at inference time uses the exact same transform as
validation/test (`ml/cnn/preprocessing.py::build_eval_transform`), so served predictions are
preprocessed identically to how the model was evaluated. The model is loaded once at FastAPI
startup (auto-detecting `models/cnn/handwriting_cnn_best.pt` if present, otherwise falling
back to the untrained backbone) and is never reloaded/retrained per-request.

## Running tests

```bash
cd backend
./.venv/Scripts/python.exe -m pytest tests -v
```

## Project layout

```
backend/    FastAPI app, services, ml/ (CNN, NLP, fusion, data_prep), tests
frontend/   React + TypeScript UI (Landing -> Disclaimer -> Input -> Analysis -> Results)
data/       raw/ (source dataset, untouched) + processed/ (generated train/val/test split)
models/     Trained checkpoints (gitignored) — models/cnn/handwriting_cnn_best.pt after training
configs/    dataset_config.yaml, model_config.yaml — swap paths/labels/hyperparameters without touching code
results/    dataset_inspection/, training/, evaluation/ — all generated, reproducible outputs
docs/       Architecture notes
notebooks/  Optional EDA/prototyping
DATASET.md  Full dataset documentation (source, splitting methodology, preprocessing rationale)
```

## Ethics & privacy

- Uploaded handwriting images and text samples are processed **entirely in memory** and are
  **not written to disk or a database** by default.
- No PII is collected beyond the submitted sample itself; dataset visualizations and logs
  never include filenames or participant-identifying information.
- Every result carries an explicit non-diagnostic disclaimer, both in the API response and
  the UI, and the frontend requires explicit consent acknowledgment before accepting a
  sample.
- `data/raw/` (the source dataset) is never modified, moved, or committed to version control.

## Roadmap

- Source and validate a real **text** dataset for the NLP pipeline (still untrained) — see
  `data/README.md` for candidates.
- Consider whether more dysgraphia training data can be sourced to shrink the test-set
  uncertainty (38 images is a small evaluation set).
- Replace hand-picked fusion weights with a learned fusion layer once both modalities are
  trained and validated.
- Revisit `freeze_backbone` (partial unfreezing) if a larger handwriting dataset becomes available.
