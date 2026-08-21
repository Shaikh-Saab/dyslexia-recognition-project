# Pre-Registered, Leakage-Controlled Evaluation: Gemini vs. CNN on the Mendeley Test Split

**Scope note.** This report documents a research experiment within an undergraduate final-year-project
prototype for **potential indicators** of dysgraphia. It is **not a medical diagnostic system**, and nothing
here constitutes clinical validation. Every substantive claim is tagged **MEASURED RESULT**,
**INTERPRETATION**, **HYPOTHESIS**, **LIMITATION**, or **RECOMMENDATION**.

**Framing, repeated because it must not be lost when this result is cited elsewhere:** this evaluation is
**leakage-controlled for Gemini** (no Gemini decision — prompt selection, threshold, provider choice — was
ever influenced by these 37 images) but is **not an independent, out-of-distribution generalization test**.
It uses the CNN's own held-out test split from the same dataset family and controlled visual style (black
background, white ink, narrow 2–3-line crops) as the CNN's training data. Results here speak to Gemini's
sensitivity **on this dataset's visual style**, not to realistic-photo robustness (blur/rotation/clutter),
which remains exactly as data-starved (n=4–5 positive examples project-wide) as after the Phase 8 Follow-up.

---

## 1. Objective

Obtain a properly-powered (n=17 positive, vs. the prior n=4), uncertainty-quantified measurement of Gemini's
sensitivity, and test whether the Phase 8 Follow-up's frozen structured prompt (B) changes that sensitivity —
using a pre-registered design that could not be tuned after seeing results.

## 2. Relationship to prior phases

Phase 7 (n=16, thin) → Phase 8 (n=12, independently-sourced, 75% accuracy, 50% FNR) → Follow-up (n=6, all
normal, structured prompting cut false positives 66.7%→20%, sensitivity untested). This evaluation is the
next, final step recommended by that chain's own research-planning analysis. **Nothing in
`results/phase7_llm_evaluation/`, `results/phase8_gemini_generalization/`, `results/phase8_followup/`, or
`data/phase8_external_eval/` was read, modified, or re-scored** — confirmed by checksum/file-count comparison
before and after this work.

## 3. Pre-registration

Written and locked before any Gemini API call (verified by `preflight` subcommand, printed hashes in
`results/gemini_mendeley_evaluation/` run logs):
- **Prompt A** imported directly from `ml.vision.prompt.HANDWRITING_ASSESSMENT_PROMPT` (sha256
  `779a6c8e...b287`) — the unmodified historical baseline.
- **Prompt B** imported directly from `ml.analysis.phase8_followup_prompts.PROMPT_B_STRUCTURED` (sha256
  `439a0559...9752f`) — the Follow-up's frozen winner, unedited.
- **Interpretation framework**, fixed in advance: if B's recall is materially higher than A's (non-overlapping
  or clearly favorable CIs) → report improved sensitivity *on this dataset's style only*; if statistically
  indistinguishable → report that the Follow-up's normal-image improvement did not translate to sensitivity
  here; if materially lower → report the trade-off honestly. **Under no outcome does
  `unified_vision_provider` change from `"cnn"`.**

## 4. Dataset

`data/processed_leakage_free/test/` — 37 images (17 `potential_dysgraphia`, 20 `low_potential_dysgraphia`),
the CNN's own leakage-verified, group-stratified test split, the exact set
`results/leakage_free_evaluation/test_metrics.json`'s 86.49%-accuracy baseline was computed on. Labels come
from the dataset's own participant-recruited collection (Mendeley "Potential Dysgraphia Handwriting Dataset,"
CC-BY-NC) — referred to as **dataset-provided labels**, never "ground truth," consistent with this project's
established convention, since they were never independently re-verified by this project.

## 5. Filename-mapping verification (pre-flight, before any API call)

`backend/ml/data_prep/build_mendeley_test_mapping.py` mapped and byte-verified all 37 processed-test
filenames against `data/raw/Dataset_Dysgraphia_Handwriting/` — **all 37 pairs are byte-identical** (the
"processed" test copies are literal unmodified copies of the raw originals; verified by SHA-256, not
assumed). Zero missing, ambiguous, duplicated, or class-mismatched mappings — the script would have hard-
stopped (`SystemExit`) on any such finding; none occurred. Full inventory: `filename_mapping.json`.

## 6. Experimental controls

Both prompts flow through `ml.vision.service.assess_image(provider, image_bytes, mime_type)` — the same
zero-label-parameter call shape Phase 7/8/Follow-up already established structurally prevents any dataset
label from reaching the model. The dataset label was attached to each record only after the response
returned, purely for scoring.

## 7. CNN baseline on this split

**MEASURED RESULT** (re-derived per-image via `ml.cnn.inference.predict_image` on the frozen checkpoint —
a deterministic, read-only forward pass, not retraining; no per-image file existed before this evaluation,
only the aggregate `test_metrics.json`; the per-image results summed to 32/37 = 86.49% accuracy, exactly
matching the recorded aggregate — confirming the reproduction is correct):

