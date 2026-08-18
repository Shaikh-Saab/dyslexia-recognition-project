# Phase 3: Domain Shift, Preprocessing Robustness & External-Input Audit

> **Scope note:** this document concerns the handwriting CNN screening model
> only. It reports experimental/preliminary model predictions, not a medical
> diagnosis. Class names (`low_potential_dysgraphia`, `potential_dysgraphia`)
> are used exactly as provided by the dataset.

Model used throughout: the frozen leakage-controlled checkpoint,
`models/cnn/handwriting_cnn_leakage_free_best.pt`. Not retrained, not
fine-tuned, weights and decision threshold unchanged. Preprocessing
(`ml/cnn/preprocessing.py`) unchanged. This is a measurement phase.

## 1. Baseline verification

Re-ran the production pipeline on `data/processed_leakage_free/test/` (37
images) with the leakage-controlled checkpoint:

| Metric | Phase 2 reported | Phase 3 reproduced |
|---|---|---|
| Accuracy | 86.49% | 86.49% |
| Precision | 87.50% | 87.50% |
| Recall | 82.35% | 82.35% |
| F1 | 84.85% | 84.85% |
| ROC-AUC | 95.29% | 95.29% |

**Reproduced exactly** (max metric difference: 0.0, same checkpoint/test
set/preprocessing, fully deterministic). Baseline confirmed before running
any further experiments, per the task's stop condition.

## 2. Website pipeline audit

Traced the full live path: `POST /assess/handwriting`
(`app/api/routes_handwriting.py`) → `handwriting_service.assess_handwriting`
→ `_ensure_text_detected` (EasyOCR detection-only gate) →
`handwriting_service.run_cnn_inference` → `ml.cnn.inference.predict_image` →
`ml.cnn.preprocessing.load_and_transform` → model → response.

**Finding (confirmed, now fixed):** the live app's checkpoint selection
(`handwriting_service.resolve_checkpoint_path()`) was hardcoded to fall back
to `models/cnn/handwriting_cnn_best.pt` (the original, potentially-leaky
checkpoint) whenever `CNN_MODEL_PATH` was unset — and it was unset in
`backend/.env`. **This phase applied the fix**, with explicit user approval:
`backend/.env` now sets
`CNN_MODEL_PATH=models/cnn/handwriting_cnn_leakage_free_best.pt`. Verified by
calling `resolve_checkpoint_path()` directly: it now resolves to
`handwriting_cnn_leakage_free_best.pt`. This was the one implementation
change made outside pure measurement in this phase, and it is a config value,
not an architecture/preprocessing change.

**Preprocessing identity (empirically verified, not just read from code):**
`load_and_transform` (live path, takes raw upload bytes) and
`build_eval_transform` (offline path, used by `evaluate.py` and every
experiment in this report) were run on the same test image and their output
tensors compared directly. **Result: identical, max absolute difference =
0.0.** `load_and_transform` is confirmed to be a thin wrapper (byte-decode +
batch dimension) around the exact same transform used offline — there is no
live/offline preprocessing mismatch.

**Other findings:**
- No EXIF-orientation handling exists anywhere (frontend or backend) — a
  phone photo's rotation metadata is not corrected in either path. This is a
  **shared** limitation of both paths, not a live/offline discrepancy, but it
  is a plausible source of real-world prediction errors (sideways or
  upside-down handwriting reaching the model unmodified).
- Frontend file-picker/drag-drop path sends the original file bytes
  unmodified — no client-side resize, compression, or re-encoding. The
  separate camera-capture path re-encodes to JPEG @ quality 0.92 at native
  camera resolution (no resize).
- No alpha-channel/format-specific handling beyond `.convert("RGB")`, applied
  identically in both paths.

**Conclusion: CASE A does not apply beyond the checkpoint bug just fixed.**
Preprocessing itself is provably identical between live and offline paths.

## 3. Polarity robustness

| Variant | Flip rate | Mean prob. shift | Accuracy delta |
|---|---|---|---|
| Full pipeline, inverted input | 0.0% | 0.000 | +0.000 |
| Polarity normalizer bypassed (worst case) | 18.9% | 0.101 | −13.5pp |

With the deployed polarity normalization in place, inverting a test image
produces **zero** prediction changes — confirms Phase 1's finding still holds
on the leakage-controlled model. Bypassing it (simulating a bug in the
brightness-heuristic detector) causes a meaningfully large flip rate and
accuracy drop. **Observation:** the underlying CNN remains polarity-sensitive,
but the deployed normalizer currently masks this effectively. Visual
inspection (Section 11) confirms original and inverted presentations converge
to near-identical preprocessed images.

