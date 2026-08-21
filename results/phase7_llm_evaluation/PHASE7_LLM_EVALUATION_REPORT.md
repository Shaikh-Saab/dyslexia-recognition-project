# Phase 7: Multimodal LLM Vision Feasibility Experiment — Evaluation Report

**Scope note.** This report documents an undergraduate final-year-project experiment. The system it
describes is a preliminary screening research prototype for **potential indicators** of dysgraphia. It is
**not a medical diagnostic system**, and nothing in this report should be read as clinical validation. Every
substantive claim below is tagged **MEASURED RESULT**, **INTERPRETATION**, **HYPOTHESIS**, **LIMITATION**, or
**RECOMMENDATION** so readers can tell an observed number from a judgment call.

---

## 1. Objective

Determine whether a pretrained, general-purpose multimodal LLM (Google Gemini), given a raw handwriting
photograph and a fixed non-diagnostic prompt, produces a more useful, consistent, and defensible preliminary
screening signal than the existing production CNN — without any fine-tuning, retraining, or few-shot labeling.
"No improvement" was an explicitly accepted outcome going into this experiment.

## 2. Relationship to Phases 1–6

- **Phases 1–2** established the production baseline: a leakage-controlled Swin-Tiny CNN
  (`models/cnn/handwriting_cnn_leakage_free_best.pt`, internal accuracy 86.49%, ROC-AUC 95.29%).
- **Phase 3** confirmed the live backend correctly loads this checkpoint.
- **Phase 4** collected 60 external, real-world handwriting photographs (`data/external_eval/`) and found a
  large domain shift between training images (~7.4 aspect ratio, 3–4 lines) and external photos (~1.3 aspect
  ratio, ~17 lines).
- **Phase 5** (inference-only fixes) and **Phase 6** (retraining on external data) both failed to close this
  gap without overfitting; the retrained variants were rejected (Category D) and the CNN baseline remained
  in production.
- **Phase 6** also produced the artifacts this phase reuses without regeneration: a leakage-safe 17-image
  held-out split (`results/phase6_domain_adaptation/split_manifest.csv`) and the CNN baseline's per-image
  predictions on that split (`external_held_out_results.json["A_baseline"]`).

## 3. Why an LLM approach was investigated

**INTERPRETATION.** The CNN's core failure mode across Phases 4–6 was a fixed, dataset-specific visual
representation (crop size, aspect ratio, polarity) that could not generalize to arbitrary real-world photos.
A general-purpose multimodal LLM was hypothesized to be more robust to this kind of visual domain shift,
since it was not trained on any fixed crop geometry from this dataset at all. This is a **HYPOTHESIS** the
experiment was designed to test, not an assumption carried into the results.

## 4. Provider / model configuration

| Setting | Value |
|---|---|
| Provider | `gemini` (`backend/ml/vision/gemini_provider.py`, official `google-genai` SDK) |
| Model | `gemini-3.5-flash` |
| Temperature | 0.2 |
| Structured output | Schema-constrained JSON via `response_schema` (Pydantic `ModelGeneratedAssessment`), not free-form parsing |
| Request timeout | 45s, with up to 2 retries (5s/15s backoff) on transient provider-unavailable/rate-limit/timeout errors only |

**LIMITATION.** `gemini-2.5-flash` (the model initially assumed as a default) turned out to be deprecated
for new API keys (404) at implementation time, and `gemini-3.7-flash` (the newest available model)
returned persistent `503` "high demand" errors during testing. `gemini-3.5-flash` was selected empirically
as the first model that responded reliably. This selection was a pragmatic availability decision, not a
claim that it is the optimal Gemini model for this task.

## 5. LLM prompt

The full fixed prompt lives in `backend/ml/vision/prompt.py` (`HANDWRITING_ASSESSMENT_PROMPT`) and was used
verbatim, unmodified, for every image in this evaluation (zero-shot, no few-shot examples). It instructs the
model to: assess only visible handwriting characteristics; never diagnose dysgraphia or state a person "has"
it; never infer age, gender, ethnicity, or other personal attributes; never use ink/background/paper color as
evidence; and return `insufficient_evidence` rather than forcing a classification when the image is
unusable. See Sections 33–34 of the Phase 7 plan for the eval-integrity rationale.

**Eval-integrity controls (structural, not just convention).** The function that calls the model,
`ml.vision.service.assess_image(provider, image_bytes, mime_type)`, has no parameter through which a dataset
label could reach the prompt or the API request. The provisional label for each image was looked up and
attached to its result record only *after* the model's response was returned, purely for scoring.

## 6. Response schema

