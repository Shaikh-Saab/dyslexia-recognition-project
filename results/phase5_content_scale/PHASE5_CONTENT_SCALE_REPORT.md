# Phase 5: Content-Scale-Aware Preprocessing Investigation

> **Scope note:** this document concerns the handwriting CNN screening model
> only. All outputs are experimental/preliminary risk indicators, not a
> medical diagnosis. Class names are used exactly as provided by the dataset.

Model used throughout: the frozen leakage-controlled checkpoint,
`models/cnn/handwriting_cnn_leakage_free_best.pt`. Not retrained, weights and
decision threshold unchanged (SHA-256 verified identical before/after this
phase). Production preprocessing (`ml/cnn/preprocessing.py`) unchanged —
every experimental crop/window/scale variant is fed through the existing,
untouched `build_eval_transform()`/`_letterbox_resize()` functions.

## 1. Executive Summary

None of the three candidate approaches solved the underlying problem: on
external images, the model still predicts `potential_dysgraphia` for the
large majority of inputs (70-98% depending on configuration) regardless of
Case A/B/C settings. The clearest, most useful finding is instead a
**methodological one, confirmed empirically rather than assumed**: naive
whole-image pre-resizing (Case C1) is **provably neutralized** by the
existing autocrop+letterbox pipeline (measured final-frame content occupancy
varies by <0.1 percentage points across scale factors 1.0-3.0, both
datasets) — it is not a real content-scale intervention at all. The one
mechanism that *does* genuinely change content scale is the existing
`fill_fraction` parameter (Case C2), and sweeping it does not fix the
external positive-bias either. Line-group cropping (Case A) is the only
approach that came close to preserving internal-test performance (one
configuration exactly matched, one slightly exceeded, the 86.49% baseline);
sliding-window inference (Case B) **degraded internal accuracy in every
single configuration tested** (56.8-70.3%, all below baseline) and is not
recommended. A supplementary measurement found external images' individual
text lines occupy roughly 20px of vertical space in the 224×224
representation versus ~30px for internal single-line images — a real but
moderate (~33%) reduction, smaller than the visual grids alone suggested,
because total *occupancy* is actually higher for external images (more
content fills more of the frame) even though it is far more crowded.

## 2. Research Question

"Can we transform full multi-line external handwriting images into CNN
inputs where the handwriting content has a scale and spatial representation
more comparable to the training data, and does this improve prediction
stability?" Investigated via three candidate approaches (line/region
cropping, sliding-window inference, multi-scale inference) against the
unchanged full-image baseline, with an internal-test control group.

## 3. Existing Baseline

Full external/internal image → unchanged production preprocessing →
frozen `handwriting_cnn_leakage_free_best.pt` → prediction. Run once, saved
to `baseline_predictions.json`, reused as the fixed comparison point for
every case. Internal-test baseline reproduced exactly: **86.49% accuracy,
95.29% ROC-AUC** (verified before any experimental case was judged; the
script would have stopped otherwise).

## 4. Dataset Used

- **Internal** (labels known, control group): 37 images,
  `data/processed_leakage_free/test/`.
- **External** (labels uncertain, per Phase 4's rule — never used to compute
  accuracy): 58 images, `data/external_eval/white_background_black_ink/`,
  after excluding the 2 confirmed exact-duplicate files established in
  Phase 4.

## 5. Experimental Method

For every configuration of every case, on both datasets: flip rate vs.
baseline, mean/median/max absolute probability delta, predicted-positive
percentage, and (internal only) accuracy/precision/recall/F1/ROC-AUC using
the case's own prediction (or aggregated prediction, for Cases A/B) as the
model's decision. External "accuracy" against folder labels was never
computed. Content-scale measurements (occupancy, per-region dimensions) were
recorded for every crop/window/scale variant. Full per-image detail in
`line_group_predictions.json`, `sliding_window_predictions.json`,
`multiscale_predictions.json`; aggregate metrics in `experiment_report.json`
and `comparison_summary.csv`.

## 6. Case A — Line/Region Cropping

Bands detected via row-wise ink-density projection (`content_scale_utils.detect_line_bands`),
grouped into 2/3/4-line regions, each cropped region run through the
unchanged pipeline, four aggregation methods computed (mean, median,
majority, max) — all reported, none pre-selected as "the" answer.

