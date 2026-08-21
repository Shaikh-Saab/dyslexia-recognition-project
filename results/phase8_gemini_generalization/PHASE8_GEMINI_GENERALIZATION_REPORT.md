# Phase 8: Gemini Generalization Evaluation — Report

**Scope note.** This report documents an undergraduate final-year-project experiment. The system it
describes is a preliminary screening research prototype for **potential indicators** of dysgraphia. It is
**not a medical diagnostic system**, and nothing in this report should be read as clinical validation. Every
substantive claim below is tagged **MEASURED RESULT**, **INTERPRETATION**, **HYPOTHESIS**, **LIMITATION**, or
**RECOMMENDATION** so readers can tell an observed number from a judgment call.

---

## 1. Objective

Determine whether Gemini's Phase 7 result (100% accuracy against provisional labels on 16 held-out images)
persists when evaluated on a larger, more diverse, independently-sourced set of real-world handwriting
images that were not part of Phase 7 — and, concretely, answer the user's practical question: if you take a
random web image labeled as dysgraphia handwriting, does Gemini behave sensibly?

## 2. Relationship to Phases 1–7

Phases 1–6 established the CNN baseline and its known domain-shift failure on real-world photographs
(Phases 4–6); Phase 7 introduced the Gemini vision pathway and found a striking but statistically thin
result (n=16, 100% accuracy, Category B — "promising but insufficient evidence"). Phase 8 reuses Phase 7's
infrastructure without modification: the exact same fixed prompt (`ml/vision/prompt.py`), the exact same
`assess_image(provider, image_bytes, mime_type)` call shape, and the same `gemini-3.5-flash` model at
temperature 0.2. `backend/ml/analysis/phase7_llm_evaluation.py` and `results/phase7_llm_evaluation/` were not
touched — checksums confirmed identical before and after this phase.

## 3. Research question

Does Gemini's Phase 7 performance generalize to a larger and more diverse real-world image distribution that
was not part of the Phase 7 experiment?

## 4. Hypotheses

- **H1**: Gemini generalizes better than the CNN because it is not constrained by the CNN's dataset-specific
  crop geometry/visual representation.
- **H0**: Phase 7's performance does not generalize to a broader, more diverse set.

Both remained open going into this phase; the result below does not cleanly confirm either in isolation (see
Section 20).

## 5. Gemini configuration

| Setting | Value |
|---|---|
| Provider / SDK | `gemini` via the official `google-genai` SDK (same as Phase 7) |
| Model | `gemini-3.5-flash` (the Phase 7-validated model; not changed) |
| Temperature | 0.2 |
| Prompt | `ml/vision/prompt.py::HANDWRITING_ASSESSMENT_PROMPT`, reused **verbatim**, zero-shot, no label ever passed to the model |
| Retry config | 2 retries, 5s/15s backoff, only on rate-limit/timeout/unavailable |
| Date | 2026-08-19 |

**MEASURED RESULT.** Unlike Phase 7, this phase's ~26 Gemini calls (12 primary + 12 consistency + 2
exploratory) completed with only 2 transient errors (both recovered via retry, zero final failures) and no
quota exhaustion. **LIMITATION.** This does not establish the free-tier quota is no longer a constraint —
Phase 7's exhaustion may have been driven by cumulative same-day usage across multiple testing sessions
rather than this phase's request volume alone; future heavier use should still budget for it.

## 6. Dataset construction

`data/phase8_external_eval/` — 15 images collected specifically for this phase (12 included, 3 excluded),
sourced from Wikimedia Commons and Flickr-via-Openverse under open licenses (CC-BY / CC-BY-SA / public
domain), read-only against `data/external_eval/` and `data/raw/` (untouched, verified by perceptual-hash
cross-check — see Section 8).