## 4. Brightness robustness

| Brightness factor | Flip rate | Mean prob. shift | Accuracy delta |
|---|---|---|---|
| 0.70 (darker) | 0.0% | 0.001 | +0.000 |
| 1.00 (original) | 0.0% | 0.000 | +0.000 |
| 1.30 (brighter) | 0.0% | 0.001 | +0.000 |

**Essentially no sensitivity** to global brightness shifts of this magnitude,
after the full production pipeline (including `_normalize_contrast`'s
per-image z-score normalization). This is a genuinely useful finding: despite
raw-pixel brightness being a strong class-separating feature in the raw
dataset (Phase 1: ROC-AUC 0.811), the model's *predictions* are not
meaningfully destabilized by controlled global brightness perturbations once
the existing preprocessing is applied.

## 5. Contrast robustness

| Contrast factor | Flip rate | Mean prob. shift | Accuracy delta |
|---|---|---|---|
| 0.70 (lower) | 0.0% | 0.001 | +0.000 |
| 1.00 (original) | 0.0% | 0.000 | +0.000 |
| 1.30 (higher) | 0.0% | 0.002 | +0.000 |

Same pattern as brightness: negligible sensitivity after preprocessing. The
z-score contrast normalization step appears to be doing its intended job for
this kind of global, uniform perturbation. (Note the important caveat in
Section 13: this does not test acquisition-style confounds baked into
*framing/border proportions* — see Section 6 — only global
brightness/contrast scaling of the ink-vs-background distribution.)

## 6. Letterbox / padding robustness

| Fill fraction | Flip rate | Mean prob. shift | Accuracy delta |
|---|---|---|---|
| 0.70 | 5.4% | 0.107 | +0.0pp |
| 0.85 | 5.4% | 0.081 | +5.4pp |
| 1.00 (production default) | 0.0% | 0.000 | +0.000 |

Confirms Phase 1's finding persists on the leakage-controlled model: changing
how much of the 224×224 canvas the resized handwriting fills (i.e., how thick
the black border is) measurably changes predictions, even though the
handwriting content itself is unchanged. Magnitude is smaller here than
Phase 1's original-checkpoint numbers (15.8%/10.5% flip rates there vs.
5.4%/5.4% here) — different model, different (smaller, 37-image) test set;
not a like-for-like comparison, but the same qualitative sensitivity is
present. Saved example images (`preprocessed_examples/*_letterbox_fill_*.png`)
show the border-thickness difference is visually obvious to a human, i.e. the
model may plausibly be picking up on it.

## 7. Cropping / framing robustness

| Perturbation | Flip rate | Mean prob. shift | Accuracy delta |
|---|---|---|---|
| Extra margin (+30%) | 0.0% | 0.000 | +0.000 |
| Trim right/bottom 5% | 10.8% | 0.068 | +0.0pp |
| Trim left/top 5% | 10.8% | 0.054 | −5.4pp |
| Tighter framing, 5% all sides | 16.2% | 0.094 | +0.0pp |

Loose/extra framing is handled well (autocrop recovers it, matching Phase 1).
But realistic imperfect cropping — a user's photo slightly clipping the
handwriting, or framing it a little tighter than the training crops — causes
double-digit flip rates. This is a plausible, measurable contributor to
real-world prediction instability, since ordinary phone-photo framing is
unlikely to match the training dataset's tight single-line crops exactly.

## 8. Resolution robustness

| Perturbation | Flip rate | Mean prob. shift | Accuracy delta |
|---|---|---|---|
| 0.5x (lower resolution) | 5.4% | 0.033 | +0.0pp |
| 2.0x (higher resolution) | 2.7% | 0.018 | +2.7pp |

Modest sensitivity in both directions. Since the letterbox step ultimately
resizes everything to 224×224 regardless of source resolution, this likely
reflects interpolation/aliasing differences rather than a fundamental
resolution dependency — worth noting but not among the largest effects
measured.

## 9. External dataset

**No genuine external validation was performed in this phase.**
`data/external_eval/{white_background_black_ink,other}/` contain zero images
— confirmed via full-repo search that no realistic website-style handwriting
samples exist anywhere in the project. Tooling to scan, run, and report on
this directory was built and verified to handle the empty case gracefully
(`n_external_images: 0`, `accuracy_calculated: false`), ready for real images
to be added later per `data/external_eval/README.md`.