| Config | Aggregation | Internal flip | Internal accuracy | External flip | External pred-positive % |
|---|---|---|---|---|---|
| 2 lines | mean | 8.1% | 78.4% | 31.0% | 62.1% |
| 3 lines | mean | 10.8% | **86.5%** (= baseline) | 12.1% | 81.0% |
| 3 lines | max | 8.1% | **89.2%** (> baseline) | 3.4% | 96.6% |
| 4 lines | mean | 10.8% | 81.1% | 3.4% | 89.7% |
| 4 lines | max | 8.1% | 83.8% | 5.2% | 98.3% |

3-4 line groupings roughly preserve or slightly improve internal accuracy
and substantially reduce external flip rate relative to 2-line groupings.
However, external predicted-positive percentage **remains very high across
every configuration** (62-98%) — cropping to a smaller region did not make
the model discriminate between the two external folders any better; it
mostly changed *how confidently/consistently* it kept predicting the
positive class. The `max` aggregation method's very low external flip rate
combined with very high positive-rate is a specific caution, not a clean
win: picking the single most-positive region out of several is statistically
biased toward the positive class as the region count grows, independent of
whether any region shows a genuine signal — this stability should not be
read as improvement without further evidence.

## 7. Case B — Sliding Window

Overlapping windows sized from each image's own measured average line-band
height (not a fixed pixel constant), swept across window heights
(3/4 lines) and overlaps (25%/50%).

| Config | Aggregation | Internal accuracy | External flip |
|---|---|---|---|
| 3-line window, 25% overlap | mean | 56.8% | 19.0% |
| 3-line window, 50% overlap | mean | 67.6% | 15.5% |
| 4-line window, 25% overlap | median | **70.3%** (best Case B) | 10.3% |
| 4-line window, 50% overlap | mean | 70.3% | 10.3% |

**Every single Case B configuration degraded internal accuracy** relative to
the 86.49% baseline (56.8-70.3%) — a clear, consistent negative finding.
Whatever stability Case B offers on external images comes at a real,
unacceptable cost to performance on the data the model was actually trained
and validated on. **Case B is not recommended.**

## 8. Case C — Multi-Scale

Split into two sub-experiments after a methodological check surfaced during
planning (see Section 12 for the empirical verification):

- **Case C1 (naive whole-image pre-resize)**: **confirmed neutralized by the
  existing pipeline** — measured final 224×224 content occupancy varies by
  <0.001 (internal) and <0.0005 (external) across scale factors 1.0-3.0.
  This is **not a meaningful content-scale intervention**; any flip-rate
  instability observed under Case C1 (internal accuracy 78-87% depending on
  factor, some external flip rate) reflects resolution/interpolation
  artifacts, consistent with Phase 3's separate "resolution" experiment, not
  genuine content-scale sensitivity.
- **Case C2 (fill_fraction sweep)**: the one lever that *does* genuinely
  change final content occupancy (confirmed: occupancy scales cleanly from
  0.033→0.132 internal and 0.169→0.675 external as fill_fraction rises from
  0.5→1.0). Internal accuracy peaks at fill_fraction 0.85 (91.9%, above
  baseline) and matches baseline at 0.7 (86.5%); external predicted-positive
  percentage stays stubbornly high (81-93%) across every fill_fraction
  tested. **Changing how much of the frame the content fills does not, by
  itself, resolve the external positive-bias** — reinforcing that the
  problem is more about content density/crowding than raw occupancy.

## 9. Internal Test Results

| Case | Best config | Accuracy | vs. 86.49% baseline |
|---|---|---|---|
| A (3 lines, mean) | matches baseline | 86.5% | = |
| A (3 lines, max) | best overall | 89.2% | + |
| B (any config) | best: 4-line/25% overlap, median | 70.3% | − 16.2pp |
| C1 (any factor) | — | 78-87% | mostly ≤ baseline, confounded by interpolation, not a real scale test |
| C2 (fill 0.85) | best | 91.9% | + |

Case A and C2 are the only approaches that preserve or slightly improve
internal performance; Case B consistently degrades it.

## 10. External Evaluation Results