| Metric | Point estimate | 95% CI (Clopper-Pearson) |
|---|---:|---:|
| Accuracy | 86.5% | [71.2%, 95.5%] |
| Recall (sensitivity) | 82.35% | [56.6%, 96.2%] |
| Specificity | 90.0% | [68.3%, 98.8%] |

## 8. Overall Gemini results

**MEASURED RESULT** (`evaluation_summary.json`; 1 provider error per prompt — both DNS-resolution network
blips, not rate-limiting or model refusal — correctly excluded from classified metrics, n=36 classified per
prompt; zero `insufficient_evidence` outputs from either prompt on this dataset):

| Metric | Prompt A (baseline) | Prompt B (structured) |
|---|---:|---:|
| n classified | 36 | 36 |
| Accuracy | 91.7% [77.5%, 98.2%] | 83.3% [67.2%, 93.6%] |
| Recall (sensitivity) | **81.25%** [54.4%, 96.0%] | **68.75%** [41.3%, 89.0%] |
| Specificity | 100% [83.2%, 100%] | 95.0% [75.1%, 99.9%] |
| False-positive rate | 0% [0%, 16.8%] | 5.0% [0.1%, 24.9%] |
| False-negative rate | 18.75% [4.0%, 45.6%] | 31.25% [11.0%, 58.7%] |
| Precision | 100% [75.3%, 100%] | 91.7% [61.5%, 99.8%] |
| F1 (point estimate only) | 0.897 | 0.786 |

## 9. Paired CNN-vs-Gemini comparison

**MEASURED RESULT** (both models scored on the identical 36 paired images per prompt):

| | Prompt A vs. CNN | Prompt B vs. CNN |
|---|---:|---:|
| Both correct | 29 | 27 |
| Both incorrect | 1 | 2 |
| Gemini-only correct | 4 | 3 |
| CNN-only correct | 2 | 4 |
| McNemar's exact p-value | 0.6875 | 1.0 |

**Neither prompt's error pattern differs significantly from the CNN's** (both p ≫ 0.05). Prompt A's point-
estimate recall (81.25%) is essentially identical to the CNN's own recall (82.35%) on this identical set.

## 10. Confusion matrices

`confusion_matrix_A_baseline.png`: `[[20,0],[3,13]]`. `confusion_matrix_B_structured.png`: `[[19,1],[5,11]]`.
See `recall_comparison.png` for the CI-annotated recall comparison across CNN, Prompt A, and Prompt B —
visibly wide, substantially overlapping intervals across all three.

## 11. False-positive analysis

**MEASURED RESULT.** The single false positive (Prompt B only; Prompt A had zero) is `LPD (116).jpg`. Gemini's
cited observations describe genuine visible irregularities ("inconsistent spacing," "variable letter size").
The CNN correctly called this image `low_potential_dysgraphia`. **INTERPRETATION.** Structured prompting made
Gemini somewhat more willing to flag minor visual irregularities as concerning on this image — a real,
specific instance of the trade-off, not a random fluctuation.

## 12. False-negative analysis

**MEASURED RESULT** (`error_analysis.csv`). 3 false negatives under Prompt A (`PD (1)`, `PD (52)`, `PD (62)`)
and 5 under Prompt B (the same 3 plus `PD (109)`, `PD (25)`). In nearly every case, Gemini's own cited
observations describe the handwriting as "highly legible," "well-aligned," "consistent" — a genuine visual
assessment that the sample looks unremarkable, not an obvious miss of clear irregularity.

**INTERPRETATION.** Two of these five images (`PD (1)`, `PD (52)`) were correctly classified by the CNN,
which was trained specifically on this dataset's visual statistics — a legitimate, real finding: the CNN
retains genuine dataset-specific signal here (unsurprising, given its training distribution), which a
zero-shot general-purpose model without that training exposure does not automatically replicate.

**HYPOTHESIS, clearly labeled as such, not asserted as fact.** The Mendeley dataset's `potential_dysgraphia`
label likely reflects clinical/participant-level criteria (motor effort, writing speed, referral context)
that are not fully recoverable from a single static image — meaning some of these "misses" may reflect a
genuine limitation of *any* image-only assessment (including the CNN's, which only achieves 82.35% recall
itself) rather than a Gemini-specific weakness. This cannot be distinguished from true model error with the
evidence available here.

## 13. Consistency

**MEASURED RESULT** (`consistency_results.json`; 6 images × 3 runs, frozen Prompt B, all 18 calls succeeded):
5/6 images perfectly stable; 1 image (`PD (110)`) fluctuated `low → moderate → low`. Mean risk-level agreement
83.3%, identical to mean binary-classification agreement (83.3%) since this fluctuation **did cross the
positive/negative boundary** — unlike every prior consistency experiment in this project (Phase 7/8/Follow-up),
where fluctuations stayed within one side of the line. **LIMITATION.** This is a more concerning instability
pattern than previously observed, though based on a single fluctuating image out of 6 tested.

