# Architecture

## Overview

```
frontend (React + TS)  --HTTP-->  backend (FastAPI)  -->  ml/ (PyTorch CNN, HF NLP, fusion)
       |                                |
  in-browser only              in-memory only, no disk/DB writes by default
```

## Backend layers

- **`app/api/`** — FastAPI route handlers. Thin: validate input, delegate to services, return schema objects.
- **`app/schemas/`** — pydantic request/response models (also drives the OpenAPI docs at `/docs`).
- **`app/services/`** — orchestration layer between routes and `ml/`. Converts raw `ml/` outputs (dataclasses) into API response schemas.
- **`app/core/`** — cross-cutting concerns (custom exceptions).
- **`ml/`** — framework-agnostic. No FastAPI imports. Usable standalone by training scripts or notebooks.
  - `ml/cnn/` — handwriting image pipeline (preprocessing, model, inference, training, evaluation).
  - `ml/nlp/` — text pipeline (pretrained embeddings, linguistic heuristics, inference, fine-tuning).
  - `ml/fusion/` — combines both modalities' scores into one risk level.
  - `ml/data_prep/` — dataset inspection and stratified train/val/test splitting (read-only against `data/raw/`).
  - `ml/config_loader.py` — reads `configs/*.yaml`, shared by both the app and standalone training scripts.

## Data flow for `/assess/combined`

1. Route validates the multipart request (image content-type/size, non-blank text).
2. `fusion_service.assess_combined()` calls `handwriting_service.assess_handwriting()` and/or `text_service.assess_text()` as available.
3. Each sub-service calls into `ml/cnn` or `ml/nlp` for real inference, then maps the result into a response schema (including an honest `model_status` field).
4. `fusion_service` reduces each modality's output to a single 0-1 risk score, calls `ml/fusion/decision.combine_risk()`, and returns the combined schema.

## Model status per modality

- **Vision model (handwriting): trained.** The Potential Dysgraphia Handwriting Dataset (249
  images) was sourced, inspected, split, and used to train the classification head on top of a
  frozen pretrained Swin-Tiny (`microsoft/swin-tiny-patch4-window7-224`) backbone. See
  [`../DATASET.md`](../DATASET.md) and the root
  [`../README.md`](../README.md#evaluation-results) for the full methodology and real
  (unedited) evaluation numbers.
- **NLP (text): still untrained.** A pretrained DistilBERT provides embeddings (real,
  general-purpose language representations) plus rule-based linguistic heuristics (real,
  immediately executable — spelling, repetition, sentence structure), combined via hand-picked
  (not learned) weights. No text dataset has been sourced yet.
- **Fusion of both modalities: still a naive, untrained heuristic** — a weighted average of
  each modality's score, not a learned layer.

Every response includes a `model_status` field and a disclaimer so the frontend — and anyone reading the API output — can tell current-quality numbers from a system that has actually been trained on real data.

## Privacy-by-default

Uploaded images/text are processed entirely in memory inside a single request; nothing is written to disk or a database by default (`RETAIN_UPLOADS=false`). There is no database wired into this scaffold. If persistence for research purposes is added later, it should be an explicit opt-in path with consent tracking, not the default behavior.

## Extending with a text dataset (NLP still untrained)

1. Populate `data/raw/text/samples.csv` (columns: `text,label`) per `data/README.md`.
2. Run `backend/ml/nlp/train.py` (from `backend/`, with the venv active).
3. Update `NLP_MODEL_NAME`/`model_status` handling to reflect a fine-tuned model once saved
   (mirroring how the CNN's `handwriting_service.resolve_checkpoint_path()` auto-detects
   `models/cnn/handwriting_cnn_best.pt` and reports `model_status="fine_tuned"`).

## How CNN checkpoint auto-loading works (already implemented)

`app/services/handwriting_service.py::resolve_checkpoint_path()` checks, in order: an explicit
`CNN_MODEL_PATH` env var, then the default location `train.py` saves to
(`models/cnn/handwriting_cnn_best.pt`), then falls back to the untrained backbone. The result
is cached for the process lifetime and used both to warm the model at FastAPI startup
(`app/main.py`'s `lifespan`) and for every subsequent request — the model is loaded once and
reused, never retrained on server start.