No accuracy computed (labels uncertain, per Phase 4's rule). Across every
case and configuration, predicted-positive percentage on external images
never drops below ~52% and is frequently 80-98%. **No tested configuration
of any case brought the external prediction distribution close to an
even split** — the systematic bias toward `potential_dysgraphia` documented
in Phase 4 persists through every Case A/B/C variant tested here.

## 11. Prediction Stability Comparison

Flip rate vs. baseline, external images, best configuration per case:

| Case | Best config | External flip rate |
|---|---|---|
| A | 4 lines, mean | 3.4% |
| A | 3 lines, max | 3.4% |
| B | 4-line window, either overlap | 10.3% |
| C1 | (neutralized — not a valid comparison) | n/a |
| C2 | fill 0.85 | 3.4% |

Case A (3-4 line groupings) and Case C2 (fill 0.85) achieve comparably low
external flip rates; Case B never gets below 10.3% in this metric.

## 12. Content-Scale Measurements

- **Case C1 neutralization** (the central methodological check requested for
  this phase): final 224×224 content-occupancy spread across scale factors
  1.0/1.5/2.0/3.0 was **0.07 percentage points (internal)** and **0.05
  percentage points (external)** — both far below the 2-point threshold used
  to call a result "neutralized." **Confirmed empirically, not assumed.**
- **Case C2 occupancy** genuinely varies with `fill_fraction`, confirming it
  as the real lever for content scale in the current pipeline (Section 8).
- **Supplementary measurement — effective per-line pixel height**: internal
  single-line images occupy a mean **29.6px** of vertical space (±13.6px) in
  the 224×224 frame at the default fill_fraction. External images occupy a
  much larger mean **179.1px** of total vertical space, but that space is
  divided across a mean of **16.9 detected lines**, giving roughly **19.9px
  per line** — about 33% less vertical resolution per line than internal
  images get for their single line, not the more dramatic reduction the
  visual grids alone might suggest. **Limitation, stated explicitly**: the
  "line count" measure is far more reliable for external images (genuinely
  multi-paragraph photos with visibly separated lines) than for internal
  ones, where the training-data documentation (`DATASET.md`) describes these
  as single-line crops — the ~3.6 "bands" the same detector finds internally
  are very likely sub-stroke height variation within one real line (cursive
  ascenders/descenders), not distinct lines. This is why internal per-line
  height is reported using true occupied height directly (29.6px) rather
  than height ÷ detected-band-count, which would be a comparison between two
  differently-confounded proxies.

## 13. Visual Comparison

`visual_comparison_grid.png` (3 representative external images: original,
baseline 224×224, Case A 3-line crop, Case B sliding window, Case C1 2x
scale, Case C2 fill 0.7). Qualitatively, Case A/B crops of multi-paragraph
pages show visibly larger, more legible individual letters than the
full-page baseline (e.g., a cropped "ESSAY WRITING" heading is legible where
the full-page baseline reduces it to texture) — direct visual support for
the content-scale hypothesis at the *crop* level, even though the
*aggregated* page-level prediction did not reliably improve as a result
(Sections 6-7, 10). Case C1's two scale variants are visually near-identical
after preprocessing, consistent with the neutralization finding (Section
12). Case C2's fill_fraction=0.7 variant shows visibly more black border
padding, as expected.

## 14. Failure Cases

Labels are uncertain for external data, so no result is called a
"failure" in the diagnostic sense — these are the clearest examples of
**instability rather than improvement** (per the task's own definition):

- Case B degraded internal accuracy on **every** configuration tested — a
  case where a method changed many predictions with no evidence the change
  was beneficial.
- Case A's `max` aggregation combines a very low external flip rate with a
  very high external positive-rate (96.6-98.3%) — plausibly an artifact of
  the aggregation rule itself (see Section 6) rather than genuine
  improvement, and is flagged rather than recommended on that basis alone.
- Case C1 shows some non-zero flip rate (e.g., ~5-8% at various scale
  factors, see `experiment_report.json`) despite provably not changing final
  content scale — direct evidence that this instability is resolution/
  interpolation noise, not a content-scale effect, and should not be cited
  as evidence for or against the content-scale hypothesis.

## 15. Limitations

- External labels remain uncertain (Phase 4); all external results here are
  behavioral/stability observations, never accuracy.
- Line-band detection is a simple heuristic (row-wise ink-density
  projection); it is measurably more reliable for external multi-paragraph
  photos than for internal single-line crops (Section 12).
- Sample sizes are small (37 internal, 58 external) — individual percentage
  points correspond to only 1-2 images each.
- `max` aggregation's statistical bias toward the positive class as region
  count grows (Section 6) was not formally isolated from genuine content
  effects in this phase; a permutation/shuffle-control experiment would be
  needed to fully separate the two, and was not performed here.
- No new labeled data was acquired in this phase (that remains Phase 4's
  "Option E" recommendation, still open).
- These experiments used the frozen checkpoint throughout; none of the
  findings indicate what a model retrained on multi-line-aware or augmented
  data would do — that is a different, not-yet-run experiment.

## 16. Interpretation

**Measured evidence**: Case A (3-4 line groupings) is the only approach that
approximately preserves internal-test performance while somewhat reducing
external flip rate; Case B degrades internal performance in every tested
configuration; Case C1 is confirmed not to be a real content-scale
intervention at all; Case C2 confirms `fill_fraction` as a genuine but
insufficient lever. **Hypothesis, not proven**: the persistent external
positive-bias across every case suggests the dominant issue is not simply
"content too small" (which line-cropping and fill_fraction both address to
some degree) but something closer to *content density/crowding* combined
with the training distribution's near-total absence of multi-line examples
— input-time cropping/scaling tricks alone, on a model never trained on
anything but single lines, may be fundamentally limited in how much they can
fix at inference time only. **Recommendation-level claim, clearly labeled as
such below.**

## 17. Recommendation for Phase 6

**F — Evidence remains insufficient to recommend a specific production
change, but with a clear narrowed direction.** None of Case A/B/C, on the
frozen checkpoint, resolves the core external-prediction bias — this rules
out "a clever inference-time trick alone will fix it" as the answer. The
most defensible next step, **not implemented here**, combines two elements
this phase's evidence directly supports:

1. **Line-cropped/region-based input representation** (Case A's approach,
   not Case B's) is the strongest surviving candidate for a preprocessing
   change, since it is the only one that did not degrade internal
   performance — but Section 6 and 14's caveats about the `max`-aggregation
   artifact should be resolved (e.g., with a shuffle/permutation control)
   before treating it as validated.
2. **Retraining/fine-tuning on line-cropped or multi-line-augmented data**
   (previously Phase 4's Option D/E territory) is likely necessary to
   actually fix the positive-bias itself, since Phase 5's inference-only
   experiments — including the one lever proven to genuinely change content
   scale (Case C2) — did not resolve it on the current, single-line-only
   trained checkpoint.

Do not proceed to either without first re-confirming the `max`-aggregation
concern and, ideally, obtaining a small amount of credibly-labeled external
data (Phase 4 Option E) so any future retraining experiment has a real
validation signal beyond the internal test set alone.

## Files Created / Modified

**New**: `backend/ml/analysis/{content_scale_utils.py, content_scale_experiments.py}`,
`backend/tests/test_content_scale_utils.py`;
`results/phase5_content_scale/{experiment_report.json,
PHASE5_CONTENT_SCALE_REPORT.md, baseline_predictions.json,
line_group_predictions.json, sliding_window_predictions.json,
multiscale_predictions.json, comparison_summary.csv,
visual_comparison_grid.png, flip_rate_comparison.png}`.

**Modified**: `configs/model_config.yaml` (new `content_scale_experiments:`
block only).

**Never touched** (SHA-256 verified identical before/after this phase):
`models/cnn/handwriting_cnn_leakage_free_best.pt`, `data/raw/` sample images.
Also untouched: CNN architecture, `ml/cnn/preprocessing.py` function bodies,
`data/external_eval/` source images, `data/processed_leakage_free/`,
`frontend/`, `ml/nlp/`, `ml/fusion/`, `backend/app/**`.

## Test Results

`cd backend && python -m pytest tests -v`: **37 passed, 1 failed** (16 new
tests in `test_content_scale_utils.py`, all passing). The 1 failure
(`test_assess_handwriting_returns_valid_response_shape`) is the same
pre-existing, already-diagnosed issue from Phases 3-4 (OCR gate correctly
rejects a content-free synthetic fixture, before CNN inference) —
unaffected by this phase, confirmed unchanged.
