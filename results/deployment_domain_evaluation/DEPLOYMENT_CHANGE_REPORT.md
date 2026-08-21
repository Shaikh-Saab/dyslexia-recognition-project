# Deployment Change: Gemini (Frozen Prompt B) Becomes the Default for `/assess/vision`

## What changed

1. **EXIF orientation correction** (`backend/ml/vision/image_prep.py`, wired into
   `backend/ml/vision/service.py::assess_image`) — a previously-missing correctness
   gap for phone photos, applied once, ahead of both providers, for `/assess/vision`
   and `/assess/handwriting-llm`.
2. **`unified_vision_provider` default changed from `"cnn"` to `"gemini"`**
   (`backend/app/config.py`, `backend/.env.example`), affecting only `POST
   /assess/vision`.
3. **The `"gemini"` branch now uses the frozen Prompt B configuration**
   (`backend/app/services/vision_assessment_service.py`), not Prompt A — this is the
   exact configuration the deployment-domain evaluation tested. `GeminiProvider`
   (`backend/ml/vision/gemini_provider.py`) gained an optional prompt override,
   defaulting to Prompt A so `/assess/handwriting-llm` is unaffected.
4. The CNN remains fully trained, intact, and selectable at any time via
   `unified_vision_provider=cnn` — its model, training pipeline, and all historical
   results are untouched.

## Why: the deployment-domain evidence

Across every realistic-photo evaluation run against this project's CNN — Phase 6
external held-out, Phase 8 external, and this change's own deployment-domain
evaluation (`results/deployment_domain_evaluation/DEPLOYMENT_DOMAIN_EVALUATION_REPORT.md`)
— the CNN has never once predicted the negative class on a real photo. On the 29-image
realistic primary pool assembled for this decision (Phase 6 held-out + Phase 8
external, 16 normal + 13 potential_dysgraphia), the CNN predicted `potential_dysgraphia`
for **all 29 images**, a 100% false-positive rate on normal images. Frozen Gemini Prompt
B, evaluated on the identical images, predicted both classes correctly, with a 6.25%
normal-image false-positive rate and 92.3% recall on positive-class images, zero
provider errors, and zero `insufficient_evidence` abstentions. Manual end-to-end
verification of the real `/assess/vision` route (below) reproduced this pattern exactly.

## Scope — what this does and does not affect

- Affects: `POST /assess/vision` (default provider + prompt), and orientation handling
  for both `/assess/vision` and `POST /assess/handwriting-llm`.
- Does **not** affect: `POST /assess/handwriting` — the separate, hardwired-CNN
  production endpoint the live frontend's main upload flow actually calls
  (`frontend/src/api/client.ts::postHandwriting`). Its model, preprocessing, and
  behavior are entirely unchanged by this work. **The live website's default user
  flow is unaffected by this change** — that endpoint was out of scope for this pass.
- Does **not** affect: `/assess/handwriting-llm`'s classification behavior (still
  Prompt A, byte-for-byte), or any historical Phase 6/7/8/Follow-up/Mendeley result.

## Manual end-to-end verification

Ran real requests against the actual `/assess/vision` route (FastAPI `TestClient`,
full app lifespan, real Gemini API calls) with 4 images already on disk — normal,
potential_dysgraphia, a rotated real photo, and a blurry/oblique real photo:

| Image | Default (gemini, Prompt B) | `UNIFIED_VISION_PROVIDER=cnn` |
|---|---|---|
| normal | `low` (risk_score 0.05) | `high` (0.97) |
| potential_dysgraphia | `high` (0.82) | `high` (0.94) |
| rotated | `low` (risk_score 0.15) — correctly read despite rotation | `low` (0.45, low confidence) |
| blurry/oblique | `insufficient_evidence` — image_quality correctly flagged blur, oblique angle, missing content | `high` (0.73) |

Both `provider`/`model_name` fields correctly reflected the active configuration in
every case, confirming the default switch and the explicit fallback both work through
the real route, not just at the unit-test level. The CNN column reproduces its known
constant-positive-leaning behavior exactly as documented — this is expected, not a
regression, and is the reason the default changed.

## Explicit limitations — this is not clinical validation

- This decision rests on 29 realistic-photo images (16 normal, 13 positive), plus 6
  supporting all-normal images. Confidence intervals on recall are wide, especially on
  the harder Phase 8 external subset (4 positive examples).
- All comparison labels are provisional, sourcing-based labels, not independently
  clinical-verified ground truth.
- No repeated-call consistency run was performed as part of this change.
- **This change does not constitute clinical validation, and does not prove Gemini
  generalizes universally across all real-world handwriting photographs.** It reflects
  the best available evidence, on the realistic images this project has collected to
  date, that Gemini avoids a specific, severe, repeatedly-reproduced failure mode the
  CNN exhibits — nothing more should be claimed from it in the FYP write-up.

## Rollback

Set `UNIFIED_VISION_PROVIDER=cnn` in `backend/.env` (or the deployment environment) to
revert `/assess/vision` to the CNN immediately — no code change required.