**External accuracy was not calculated because ground-truth labels were
unavailable** (and, in this run, because no images were available at all).
This section of the audit is a placeholder demonstrating the tooling works
end-to-end, not a domain-shift measurement.

## 10. Domain shift

Since no external images exist yet, a direct dataset-vs-external statistical
comparison could not be performed this run. What Section 9 (dataset test
image stats) does show:

| Feature | Dataset test (mean ± std) |
|---|---|
| Width | 1044.8 ± 285.7 px |
| Height | 162.9 ± 89.2 px |
| Aspect ratio | 7.44 ± 2.57 |
| Mean brightness | 24.0 ± 7.4 |
| Contrast (std) | 73.0 ± 10.3 |
| Content fraction (after autocrop) | 0.83 ± 0.11 |

These confirm the dataset's known profile (dark background, wide/short
single-line crops, ROC-AUC-flagged brightness/contrast confound from Phase 1
still visible as high but variable raw statistics). A real external set is
needed to quantify the actual gap; this table is the "dataset" half of that
future comparison, computed and ready.

## 11. Preprocessed image comparison

For representative dataset test images, saved: (A) original raw and
preprocessed, (B) polarity-inverted raw and preprocessed, (C) inverted +
**synthetic** paper-texture/lighting-simulation raw and preprocessed (clearly
labeled as synthetic, not a real photograph — see
`results/domain_shift_audit/preprocessed_examples/`).

**Visual finding:** A, B, and C converge to near-visually-identical
preprocessed 224×224 outputs (dark background, white ink, same framing) —
directly confirming Section 3's flip-rate result. **The existing
polarity-normalization + preprocessing pipeline is already solving the
black-background/white-ink vs. white-background/dark-ink presentation gap**,
at least for the synthetic approximation tested here. This is meaningful
evidence toward CASE B (domain shift may be less severe than expected, for
this specific dimension) rather than CASE C, *for polarity specifically* —
but see Section 13 for why this can't be generalized to all domain-shift
dimensions without real external images.

## 12. Main findings

**Why does the website model appear inaccurate?** Based only on the
measurements above:

1. **A real bug was found and fixed**: the live website was serving
   predictions from the original, potentially-leaky checkpoint instead of the
   leakage-controlled one, until this phase's `.env` fix. This alone would
   not explain "inaccurate-looking" predictions in a domain-shift sense, but
   it means any user-facing reports of bad predictions prior to this fix were
   partly attributable to running an inferior model, not necessarily to
   domain shift.
2. **Preprocessing itself is not the mismatch** — live and offline paths are
   provably identical (Section 2). CASE A (implementation mismatch) is ruled
   out for preprocessing.
3. **Brightness and contrast, on their own, are not strong sources of
   instability** after the existing preprocessing (Sections 4-5, both ~0%
   flip rate) — despite Phase 1's finding that raw brightness/contrast are
   strongly class-correlated. The normalizer appears to substantially defuse
   this particular risk for global, uniform perturbations.
4. **Framing/cropping and letterbox padding are measurable, non-trivial
   sources of instability** (5-16% flip rates, Sections 6-7) — closer to
   ordinary real-world photo variation than brightness/contrast are. This
   points toward CASE E (letterbox/padding) and, to a lesser extent, general
   framing sensitivity as real contributors.
5. **Polarity is well-handled** by the existing normalizer, both on the
   dataset and on the one synthetic external-style approximation tested
   (Sections 3, 11) — not a leading Phase 4 candidate on its own.
6. **Genuine domain shift could not be measured** — no real external images
   were available (Section 9-10). This is the single biggest open question
   this phase could not close, and it is the most direct way to test the
   working hypothesis in the task brief (dataset's narrow visual domain vs.
   real user photos).

Overall: the evidence collected supports parts of **CASE E** (letterbox
redesign is a defensible Phase 4 candidate) and rules out **CASE A** for
preprocessing (while confirming a real CASE-A-adjacent bug in checkpoint
selection, now fixed) and, more tentatively, **CASE B** for polarity
specifically. It does **not** yet support or rule out **CASE C/D/F** for
brightness/contrast or overall domain shift, because the one experiment
capable of answering that directly (Section 9, real external images) has no
data yet.

## 13. Remaining uncertainties

- Small dataset overall (249 raw images) and a small internal test set (37
  images) — every flip-rate/accuracy-delta percentage above corresponds to
  only 1-6 actual image changes; treat exact percentages as indicative, not
  precise.