`ml/vision/schemas.py::LLMVisionAssessment` — `risk_level` (low/moderate/high/insufficient_evidence),
`confidence` (low/moderate/high), `risk_score` (0–1, explicitly documented as an **uncalibrated preliminary
model risk score, not a probability**), `observations[]`, `possible_indicators[]`, `image_quality`
(`adequate`, `issues[]`), `limitations[]`, `model_status="external_multimodal_ai"`, `provider`, `model_name`.
`provider`/`model_name` are never requested from the model — they are set server-side after validation, so a
model response cannot smuggle a different identity into them.

## 7. Dataset used

`data/external_eval/white_background_black_ink/{normal,potential_dysgraphia}/` — the same 60-image Phase 4
external dataset (30/30 split), read-only, unmodified.

## 8. External split used

`results/phase6_domain_adaptation/split_manifest.csv`, filtered to `split == "held_out"` — **17 images**
(seed 42, deterministic, group-stratified to avoid near-duplicate leakage). This is the exact same held-out
set the Phase 6 CNN comparison used; it was reused rather than regenerated so the CNN and LLM results are
directly comparable image-for-image. The `dev` split (41 images) was not touched by the primary evaluation.

## 9. Label / provenance limitations

**LIMITATION.** The 17 held-out labels (`low_potential_dysgraphia` / `potential_dysgraphia`) are
**provisional external labels**, not verified clinical ground truth — some source images have incomplete
provenance (Phase 4's finding, carried forward unchanged). Every metric below that uses these labels is
described as "against provisional external labels," never as validated accuracy.

## 10. Evaluation methodology

`backend/ml/analysis/phase7_llm_evaluation.py`, run as:
```
python -m ml.analysis.phase7_llm_evaluation --all --consistency-runs 3 --consistency-subset 10
```
The CNN comparator (Section 11) was loaded directly from Phase 6's already-computed
`external_held_out_results.json["A_baseline"]["held_out_per_image"]` — no CNN inference was rerun. Per the
Phase 7 scope decision, **prompt ablation was skipped** (single fixed prompt used throughout, documented in
`phase7_summary.json.run_metadata.prompt_ablation_performed = false`) to control API cost/time; this is a
deliberate scope choice, not an oversight.

## 11. CNN baseline (on this exact 16/17-image subset)

**MEASURED RESULT.** One image (`Normal_10.jpg`) is excluded from the paired comparison because the LLM call
for it failed after retries (Section 18); the CNN-side numbers below are recomputed on the same 16-image
subset the LLM was actually scored on, for a fair paired comparison.

| Metric | CNN (`handwriting_cnn_leakage_free_best.pt`) |
|---|---|
| Accuracy vs. provisional labels | 56.25% (9/16) |
| Precision | 56.25% |
| Recall | 100% |
| F1 | 0.72 |
| Positive-prediction rate, `normal` folder (n=7) | **100%** |
| Positive-prediction rate, `potential_dysgraphia` folder (n=9) | 100% |

**INTERPRETATION.** The CNN predicted `potential_dysgraphia` for every single image in this subset,
regardless of folder. Its 100% recall and 56.25% "accuracy" are therefore artifacts of a degenerate,
constant-positive prediction pattern, not evidence of real discrimination — consistent with Phase 6's
finding that the CNN's external behavior is dominated by domain shift rather than learned handwriting
signal. This mirrors the spec's explicit warning: a model that predicts positive for 100% of images must not
be credited with skill merely because the positive-labeled folder is also 100% positive.

## 12. LLM results (primary held-out run, n=17 attempted, 16 classified)

**MEASURED RESULT** (`results/phase7_llm_evaluation/phase7_summary.json`):

| Metric | Value |
|---|---|
| n evaluated | 17 |
| n classified (low/moderate/high) | 16 |
| n `insufficient_evidence` | 0 |
| n provider errors | 1 (`Normal_10.jpg` — exhausted 3 retry attempts during transient free-tier rate-limiting, Section 18) |
| Accuracy vs. provisional labels | **100%** (16/16) |
| Precision / Recall / F1 | 1.0 / 1.0 / 1.0 |
| Confusion matrix | `normal`: 7/7 correct; `potential_dysgraphia`: 9/9 correct |
| Positive-prediction rate, `normal` folder | **0%** (mean risk_score 0.056, median 0.05) |
| Positive-prediction rate, `potential_dysgraphia` folder | 100% (mean risk_score 0.698, median 0.68) |
| Confidence distribution | high: 13, moderate: 3 |
| Ink color breakout | black/gray (n=8): 87.5% positive rate; blue (n=2): 50% positive rate |

See `confusion_matrix.png`, `risk_distribution.png`, `confidence_distribution.png`.

**LIMITATION.** n=16 classified images is a small sample; a single misclassification would move accuracy by
6 percentage points. The ink-color breakout (n=8 vs n=2) is too small to draw a conclusion from and is
reported only because the spec requested it as an analysis dimension.

## 13. CNN vs. LLM comparison

**MEASURED RESULT.**

| | CNN | LLM |
|---|---|---|
| Accuracy vs. provisional labels (same 16 images) | 56.25% | 100% |
| False-positive rate on `normal` images | 100% (7/7) | 0% (0/7) |
| False-negative rate on `potential_dysgraphia` images | 0% (0/9) | 0% (0/9) |
| Raw agreement between CNN and LLM predictions | 56.25% (9/16) | — |
| Cohen's kappa (CNN vs. LLM) | 0.0 (no better than chance) | — |

**INTERPRETATION.** The disagreement is entirely one-directional: every disagreement is a case where the CNN
predicted `potential_dysgraphia` and the LLM predicted `low` on a `normal`-labeled image (Section 14). There
are zero cases of the LLM being "worse" than the CNN in this subset. The near-zero kappa reflects the CNN's
constant-positive behavior rather than genuine LLM/CNN divergence on hard cases.

**LIMITATION.** This is not a paired clinical validation study. Both models are being scored against the same
unverified provisional labels, so "the LLM is more accurate" means "the LLM agrees more with these
particular folder labels" — it does not establish clinical accuracy for either model.

## 14. Failure / disagreement analysis

**MEASURED RESULT.** All 8 CNN/LLM disagreements (7 classification disagreements + 1 LLM provider error) are
recorded in `disagreements.csv`, with no cherry-picking. Every one of the 7 classification disagreements has
the same shape:

| Filename | Provisional label | CNN | LLM |
|---|---|---|---|
| Normal_19.jpeg | normal | potential_dysgraphia (p=0.75) | low (score=0.05) |
| Normal_8.jpg | normal | potential_dysgraphia (p=0.69) | low (score=0.05) |
| Normal_9.jpg | normal | potential_dysgraphia (p=0.54) | low (score=0.05) |
| Normal_21.png | normal | potential_dysgraphia (p=0.95) | low (score=0.12) |
| Normal_14.jpg | normal | potential_dysgraphia (p=0.55) | low (score=0.05) |
| Normal_17.jpg | normal | potential_dysgraphia (p=0.85) | low (score=0.02) |
| Normal_25.png | normal | potential_dysgraphia (p=0.80) | low (score=0.05) |

Plus one LLM provider error:

| Filename | Provisional label | CNN | LLM |
|---|---|---|---|
| Normal_10.jpg | normal | potential_dysgraphia (p=0.66) | *(call failed — rate limited, see Section 18)* |

**INTERPRETATION.** The LLM's stated reasoning for each of these (`disagreements.csv`,
`llm_top_observations`) consistently cites concrete, verifiable observations — e.g. "highly consistent letter
size and shape," "excellent baseline alignment" — rather than generic hedging. Notably, for `Normal_17.jpg`
the LLM additionally observed the sample "is characteristic of a digital font designed to mimic handwriting
rather than actual human handwriting," a specific, checkable claim the CNN has no mechanism to express at
all. This is a qualitative capability difference, not just a numeric one.

