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
  - `ml/cnn/` — handwriting image pipeline (preprocessing, model, inference, training).
  - `ml/nlp/` — text pipeline (pretrained embeddings, linguistic heuristics, inference, fine-tuning).
  - `ml/fusion/` — combines both modalities' scores into one risk level.
  - `ml/config_loader.py` — reads `configs/*.yaml`, shared by both the app and standalone training scripts.

## Data flow for `/assess/combined`

1. Route validates the multipart request (image content-type/size, non-blank text).
2. `fusion_service.assess_combined()` calls `handwriting_service.assess_handwriting()` and/or `text_service.assess_text()` as available.
3. Each sub-service calls into `ml/cnn` or `ml/nlp` for real inference, then maps the result into a response schema (including an honest `model_status` field).
4. `fusion_service` reduces each modality's output to a single 0-1 risk score, calls `ml/fusion/decision.combine_risk()`, and returns the combined schema.

## Why the models are "real but untrained"

No labeled dataset exists yet (see [`../data/README.md`](../data/README.md)). Rather than mock the response shape, the scaffold wires up genuine model objects:

- CNN: an ImageNet-pretrained ResNet18 backbone (real, meaningful convolutional features) with a freshly-initialized classification head (not yet meaningful).
- NLP: a pretrained DistilBERT for embeddings (real, general-purpose language representations) plus rule-based linguistic heuristics (real, immediately executable — spelling, repetition, sentence structure), combined via hand-picked (not learned) weights.

Every response includes a `model_status` field and a disclaimer so the frontend — and anyone reading the API output — can tell current-quality numbers from a system that has actually been trained on real data.

## Privacy-by-default

Uploaded images/text are processed entirely in memory inside a single request; nothing is written to disk or a database by default (`RETAIN_UPLOADS=false`). There is no database wired into this scaffold. If persistence for research purposes is added later, it should be an explicit opt-in path with consent tracking, not the default behavior.

## Extending with a real dataset

1. Populate `data/raw/handwriting/{train,val,test}/<class>/` and/or `data/raw/text/samples.csv` per `data/README.md`.
2. Run `backend/ml/cnn/train.py` and/or `backend/ml/nlp/train.py` (from `backend/`, with the venv active).
3. Point `CNN_MODEL_PATH` in `.env` at the saved checkpoint (`models/cnn/handwriting_cnn.pt`) and/or update `NLP_MODEL_NAME`/`model_status` handling to reflect a fine-tuned model at `models/nlp/final`.
4. Update `model_status` mappings in the services to report `"fine_tuned"` once real weights are in use.