## 14. CNN comparison

Already covered in Sections 7–9 as a proper paired comparison (McNemar's test), not a repeated "CNN is bad"
demonstration — consistent with this project's established framing that the CNN's domain-shift weakness on
*out-of-distribution* photos is already established and not the subject here. On its own training-family
distribution, the CNN performs respectably (86.5% accuracy) and is not statistically distinguishable from
Gemini on this identical set.

## 15. API reliability

**MEASURED RESULT.** 74 primary calls + 18 consistency calls = 92 total, across 12 transient retries (all
recovered) and 2 final provider errors (both `getaddrinfo failed` — local DNS resolution blips, not Gemini-
side rate limiting or refusal). No quota exhaustion occurred in this session.

## 16. Limitations

- Same-dataset-family evaluation, not an independent generalization test (Section header framing).
- n=16–17 positive examples is a real improvement over n=4 but still modest — every CI above is wide.
- Labels are dataset-provided, not independently clinically re-verified.
- Only two prompts were compared; no further variants were tried (by design, per the pre-registered scope).
- The Mendeley dataset is a published, DOI-indexed academic dataset; Gemini's pretraining corpus may have
  encountered it — a memorization risk analogous to, though likely lower than, the Follow-up's web-image
  caveat, not ruled out here.
- Realistic-photo-condition robustness (blur/rotation/clutter) remains untested at this dataset's scale —
  this evaluation cannot and does not speak to it.
- F1's confidence interval was not computed (a ratio of correlated counts; noted, not silently omitted).

## 17. Interpretation

**INTERPRETATION.** Per the pre-registered framework (Section 3): Prompt B's recall point estimate (68.75%)
is numerically lower than Prompt A's (81.25%), and B also shows a worse false-positive rate — not a clean
sensitivity/specificity trade-off, just numerically worse on both axes on this run. However, the two
recall CIs overlap substantially ([41.3%,89.0%] vs. [54.4%,96.0%]), so this is **not a statistically
established difference** at this sample size. The honest report, per the pre-registered rule, is: *the
direction favors Prompt A over Prompt B here, but the two are not statistically distinguishable* — closer to
the "indistinguishable" branch than the "materially lower, clearly established" branch of the pre-registered
framework, and reported as such rather than forced into either extreme.

**INTERPRETATION.** Separately, and arguably more decision-relevant: **neither prompt shows a statistically
significant recall advantage over the CNN** on this identical set (McNemar p=0.6875 and p=1.0). This directly
fails to meet the pre-registered production-decision criterion (a materially and significantly higher recall
than the CNN's own 82.35%, Section 9 of the research plan) — on its own training-family distribution, Gemini
does not demonstrate superior sensitivity to the CNN.

## 18. Production implications

`unified_vision_provider` remains `"cnn"` — this experiment's outcome does not meet the pre-registered bar for
even discussing a change (Section 17). No production code was touched: confirmed via `git diff` showing zero
changes to `ml/vision/gemini_provider.py`, `ml/vision/prompt.py`, `ml/vision/service.py`,
`app/config.py`'s `unified_vision_provider` default, `routes_handwriting.py`, `routes_vision.py`, or
`routes_vision_unified.py`.

## 19. Recommendation

**RECOMMENDATION.** This closes the specific evidentiary gap this evaluation was designed to fill: Gemini's
sensitivity, properly powered for the first time, is now measured and is **not** shown to exceed the CNN's on
this dataset's controlled visual style. Combined with the still-unresolved realistic-photo-condition question
(Section 16), there is no basis from this project's evidence to pursue a production change. Per the approved
research plan's Section 10 (Scope Control), **this concludes the planned experimentation** — further
prompt variants, further same-family evaluations, or further open-web sourcing would not address the
remaining gap (realistic-condition data), which requires a licensed or consented data source outside this
FYP's current reach. The next appropriate step is FYP documentation, not another experiment.

## 20. Final decision

`unified_vision_provider` stays `"cnn"`. Gemini remains available as a documented, evaluated, opt-in
experimental path (`/assess/handwriting-llm`, `/assess/vision` with `unified_vision_provider=gemini`), with
its evidence base now including: a small independently-sourced-dataset test (Phase 8), a targeted robustness
probe (Follow-up), and this properly-powered, same-family sensitivity test — none of which establishes
reliable superiority over the CNN once uncertainty is properly quantified, and none of which can speak to
realistic-photo robustness at adequate scale. This is reported as a genuine, honest null-to-mixed result, not
reframed as a success or failure that wasn't measured.

---

*Generated as a standalone evaluation. Does not supersede, modify, or re-score Phase 7, Phase 8, or the Phase
8 Follow-up, all of which remain exactly as originally reported. `unified_vision_provider` remains `"cnn"`.
No new phase was started.*