## 15. API errors / timeouts

**MEASURED RESULT.** Two distinct real API failure modes were observed during this evaluation:

1. **Transient `503` "high demand"** on `gemini-3.7-flash` before the model was switched to `gemini-3.5-flash`.
2. **`429` free-tier quota exhaustion** on `gemini-3.5-flash` (the account's key is on Gemini's free tier,
   capped at 20 requests/day/model, and separately hit a "prepayment credits depleted" state) during the
   primary run (1 image, `Normal_10.jpg`, exhausted all 3 retries) and heavily during the first two of three
   consistency-experiment passes (13 of 30 attempted calls failed after exhausting retries; see Section 16).
   Quota recovered on its own within the run (the third consistency pass completed 10/10 with zero retries
   needed), consistent with a short-window rate limit rather than a full daily exhaustion.

**LIMITATION.** This is a real, measured reliability concern for the LLM pathway as configured: a free-tier
API key cannot sustain back-to-back research-evaluation-scale traffic (primary run + consistency experiment +
manual smoke tests all against the same key in one session triggered it). A production or larger-scale
deployment would need a paid tier with a higher quota. The application-level error handling itself worked
correctly throughout — every failure was caught, mapped to a clean typed error (`VisionProviderRateLimited`
→ HTTP 429 `vision_provider_rate_limited`), and never fabricated a result or leaked provider internals (see
`backend/tests/test_vision_endpoint.py`, which verifies this with a real live request against the deployed
endpoint in addition to the mocked unit tests).

## 16. Consistency experiment