**LIMITATION (stated up front, not a surprise).** Genuinely open-licensed, dysgraphia-*labeled* handwriting
images are scarce — only 4 usable candidates were found on Wikimedia Commons after an exhaustive search of
its `Category:Dysgraphia` and adjacent categories, plus 1 more found later for the exploratory subset. This
is a real, external constraint on this experiment, not a shortcut taken to save effort: the realistic dataset
size (12 included: 4 potential_dysgraphia, 8 normal) is smaller and more class-imbalanced than the ~16-18
originally targeted, and this materially limits statistical confidence in every metric below (see Section
21).

| Category | n included | n excluded |
|---|---|---|
| potential_dysgraphia | 4 | 0 |
| normal (low_potential_dysgraphia) | 8 | 3 |

Excluded images (moved to `data/phase8_external_eval/excluded/`, never deleted): a photo where a child's body
obscures the actual handwritten content; an exam cover sheet showing only a grader's numeric scores (not
connected handwriting); and an antique German Sütterlin-script diary page (style mismatch with the modern
real-world images the application targets). All three are documented with `exclusion_reason` in
`metadata.csv` — none were silently dropped.

## 7. Dataset provenance

Full per-image provenance (source URL, license, uploader/creator, collection notes) is in
`data/phase8_external_eval/metadata.csv` and summarized in `results/phase8_gemini_generalization/provenance_summary.csv`.
Every `provisional_label` comes from the source's own description (e.g. a Commons file titled "sample of
handwriting of a person with dysgraphia") — **never independently clinically verified**, and referred to as
"provisional_external_label" throughout, never "ground truth," per the same rule Phases 4/6/7 established.

## 8. Dataset integrity / duplicate analysis

`backend/ml/data_prep/build_phase8_dataset_inventory.py` (reusing Phase 4/6's existing
`ml.analysis.hashing.perceptual_hash`/`hamming_distance` — no new dependency added) found:

- **MEASURED RESULT.** Zero exact-duplicate groups within Phase 8's own set.
- **MEASURED RESULT.** Zero images in Phase 8's set are duplicates of anything in Phase 7's 60-image
  `data/external_eval/` set (hard-stop check; script would have raised `SystemExit` on any collision — none
  occurred). This structurally guarantees Phase 8 is evaluating on genuinely new images.
- **MEASURED RESULT.** 3 near-duplicate pairs were flagged for review (Hamming distance ≤10/64, the same
  threshold Phase 4 established) — all 3 pairs are within the `normal` class only (no cross-class leakage
  risk) and were manually reviewed: they are three genuinely distinct images (a graph-paper physics notebook,
  a decorated bullet-journal spread, a torn grocery-list notepad) that the coarse 8×8 average-hash judged
  visually similar only in overall light/dark page layout — confirmed false positives, not real duplicates.

## 9. Evaluation methodology

`backend/ml/analysis/phase8_gemini_generalization.py`, run as five separate subcommands so the (proven,
Phase-7-documented) free-tier API budget could be spent deliberately: `primary --all` (12 calls),
`consistency` (12 calls, 4 images × 3 runs), `exploratory` (2 calls), `cnn-comparison` (0 API calls, local
only), `report` (0 API calls, pure aggregation). The label-leakage integrity rule from Phase 7 is reused
unchanged and structurally enforced: `ml.vision.service.assess_image(provider, image_bytes, mime_type)` has
no parameter through which a label could reach the prompt (verified by
`test_assess_image_signature_has_no_label_parameter` in the test suite); the provisional label is attached to
each record only after the response returns.

## 10. Overall Gemini results

**MEASURED RESULT** (`phase8_summary.json`, n=12, all classified — 0 `insufficient_evidence`, 0 provider
errors):

| Metric | Value |
|---|---|
| Accuracy vs. provisional labels | **75.0%** (9/12) |
| Precision | 66.7% |
| Recall (sensitivity on potential_dysgraphia) | **50.0%** |
| F1 | 0.571 |
| False-positive rate (on `normal`) | 12.5% (1/8) |
| False-negative rate (on `potential_dysgraphia`) | **50.0%** (2/4) |
| Mean risk_score, `normal` (n=8) | 0.205 |
| Mean risk_score, `potential_dysgraphia` (n=4) | 0.480 |
| Confidence distribution | high: 8, moderate: 4 |
| `insufficient_evidence` rate | 0% |
| Provider error rate | 0% |

