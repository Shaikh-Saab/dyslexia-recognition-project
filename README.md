# Early Risk Assessment System for Learning Disabilities

> **This is an AI-based preliminary risk screening tool, not a medical or clinical diagnosis.**
> It flags potential indicators associated with dyslexia/ADHD from handwriting and writing
> samples so a teacher or parent can decide whether to seek a **formal evaluation from a
> qualified professional**. It does not diagnose, and its current models are untrained on
> real data — see [Current Model Status](#current-model-status) below.

Solo undergraduate final year project (FYP), aligned with **UN SDG 4 — Quality Education**:
supporting earlier identification of students who may benefit from additional educational
or professional support.

## Architecture

- **Backend**: FastAPI (Python) — REST API, real-time inference, no persistence by default.
- **Handwriting analysis**: PyTorch CNN (ImageNet-pretrained ResNet18 backbone).
- **Text analysis**: Hugging Face Transformers (pretrained DistilBERT embeddings) + rule-based linguistic heuristics.
- **Fusion**: a simple, explicitly experimental weighted combination of both modalities.
- **Frontend**: React + TypeScript (Vite), Tailwind CSS.

See [`docs/architecture.md`](docs/architecture.md) for the full breakdown.

## Current Model Status

No labeled dataset exists yet in this project (see [`data/README.md`](data/README.md)).
That means:

- The CNN's convolutional backbone is genuinely pretrained (ImageNet), but its
  classification head is randomly initialized and **has not been trained on handwriting
  data** — its risk predictions are not yet meaningful.
- The NLP pipeline uses off-the-shelf pretrained embeddings plus hand-picked (not learned)
  heuristic weights over real linguistic features (spelling, repetition, sentence structure).

Every API response includes a `model_status` field and a disclaimer so this is never
silently hidden. The full pipeline — upload, preprocessing, inference, fusion, UI — is real
and runs end-to-end today; only the *predictive accuracy* is a placeholder until a dataset
is sourced and `backend/ml/cnn/train.py` / `backend/ml/nlp/train.py` are run.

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

### Frontend

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Frontend runs at `http://localhost:5173` and talks to the backend via `VITE_API_BASE_URL`.

## Running tests

```bash
cd backend
./.venv/Scripts/python.exe -m pytest tests -v
```

## Project layout

```
backend/    FastAPI app, services, ml/ (CNN, NLP, fusion), tests
frontend/   React + TypeScript UI (Landing -> Disclaimer -> Input -> Analysis -> Results)
data/       Dataset placeholder structure + candidate public datasets (see data/README.md)
models/     Trained checkpoints go here (gitignored, empty until trained)
configs/    dataset_config.yaml, model_config.yaml — swap paths/labels/thresholds without touching code
docs/       Architecture notes
notebooks/  Optional EDA/prototyping
```

## Ethics & privacy

- Uploaded handwriting images and text samples are processed **entirely in memory** and are
  **not written to disk or a database** by default.
- No PII is collected beyond the submitted sample itself.
- Every result carries an explicit non-diagnostic disclaimer, both in the API response and
  the UI, and the frontend requires explicit consent acknowledgment before accepting a
  sample.
- If a real dataset is collected for training, informed consent and anonymization are
  required before samples are placed under `data/raw/` (see `data/README.md`).

## Roadmap

- Source and validate a real handwriting + text dataset (see `data/README.md` for candidates).
- Run `backend/ml/cnn/train.py` and `backend/ml/nlp/train.py` against real data; evaluate with
  accuracy/precision/recall/F1/confusion matrix (already wired into the training scripts).
- Replace hand-picked fusion weights with a learned fusion layer once per-modality models are
  trained and validated.
- Update `model_status` reporting to `"fine_tuned"` once real weights are in place.