**MEASURED RESULT.** 10 of the 17 held-out images were run 3 times each at the production temperature (0.2).
Due to the quota exhaustion in Section 15, 13 of the 30 attempted calls failed after exhausting the script's
retry budget — unevenly distributed: 3 images received only 1 successful response (their other attempts were
consumed by rate-limiting), and 7 images received exactly 2 successful responses.

The script's naive `risk_level_unanimous_agreement_rate` metric (which requires all 3 attempts to have
succeeded) reads as **0.0** — this is **not** evidence of inconsistency; it is an artifact of the strict
`len(successful_runs) == 3` threshold combined with API-side call failures, not model disagreement. Recomputed
fairly:

- **Among the 7 images that received ≥2 successful responses: 7/7 (100%) gave an identical `risk_level` across
  every successful attempt.**
- Risk-score variation among successful attempts was small: stdev ranged 0.0–0.065, mean 0.008.
- The remaining 3 images (only 1 successful response each) cannot be assessed for consistency at all — there
  is nothing to compare against.

**LIMITATION.** This is genuinely incomplete data, caused by the API quota issue above, not a clean
consistency measurement. The corrected 100% figure covers 7/10 sampled images, not all 10, and even those 7
were only compared across 2 attempts each (not the intended 3). A cleaner repeat of this experiment on a
paid-tier key, spaced to avoid rate limits, would be needed before treating "the LLM is consistent" as an
established finding rather than a promising-but-partial one. Full per-image detail:
`consistency_results.json`.

## 17. Limitations (consolidated)

- n=16–17 images total; every percentage in this report should be read with that sample size in mind.
- Labels are provisional external labels, not verified clinical ground truth.
- Single provider (Gemini), single model (`gemini-3.5-flash`), single fixed prompt — no cross-provider or
  cross-prompt comparison was performed (ablation was explicitly skipped, Section 4/10).
- The free-tier API key's rate limits materially affected the consistency experiment's completeness and
  would affect any real deployment's reliability.
- The CNN comparator's poor showing here reflects a previously-documented (Phases 4–6) domain-shift failure
  mode specific to this dataset/checkpoint, not a general claim that CNNs are worse than LLMs at this task.
- Latency: median ~9–10s, one outlier at 56s (`latency_distribution.png`) — noticeably slower than the local
  CNN, a real UX/cost consideration for any production use.
- This evaluation was run once (plus the partial consistency repeat); it is not a longitudinal or
  multi-session reliability study.

## 18. Interpretation

**INTERPRETATION.** On this held-out set, the LLM pathway produced a **qualitatively different failure
profile** from the CNN: instead of a domain-shift-driven constant-positive bias, it discriminated correctly
on every classified image and grounded its outputs in specific, human-checkable observations. This is
consistent with the Section 3 hypothesis that a general-purpose multimodal model, unconstrained by this
dataset's specific crop geometry, generalizes better to arbitrary real-world photographs than a CNN trained
on a narrow visual representation.

**LIMITATION.** "100% accuracy" against 16 provisional labels is a strong point estimate but a weak claim —
it is fully consistent with both "the LLM has learned something genuinely useful about handwriting
irregularity" and "these 16 images happened to be visually unambiguous, and provisional labels were easy to
match by any reasonably capable vision model." The experiment as designed cannot distinguish between these
two explanations; a larger, blinded, provenance-verified dataset would be needed to do so.

## 19. Recommendation

**RECOMMENDATION.** The LLM vision pathway is worth continued, larger-scale investigation as a *complement*
to (not replacement for) the CNN pathway. Concretely, before any production consideration: (1) move off the
free-tier API key to remove the reliability confound documented in Sections 15–16; (2) expand the evaluation
to a larger, provenance-verified external set; (3) run the skipped prompt ablation on the `dev` split; (4)
repeat the consistency experiment cleanly. The existing CNN pathway should remain the production default
throughout any such follow-up work.

## 20. Production-readiness decision

**Decision category: B — Promising but insufficient evidence.**

**RECOMMENDATION / justification.** The measured signal is strong and directionally consistent (100% accuracy
on 16 provisional labels, 0% false-positive rate on a subset where the CNN has a 100% false-positive rate,
100% risk-level agreement among the consistency pairs that could be measured), which is more than a marginal
result. However, per Section 31 of the Phase 7 plan, "higher external accuracy" alone does not justify
Category A: the sample is small (n=16–17), the labels are provisional/unverified, only one provider/model/
prompt was tested, the consistency experiment was materially degraded by API quota issues, and the CNN
comparator's near-zero performance here is a known, previously-documented domain-shift artifact rather than a
strong baseline to beat. Category B — promising, real, but not yet sufficient evidence for a production
integration decision — is the honest read of this evidence.

---

*Generated as part of Phase 7. Does not supersede or modify the production CNN pathway
(`models/cnn/handwriting_cnn_leakage_free_best.pt`), which remains unchanged and is the system's default.*