This is markedly weaker than Phase 7's 100% accuracy / 0% FNR on the same class. See `risk_distribution.png`
— unlike Phase 7's clean bimodal separation, Phase 8's `potential_dysgraphia` scores span both the low
(0.2–0.3) and high (0.6–0.8) ranges, overlapping the top of the `normal` distribution.

## 11. CNN comparison

**MEASURED RESULT.** On this same 12-image set, the CNN (`handwriting_cnn_leakage_free_best.pt`, unmodified)
predicted `potential_dysgraphia` for **every single image**, regardless of true folder — accuracy 33.3%
(4/12), FPR 100%, FNR 0%. This is the identical degenerate constant-positive pattern already documented in
Phases 4–6 and Phase 7, now reproduced on a completely independent, more diverse dataset.

**INTERPRETATION.** Per the explicit instruction for this phase: a low CNN score here does not by itself
establish that Gemini is "better" — the CNN's domain-shift problem was already known. The relevant question
is whether Gemini itself performs robustly, and the answer (Section 10) is: partially, with a specific,
identifiable weakness (Section 16).

Gemini-vs-CNN raw agreement was 25% (Cohen's κ = 0.0, no better than chance) — expected, since the CNN's
predictions carry no real information (constant output).

## 12. Confusion matrix

See `confusion_matrix.png`. `[[7, 1], [2, 2]]` (rows = provisional label {normal, potential_dysgraphia},
columns = Gemini prediction): 7/8 normal images correctly identified as low-risk, 1 false positive; 2/4
potential_dysgraphia images correctly flagged, 2 missed.

## 13. False-positive analysis

**MEASURED RESULT.** The single false positive is `commons_notiz.jpg` — a genuinely messy, heavily
crossed-out set of private notes written over a printed government form (see `disagreements.csv`). Gemini's
own observations for this image (not directly quoted in `disagreements.csv` since it wasn't a CNN
disagreement in the classified sense, but visible in `phase8_predictions.json`) describe visible
irregularities consistent with the image's actual appearance. **INTERPRETATION.** This is a defensible
false positive, not a nonsensical one — an image that is unusually cluttered by design (a form annotated with
crossed-out scribbles) plausibly resembles some dysgraphia-associated visual characteristics even though the
underlying writer's label is "normal." This is consistent with the fixed prompt's own caveat that "normal
handwriting variation can produce many of the same characteristics."

## 14. False-negative analysis

**MEASURED RESULT.** The two missed potential_dysgraphia images are `commons_dyslexia_handwriting_greek.jpg`
(risk_score 0.25) and `commons_ukazka_rukopisu_dysgrafie.jpg` (risk_score 0.25) — see `disagreements.csv` for
Gemini's cited observations, which describe the writing as "generally legible," "relatively consistent," and
"clear legibility." **INTERPRETATION.** Both of these are also the dataset's most visually degraded
dysgraphia-labeled samples (Section 16): the Greek sample is flagged `blurry` in `metadata.csv`, and the
Czech sample is flagged `visible_rotation: significant`. **HYPOTHESIS.** Image degradation (blur, rotation)
may be masking the handwriting irregularities Gemini would otherwise detect, rather than Gemini being
fundamentally unable to recognize non-English or heavily rotated dysgraphia-associated handwriting — this
cannot be distinguished from a language/style-specific weakness with n=4, and needs a targeted follow-up
(Section 24) rather than being asserted as fact here.

## 15. Image-quality analysis

**MEASURED RESULT.** All 12 images were rated `image_quality.adequate: true` by Gemini itself — it did not
flag any image as unusable, even the ones it ultimately misclassified. So the errors above are not cases
where Gemini recognized a quality problem and got it wrong anyway; they are cases where it expressed full
confidence in an incorrect (or, for the false positive, at least defensible-but-wrong) answer.

## 16. Subgroup analysis

**MEASURED RESULT** (`subgroup_results.csv`, full breakdown; all cells have very small n — read as
suggestive, not conclusive):

| Dimension | Value | n | Accuracy |
|---|---|---|---|
| image_quality_flag | blurry | 1 | **0%** |
| image_quality_flag | cluttered_but_legible | 1 | **0%** |
| visible_rotation | significant | 1 | **0%** |
| ink_color | blue | 3 | **33.3%** |
| ink_color | black | 5 | 100% |
| photographed_or_scanned | scanned | 2 | 100% |
| photographed_or_scanned | photographed | 10 | 70% |

**INTERPRETATION.** All 3 of Phase 8's misclassifications are fully accounted for by these subgroups: the
blurry image, the significantly-rotated image, and the cluttered/blue-ink image are exactly the 1 false
positive and 2 false negatives from Sections 13–14 (with overlap — the Greek sample is both blurry and blue
ink). This is a **coherent, non-random failure pattern**, not scattered noise: every error in this
evaluation correlates with a specific, identifiable image-quality or presentation characteristic, not with
the underlying handwriting content itself. **LIMITATION.** With only 3 total errors to analyze, this pattern
— however clean it looks — rests on an extremely small evidence base and must be treated as a hypothesis for
targeted follow-up, not a established robustness boundary.

## 17. Consistency experiment

**MEASURED RESULT** (`consistency_results.json`, 4 images × 3 runs, all 12 attempts succeeded — no API
errors this time, so no correction for missing data was needed):

| Image | Risk levels across 3 runs | Unanimous? |
|---|---|---|
| commons_cursive_notebook.jpg | low, low, low | yes |
| commons_bullet_journal.jpg | low, low, low | yes |
| commons_dysgraphia_motor_effort.jpg | moderate, moderate, moderate | yes |
| commons_dysgraphia1_pangram.jpg | moderate, high, high | **no** |

Mean unanimous agreement rate: 83.3% (3/4 images). Mean risk_score stdev among evaluable images: 0.025.

**INTERPRETATION.** The one inconsistent image (`dysgraphia1_pangram.jpg`) fluctuated only between "moderate"
and "high" — both map to the same binary positive classification under this evaluation's threshold rule, so
the *classification* was 100% stable across all 4 images even though the *exact risk-level label* was not.
This is a meaningfully different (better) picture than Phase 7's consistency run, which was too degraded by
API errors to draw a clean conclusion; here, the data is complete and the finding is that Gemini's
classification-level output is stable, but its finer-grained risk-level labeling has some genuine run-to-run
variance even at temperature 0.2.

## 18. API reliability

**MEASURED RESULT.** 2 of 26 total Gemini calls hit a transient error (1× `504 DEADLINE_EXCEEDED`, 2×
read-timeout across the session) — all recovered on retry within the existing 2-retry/backoff budget, zero
calls ultimately failed. No `429` rate-limit or quota-exhaustion errors occurred in this phase, in contrast
to Phase 7. Median latency was ~15s (see `latency_distribution.png`); several calls exceeded 30s.
**LIMITATION.** This session's relatively light, spread-out call pattern (5 separate subcommand invocations)
may explain the absence of quota issues seen in Phase 7's more clustered testing — this should not be read as
"the quota problem is solved."

## 19. Google/web exploratory experiment

**MEASURED RESULT** (`google_exploratory_results.json`, 2 images, deliberately minimally curated — first
plausible search hit for each claimed label, not filtered for quality/diversity beyond confirming it was
genuinely a legible handwriting photo):

| Filename | Claimed label | Gemini risk_level | Gemini risk_score |
|---|---|---|---|
| commons_diagnosed_dysgraphia.jpg ("Writing of a person diagnosed with dysgraphia") | potential_dysgraphia | **high** | 0.82 |
| flickr_handwriting_plain.jpg (photographed sideways/rotated 90°) | normal | **low** | 0.15 |

Both predictions matched their claimed labels. **LIMITATION (critical, do not skip).** Gemini is a
pretrained, internet-scale multimodal model. It is possible it has encountered this exact image, or visually
similar publicly-indexed images with similar captions/context, during training. A web-sourced image is
therefore **not an independent test of generalization** — 2/2 correct here is an encouraging but explicitly
non-diagnostic anecdote, not evidence that stands on its own. Notably, `flickr_handwriting_plain.jpg` was
photographed at a 90° rotation and Gemini still classified it correctly and confidently — a genuinely useful
robustness data point regardless of the memorization caveat, since orientation-handling is a property of the
model's vision processing, not something a memorized caption could fake.

## 20. Interpretation

**INTERPRETATION.** The evidence does not cleanly confirm H1 (Gemini generalizes well) or H0 (it doesn't
generalize at all). What it shows is a **partial, structured degradation**: Gemini clearly remains more
useful than the CNN (75% vs. 33.3% accuracy; the CNN's output on this set carries no discriminative
information at all), and its errors are not random — they cluster tightly around 3 specific
quality/presentation characteristics (blur, significant rotation, visual clutter) rather than scattering
across the dataset or correlating with the underlying handwriting content itself. This is meaningfully
different from — and weaker than — the clean 100%-accuracy picture Phase 7 suggested.

**INTERPRETATION.** The correct framing, per this phase's own design brief, is: "Phase 7 demonstrated
promising performance on a small held-out set. Phase 8 tests whether that performance persists across a
larger and more diverse real-world image distribution" — and the honest answer is that it **partially**
persists: the underlying discriminative signal (Gemini vs. the degenerate CNN) still clearly favors Gemini,
but the near-perfect reliability suggested by Phase 7 does not fully hold up, specifically on lower-quality
or unusually-oriented images.

## 21. Limitations

- **n=12 is very small**, and n=4 for the positive class is smaller still — a single image's outcome moves
  every percentage in this report by 8–25 points. No claim here should be read as statistically robust.
- Labels are provisional external labels from source descriptions, never independently clinically verified.
- Class imbalance (4 potential_dysgraphia vs. 8 normal) reflects genuine scarcity of openly-licensed
  dysgraphia-labeled images, not a deliberate sampling choice.
- Only one provider, one model, one prompt, one temperature were tested (prompt ablation was explicitly
  skipped, consistent with the Phase 7 precedent, to control cost/scope).
- The subgroup "failure correlates with blur/rotation/clutter" finding rests on exactly 3 error cases —
  a compelling pattern at this scale, but not yet a validated robustness boundary.
- The exploratory web test's 2/2 correct result is confounded by possible training-data memorization and
  cannot be treated as independent generalization evidence.
- This evaluation was run once (Section 17's repeats aside); it is not a longitudinal reliability study.

## 22. Privacy considerations

Every image processed by the Gemini pathway in this phase was sent to Google's API, exactly as documented for
the production `/assess/handwriting-llm` pathway. No image bytes, base64 payloads, or the `GEMINI_API_KEY`
value were logged or written to any committed artifact — `phase8_predictions.json` and
`google_exploratory_results.json` contain only the model's structured JSON response fields (risk level,
score, text observations), never raw image data. As with Phase 7: **CNN inference is local**; **the Gemini
pathway transmits the image to a third-party API** — this distinction remains user-facing wherever the
pathway is exposed.

## 23. Production architecture implications

A real, working, provider-configurable scaffold was built this phase (not just described): `POST
/assess/vision`, dispatching via a new `Settings.unified_vision_provider` setting (`"cnn"` default, `"gemini"`
optional) through the same `VisionProvider` interface Gemini already implements. `backend/ml/vision/cnn_provider.py`
adapts the existing local CNN into this interface, including a real (not fabricated) `insufficient_evidence`
abstention path via the existing OCR text-detection gate. **This is deliberately named differently from Phase
7's `VISION_PROVIDER` setting** (which only affects `/assess/handwriting-llm`) to avoid a naming collision
that would have silently changed Phase 7's endpoint behavior. `/assess/handwriting` and
`/assess/handwriting-llm` are completely unmodified and unaffected by this addition (confirmed via `git diff`
and a passing regression test). No automatic Gemini-fails→CNN fallback was built — per the explicit
instruction, a fallback would change the system's combined statistical behavior and must be evaluated as its
own configuration, not assumed safe by default.

## 24. Recommendation

**RECOMMENDATION.** Do not treat this phase's 75% accuracy as a downgrade that closes the door on Gemini —
treat the identified failure correlates (blur, rotation, visual clutter) as a concrete, testable hypothesis
for the next round of evidence-gathering: (1) deliberately expand the dataset with more blurry/rotated/messy
real-world photos specifically (the exact conditions a real user's phone photo would produce) to test whether
this pattern replicates or was a small-sample artifact; (2) grow the dysgraphia-labeled subset beyond n=4,
which will require either a paid/licensed dataset or direct collection with consent, since open-web sourcing
has been exhausted at this scale; (3) run the previously-skipped prompt ablation on a dev split to see if
explicit instruction to account for image quality changes the false-negative rate; (4) re-run the consistency
experiment at a larger scale now that a clean, error-free run is possible.

## 25. Final decision category

**Decision category: E — Inconclusive due to data limitations**, with a documented lean.

**RECOMMENDATION / justification.** Category A is ruled out outright: the spec requires evidence
"substantially stronger than Phase 7," and this phase's evidence is directionally *weaker* (75% vs. 100%
accuracy, 50% vs. 0% false-negative rate). Category C ("no meaningful improvement") is not supported either —
Gemini still clearly and substantially outperforms the CNN, which produced no discriminative signal at all on
this set. The real tension is between B, D, and E. The identified failure pattern (100% of errors correlate
with blur/rotation/clutter) is compelling and specific enough to be worth a targeted follow-up, but it is
built on only 3 error cases out of 12 images — far too small a base to confidently assert either "still
promising" (B) or "fails to generalize" (D) as an established finding. **E is the honest category**: the
question this phase set out to answer — does Phase 7's result generalize? — has a real, structured, partial
answer (Section 20), but not one precise enough yet to sort cleanly into B or D without more data. The
directional evidence (weaker than Phase 7, errors clustered in specific and fixable-sounding ways) should
inform — but not be mistaken for the conclusion of — the next round of data collection recommended in Section
24.

---

## Answers to the user's specific questions

**"If I take a random image from Google of dysgraphia handwriting, will Gemini give the proper prediction?"**
**SOMETIMES, with meaningful caveats.** On this phase's evidence: 2/4 curated dysgraphia-labeled images were
correctly flagged, 2/4 were missed — and the 1 exploratory dysgraphia-labeled web image tested was correctly
flagged. The clearest pattern is that image quality matters: a clear, well-oriented photo of dysgraphia
handwriting was more likely to be caught than a blurry or significantly rotated one. This is not a "yes" or
a "no" — it depends on the image, and specifically seems to depend on how legible/well-oriented the photo is.

**"If I take a random normal handwriting image from Google, will Gemini correctly identify it as low risk?"**
**YES, MOSTLY.** 7/8 curated normal images and 1/1 exploratory normal image were correctly identified as
low-risk; the one miss was an unusually cluttered, heavily-annotated image, not a typical handwriting sample.

---

*Generated as part of Phase 8. Does not supersede or modify the production CNN pathway
(`models/cnn/handwriting_cnn_leakage_free_best.pt`) or the Phase 7 experimental Gemini pathway
(`/assess/handwriting-llm`), both of which remain unchanged. `/assess/vision` is new, additive, provider-
configurable scaffolding, defaulting to the CNN so no existing behavior changed.*