- No participant metadata (Phase 2) — some residual, unverified near-duplicate
  risk remains among distance 3-5 hash-flagged pairs that were not
  individually visually confirmed.
- Brightness/contrast acquisition confounding (Phase 1: mean_brightness
  AUC=0.811, contrast_std AUC=0.812) is a property of the *raw dataset*, not
  directly falsified by Sections 4-5's controlled-perturbation robustness —
  those experiments test sensitivity to *synthetic* global adjustments of
  otherwise-real dataset images, not whether the model learned to rely on
  brightness/contrast as an acquisition-source signal in the first place. The
  two findings are not contradictory: the model can still be exploiting a
  brightness-correlated shortcut on the original dataset population while
  being insensitive to controlled brightness perturbations *of those same
  images*.
- No labeled external validation data was available — Section 9's "0
  images" result is a tooling readiness statement, not evidence about
  real-world accuracy either way.
- The synthetic paper-texture simulation (Section 11) is a rough
  approximation (lighting gradient + grain noise) of one possible real-world
  presentation; it is not a substitute for real phone photos, which also
  include perspective distortion, shadows, varied lighting, and genuine paper
  texture.
- EXIF-orientation handling gap (Section 2) was identified but not measured
  quantitatively in this phase (no rotated test images were constructed).

## 14. Phase 4 recommendation

**Do not implement yet** — recommending only. Based on the evidence above,
the most defensible next experiment is:

1. **Populate `data/external_eval/`** with a small number of real,
   consent-appropriate website-style handwriting photos (the single biggest
   gap this phase could not close) and re-run
   `python -m ml.analysis.domain_shift_audit` — this alone could resolve most
   of Section 13's uncertainty about genuine domain shift.
2. In parallel or after, **letterbox/padding redesign** (CASE E) is the best-
   supported preprocessing candidate from this phase's controlled experiments
   — it showed the most consistent, explainable sensitivity of any tested
   preprocessing dimension, with a plausible visual mechanism (border
   thickness) shown directly in the saved example images.
3. Framing/cropping tolerance (Section 7) is a secondary candidate,
   potentially addressable by training-time augmentation rather than
   preprocessing redesign, once external data exists to check whether it's
   actually the dominant real-world failure mode or a secondary one.

Brightness/contrast normalization is **not** recommended as a priority Phase
4 target based on this phase's evidence — the existing normalization already
appears effective against the specific perturbations tested.

## 15. Files created / modified

**New**: `backend/ml/analysis/{perturbation_utils.py, domain_shift_audit.py}`;
`data/external_eval/{white_background_black_ink/.gitkeep, other/.gitkeep, README.md}`;
`results/domain_shift_audit/{audit_report.json, DOMAIN_SHIFT_REPORT.md,
flip_rates.png, probability_shift.png, brightness_contrast_robustness.png,
letterbox_sensitivity.png, preprocessed_examples/**}`.

**Modified**: `backend/.env` (`CNN_MODEL_PATH` set to the leakage-controlled
checkpoint, per explicit user approval), `backend/ml/analysis/robustness_audit.py`
(imports shared perturbation helpers from the new `perturbation_utils.py`
instead of defining them inline; behavior unchanged, verified via clean
re-import).

**Never touched**: CNN architecture/weights, decision threshold,
`ml/cnn/preprocessing.py` function bodies, `frontend/`, `ml/nlp/`,
`ml/fusion/`, training data, `configs/model_config.yaml` training
hyperparameters.

## 16. Test results

`cd backend && python -m pytest tests -v`: **21 passed, 1 failed** — same
count as before this phase.

The failure, `test_assess_handwriting_returns_valid_response_shape`, was
investigated further this phase (not just reconfirmed as present). **Root
cause, now definitively established**: its synthetic fixture
(`_synthetic_png_bytes`) is a flat, content-free 64×64 mid-gray PNG. The
`_ensure_text_detected` OCR gate (EasyOCR region detection) correctly finds
zero text/stroke regions in it and raises `NoTextDetectedError` (HTTP 422)
*before* the request ever reaches CNN inference. **This is the gate working
as designed on an unrealistic test fixture, not a pipeline bug** — the
Section 2 checkpoint fix has no bearing on it, since the failure occurs
upstream of any model code. The test was not modified (fixing it would mean
either mocking the OCR gate or replacing the fixture with a synthetic
text-like image — a test-suite change, out of scope for this analysis
phase).
