# Phase 6: Controlled Domain-Adaptation / Multi-Line-Aware Retraining

> **Scope note:** this document concerns the handwriting CNN screening
> component of an undergraduate FYP research prototype. It is explicitly
> **not** a medical diagnosis tool. All outputs are experimental risk
> indicators / preliminary screening predictions, never described as
> diagnosing dysgraphia, clinically validated, or medically accurate.
> External evaluation labels are provisional and unverified throughout this
> document (see Section 5-6).
>
> Every claim below is labeled **MEASURED RESULT**, **INTERPRETATION**,
> **HYPOTHESIS**, or **RECOMMENDATION**.

## 1. Executive Summary

**MEASURED RESULT.** None of the four Phase 6 retraining configurations
(B, C, D, D+augmented) produced a model that is clearly better than the
frozen baseline. Every configuration **reduced** internal protected-test
accuracy (baseline 86.49% → B 75.68%, C 56.76%, D 51.35%, D+aug 56.76%).
Models C, D, and D+aug additionally show a textbook overfitting signature:
training accuracy climbed to 88-92% while validation loss got *worse* every
epoch after the first, triggering early stopping within 1-9 epochs, and
internal ROC-AUC collapsed to near-chance (0.56-0.66, vs. baseline 0.95).
At the same time, all four models — including the badly overfit C/D/D+aug —
show **dramatic** external held-out separation between the two folders
(baseline: 100% positive for both groups; C/D/D+aug: 0% positive for
`normal`, 100% for `potential_dysgraphia`). Section 15's causal-attribution
investigation finds strong evidence this apparent external "improvement" in
C/D/D+aug is **not genuine domain adaptation** — it coincides with severe
internal collapse and measured duplicated-representation and content-scale
confounds, and is better explained as a spurious folder-level shortcut than
as learned handwriting-quality discrimination. Model B is the one partial
exception: real internal cost (-10.8 points accuracy) but *without* the
catastrophic ROC-AUC collapse, and its external separation (25% vs. 88.9%
positive) is more plausibly connected to genuine signal, though still not
validated. **Phase 6 decision: Category D (Overfitting)**, with Model B
flagged as the only candidate worth any further, more careful investigation
in a future phase — not for production use as-is.

## 2. Current Problem

**MEASURED RESULT** (Section 14, Model A row): the frozen baseline predicts
`potential_dysgraphia` for **100% of both** external held-out folders (mean
probability 0.725 for `normal`, 0.830 for `potential_dysgraphia`) — this
directly reproduces, on a held-out subset never used in any prior phase's
analysis, the exact problem reported: normal and dysgraphia-intended
handwriting both receive confident positive predictions from the live
website's model.

## 3. Findings from Phases 1-5

Summarized from the task brief and this project's own prior reports
(`results/robustness_audit/`, `results/leakage_free_evaluation/`,
`results/domain_shift_audit/`, `results/external_evaluation/`,
`results/phase5_content_scale/`): polarity, brightness/contrast, and ink
color were each measured and ruled out as the primary cause. Dataset leakage
was found and corrected (leakage-controlled baseline, this phase's control
model A). A production checkpoint bug was found and fixed. No live/offline
preprocessing mismatch exists. A genuine content-scale/multi-line mismatch
was found between training data (single-line crops) and real external images
(full multi-paragraph pages), refined in Phase 5 to show the effect is more
about density/crowding than raw letter size. No inference-time-only
intervention (naive resize, sliding-window, fill-fraction) fixed the
external behavior. This phase tests whether retraining can.

## 4. Phase 6 Research Questions

Primary: can controlled domain-adaptive retraining using the 60 available
external images improve generalization to website-style handwriting while
preserving the leakage-controlled internal baseline's performance? Secondary:
does multi-line/region-aware training provide a better representation than
training only on the original single-line presentation? **MEASURED RESULT
for both: no, not with the data and approach available in this phase** (see
Sections 9-16).

## 5. External Dataset Audit

**MEASURED RESULT.** 60 external images (`results/phase6_domain_adaptation/dataset_inventory.json`),
consolidating Phase 4/5's existing per-image analysis (content type,
duplicates, ink color) plus newly-added estimated line count and content
occupancy. 2 confirmed exact-duplicate files excluded entirely (same as
Phase 4). Grouped into **55 leakage-free groups**: 2 proxy source groups
from Phase 4's provenance findings (`{Normal_20, Normal_22, Normal_23}`,
same watermarked tutorial account; `{dysgraphia_9, dysgraphia_17}`, near-
duplicate content) plus 53 singletons — documented explicitly as "visual/
source proxy grouping, not confirmed participant metadata."

## 6. External Dataset Limitations

**MEASURED RESULT** (carried forward from Phase 4, reverified here): no
metadata exists; folder labels are self-declared with no documented
protocol; at least 3 `normal/`-folder images are not genuine handwriting;
provenance signals indicate informal internet curation. **Per this evidence,
external results in this report are never described as validated accuracy**
— only as "external held-out, provisional labels" descriptive statistics.

## 7. Data Split Strategy

**MEASURED RESULT.** Grouped stratified split (reusing Phase 2's
`group_stratified_split`/`verify_no_cross_split_leakage`, identical
algorithm), 70% dev / 30% held-out target, seed 42: **41 images → dev**
(20 `low_potential_dysgraphia` / 21 `potential_dysgraphia`), **17 images →
held-out** (8 / 9). Leakage verification: **0 violations** (exact,
confirmed-group, and near-duplicate-group all zero). Held-out images never
appear in any generated training directory — verified both at generation
time and by an automated test (`test_held_out_filenames_never_appear_in_any_phase6_train_directory`).
A single deterministic split was used, not repeated k-fold CV — documented
scope decision (Section 20).

**Representation consistency check** (`representation_consistency.json`,
directly answering "do line-group crops actually resemble real website
input, or just the original training distribution?"):

| Population | n | Aspect ratio | Content occupancy | Est. line count |
|---|---|---|---|---|
| 1. Internal training (sample) | 100 | 6.85 | 0.86 | 4.0 |
| 2. External full-page (dev) | 41 | 1.22 | 1.00 | 16.0 |
| 3. External line-group crops | 751 | **22.97** | 0.98 | 3.1 |
| 4. "Actual production website images" | — | *no separate corpus exists; identical to Population 2 — stated explicitly, not fabricated* | | |

**INTERPRETATION**: line-group crops (Population 3) do bring line count
close to the internal training profile (3.1 vs. 4.0) as intended, but their
aspect ratio (22.97) is **more extreme than either** internal training
(6.85) or external full pages (1.22) — cropping a wide multi-line page into
a 2-4-line horizontal strip produces an unusually elongated shape not
closely resembling any of the other three populations. Line-group crops did
not simply recreate the training distribution's presentation; they created a
fourth, distinct one.

## 8. Baseline Model

**MEASURED RESULT.** Model A = `models/cnn/handwriting_cnn_leakage_free_best.pt`,
untouched throughout this phase (SHA-256 verified identical before and
after: `d0a476...`). Internal test: accuracy 86.49%, precision 87.50%,
recall 82.35%, F1 84.85%, ROC-AUC 95.29%, confusion matrix `[[18,2],[3,14]]`.
External held-out: see Section 14.

## 9. Experiment B — External Adaptation

**MEASURED RESULT.** `train/` = 175 original + 41 external dev full pages
(216 total). 30 epochs run (no early stop), best epoch 27 (val_loss 0.5885),
531.1s. Checkpoint: `models/cnn/phase6_model_b_external_adapted_best.pt`.

## 10. Experiment C — Line-Group Training

**MEASURED RESULT.** `train/` = 175 original + 751 line-group crops from the
same 41 dev images (926 total; **no full pages included**, isolating the
representation-change effect). **Early stopping after 8 epochs; best epoch
was epoch 1** (val_loss 0.7978) — validation loss got worse every epoch
after that. Training accuracy still climbed to 90.5% by epoch 8 (fitting the
training data), while validation performance never recovered past epoch 1's
already-mediocre point (val_acc peaked at 0.62 vs. baseline's ~0.84).
Checkpoint: `models/cnn/phase6_model_c_linegroup_best.pt`.

**Crop provenance (critical, per explicit instruction not to describe crops
as independent samples)**: 751 raw training files derive from only **38
independent source groups** (41 images). Class balance **at the true
source-group level** is near-even (18 `low_potential_dysgraphia` / 20
`potential_dysgraphia` groups) — but at the **raw file level** it is
`629 low_potential_dysgraphia` / `297 potential_dysgraphia`, a >2:1 skew,
because `normal`-folder source pages happen to be systematically longer
documents (more detected line bands → more crops per page) than
`potential_dysgraphia`-folder pages. This confound is analyzed in Section 15.

## 11. Experiment D — Mixed Representation Training

**MEASURED RESULT.** `train/` = 175 original + 41 full pages + 751 crops
(967 total). Early stopping after 9 epochs, best epoch 2 (val_loss 0.7949),
659.2s. Same overfitting signature as C (train_acc up to 91%, val_acc stuck
56-62%). Checkpoint: `models/cnn/phase6_model_d_mixed_best.pt`.

## 12. Augmentation Experiments

**MEASURED RESULT.** D+augmented = D's composition + 2 offline-augmented
copies per external dev image (mild rotation ≤5°, translation ≤3%,
brightness/contrast jitter — generated as static files, `ml/cnn/preprocessing.py`
never touched), 1,049 total training files. Early stopping after 8 epochs,
best epoch 1 (val_loss 0.8111), 959.3s. Results are essentially
indistinguishable from C (identical confusion matrix `[[15,5],[11,6]]`,
accuracy 56.76%, ROC-AUC 0.5618 vs. C's 0.5824) — **the offline augmentation
did not meaningfully change the outcome**, consistent with the problem being
about representation/composition rather than insufficient augmentation
diversity.

## 13. Internal Protected Test Results

| Model | Accuracy | Precision | Recall | F1 | ROC-AUC | Confusion matrix |
|---|---|---|---|---|---|---|
| A (baseline) | **86.49%** | 87.50% | 82.35% | 84.85% | **95.29%** | [[18,2],[3,14]] |
| B (external) | 75.68% | 72.22% | 76.47% | 74.29% | 91.76% | [[15,5],[4,13]] |
| C (line-group) | 56.76% | 54.55% | 35.29% | 42.86% | 58.24% | [[15,5],[11,6]] |
| D (mixed) | 51.35% | 47.83% | 64.71% | 55.00% | 66.18% | [[8,12],[6,11]] |
| D+aug | 56.76% | 54.55% | 35.29% | 42.86% | 56.18% | [[15,5],[11,6]] |

**MEASURED RESULT**: every configuration reduced internal accuracy and
ROC-AUC relative to baseline. None preserved the protected benchmark.

## 14. External Held-Out Results

**MEASURED RESULT** (`external_held_out_results.json`; n=8 `normal`, n=9
`potential_dysgraphia` per model; **descriptive group statistics only, not
accuracy — folder labels are provisional**):

| Model | normal: % predicted positive | normal: mean prob. | dysgraphia: % predicted positive | dysgraphia: mean prob. |
|---|---|---|---|---|
| A (baseline) | 100.0% | 0.725 | 100.0% | 0.830 |
| B (external) | **25.0%** | **0.228** | 88.9% | 0.853 |
| C (line-group) | **0.0%** | 0.107 | 100.0% | 0.865 |
| D (mixed) | **0.0%** | 0.053 | 100.0% | 0.881 |
| D+aug | **0.0%** | 0.109 | 100.0% | 0.900 |

**MEASURED RESULT**: every retrained model shows *some* separation between
the two folders that the baseline completely lacks. C/D/D+aug show the
largest apparent separation (0% vs. 100%). Section 15 investigates whether
this is trustworthy.

## 15. Positive-Class Bias Analysis / Mandatory Causal-Attribution Check

**MEASURED RESULT + INTERPRETATION.** The baseline's 100%/100% positive rate
confirms the reported problem exactly (Section 2). Every Phase 6 model
reduces this bias to some degree externally. But per the explicit instruction
not to credit "genuine domain adaptation" by default, each factor was
checked using `causal_attribution_check.json`:

- **(a) Genuine domain adaptation**: would require the internal task to
  still work reasonably (a model that learned real handwriting-quality
  features should not lose the ability to do the *original* task). **Not
  supported for C/D/D+aug** — internal ROC-AUC collapsed to near-chance
  (0.56-0.66) simultaneously with the external separation appearing. A model
  that can no longer reliably tell the two internal classes apart, yet
  perfectly separates two external folders it partly trained on, is not
  behaving like a model that learned a generalizable handwriting signal.
- **(b) Changed content scale**: Section 7's representation-consistency
  measurements show line-group crops (used in C/D/D+aug) have an aspect
  ratio (22.97) more extreme than anything else in the system — a
  **HYPOTHESIS**, not proven, is that the classification head's decision
  boundary was overwritten by this unusual new shape/scale rather than
  refined, which would explain both the internal collapse and an external
  separation driven by shape/composition rather than content.
- **(c) Altered class balance**: **confirmed** — 629 vs. 297 raw training
  files (>2:1) despite near-even 18 vs. 20 true source groups (Section 10),
  because `normal`-folder pages are systematically longer. This means the
  `potential_dysgraphia` class was effectively *under-represented* in C/D/D+aug's
  raw training signal relative to its true source diversity, even after the
  existing inverse-frequency class-weighting (which reweights by raw file
  count, not source-group count, and so only partially compensates).
- **(d) Duplicated/redundant representations**: **confirmed and severe** —
  a perceptual-hash pass over the 751 generated crops found **3,100
  near-duplicate pairs** (Hamming distance ≤5). Many crops from the same
  source page substantially overlap in content (2/3/4-line groupings of the
  same bands share lines), so a large fraction of the apparent 751 "samples"
  are redundant restatements of a much smaller number of true training
  signals — directly supporting the instruction to never describe these
  crops as independent handwriting samples.
- **(e) Other factor — HYPOTHESIS**: the external separation *generalizing*
  from dev to held-out (both show the same 0%/100% pattern) is notable,
  since a purely overfit/memorizing model would be expected to behave
  inconsistently on unseen held-out pages. The more likely explanation,
  **not proven here**, is that C/D/D+aug learned a **folder-level** shortcut
  (e.g., overall page composition/format differences that happen to be
  consistent across the *entire* `normal`/`potential_dysgraphia` folders, not
  just the specific training images) rather than a per-image content
  signal — which would explain apparent generalization across dev/held-out
  while still being scientifically meaningless and explaining the internal
  collapse (a folder-acquisition shortcut has nothing to do with the
  original single-line task).

**Conclusion for this section**: the external separation shown by C/D/D+aug
is **not credited as genuine domain adaptation**. It is most consistent with
(c)+(d)+(e) combined — class-balance skew, redundant near-duplicate crops,
and a plausible-but-unproven folder-level shortcut — compounded by (b)'s
scale mismatch. Model B, which did not use crops at all and shows a more
moderate (not total) internal cost alongside more moderate external
separation, is not exonerated either, but has a meaningfully different,
less alarming profile.

## 16. Confidence / Calibration Analysis

**MEASURED RESULT** (full histograms in `external_held_out_results.json`).
The baseline's near-uniform high confidence on both external groups (mean
probability 0.725/0.830, both far from 0.5) is itself evidence of poor
calibration on this domain — a model actually uncertain about out-of-
distribution input should show *lower*, not higher, confidence. C/D/D+aug
push this further in one direction (mean prob. as low as 0.053 for `normal`)
rather than toward appropriate uncertainty — **high confidence in either
direction is not treated as evidence of correctness** anywhere in this
report, per instruction.

## 17. Overfitting Analysis

**MEASURED RESULT.** C, D, and D+aug all show the same signature: training
accuracy 88-92%, validation loss monotonically *increasing* after epoch 1-2,
early stopping triggered well before 30 epochs, and best-epoch selection
landing on epoch 1 or 2 in every case (i.e., the very first checkpoint was
already the best one — the model degraded from there). This is a clean,
textbook overfitting pattern, not an ambiguous one. Model B trained the full
30 epochs without early stopping and showed a more gradual, plausible
learning curve (train_acc climbing steadily 64%→84%, val_acc rising overall
though noisily to 73-76%) — still worse than baseline, but not exhibiting
the same collapse.

## 18. Website Verification

**MEASURED RESULT.** `backend/.env` / `CNN_MODEL_PATH` was **not changed**
at any point in this phase (verified: `resolve_checkpoint_path()` still
resolves to the untouched baseline checkpoint). Per the task's explicit gate
("if evidence is insufficient: STOP, do not change the website") and
Sections 13-17's findings, **no candidate met the bar for further
website-level verification as a deployment candidate** — running the full
normal/dysgraphia/multi-line/blue-ink website battery against an unvalidated,
partially-overfit candidate would risk implying a readiness that the
evidence does not support. This step is therefore limited to confirming
production is untouched, which it is.

## 19. Model Comparison

Full data: `model_comparison.csv`. Summary (see Sections 13-14 tables for
complete figures): **A remains the strongest model on the task it was
actually built and validated for.** B is the only retrained variant with a
non-catastrophic internal profile, at a real ~11-point accuracy cost. C, D,
and D+aug are not viable candidates by any measure used in this report —
their apparent external "improvement" is undermined by Section 15's
causal-attribution findings.

## 20. Limitations

- Single deterministic 70/30 grouped split, not repeated k-fold CV — stated
  scope decision, not silently skipped; with 55 groups total, per-model
  external held-out evaluation rests on only 17 images (8/9 per folder).
- External folder labels remain provisional throughout (Section 6).
- Crop-based training data is not independent (Sections 10, 15) — this
  phase's own generation method (2-4-line sliding groupings of the same
  pages) produces substantial redundancy, quantified at 3,100 near-duplicate
  pairs.
- Class balance at the raw-file level was not corrected before training
  (measured, not fixed, per the plan's explicit "measure and flag" scope —
  see Section 15c).
- Only one augmentation configuration was tested (Section 12), not a full
  cross-product across all four variants — documented scope decision.
- The (e) "folder-level shortcut" explanation in Section 15 is a plausible
  hypothesis grounded in measured evidence, not a proven mechanism — testing
  it directly (e.g., via saliency/feature-attribution analysis) was not
  performed in this phase.
- 30+30 external images, even before any exclusions, is a small sample for
  any retraining experiment; this phase's own results are consistent with
  that being a binding constraint (Section 21).

## 21. Interpretation

**INTERPRETATION.** The clearest reading of this phase's evidence is that
adding a small, non-independent, differently-composed set of external images
to a frozen-backbone classification head trained on a completely different
image presentation (single tightly-cropped lines vs. full multi-paragraph
pages, or elongated line-group crops) is more likely to destabilize the
head's existing decision boundary than to refine it — especially when the
crop-based approach amplifies both non-independence (Section 15d) and
class-balance skew (Section 15c) well beyond what the true 38-41 independent
external samples could support. Model B's partial, non-catastrophic result
suggests that *some* external exposure is survivable without the same degree
of collapse when scale/format diversity is not pushed as far as the
line-group crops push it — but even B does not preserve internal performance
and should not be read as a validated improvement.

## 22. Recommendation

**RECOMMENDATION.** **Phase 6 decision: Category D — Overfitting** (external
development-adjacent performance appears to improve for C/D/D+aug, but this
does not hold up under the internal protected-test check or the
causal-attribution investigation). Model B does not clearly fit any single
category on its own — closer to **Category B (promising but insufficient)**
in isolation — but given the ensemble of evidence, the phase-level
conclusion **is not forced toward "clear improvement"** and none of A-C
above D is selected.

**Do not deploy any Phase 6 checkpoint.** The frozen baseline
(`handwriting_cnn_leakage_free_best.pt`) remains the production model, exactly
as configured before this phase.

For a future phase, if pursued: (1) do not train on non-independent
line-group crops from a small source pool without a mechanism to weight or
deduplicate by true source group, not raw file count; (2) if pursuing
external adaptation at all, Model B's simpler full-page approach is the more
defensible starting point than crop-based approaches; (3) the class-balance-
by-source-group confound (Section 15c) should be corrected before any future
attempt, not merely measured; (4) acquiring a larger, more independent,
better-provenanced external dataset (Phase 4's still-open "Option E")
remains a prerequisite for any retraining approach to be evaluated with
real confidence, given how much of this phase's difficulty traces back to
the small, correlated 60-image source pool.

## Files Created / Modified

**New**: `backend/ml/data_prep/{build_phase6_external_split.py, build_phase6_training_sets.py}`,
`backend/ml/analysis/{phase6_external_evaluation.py, phase6_model_comparison.py}`,
`backend/tests/test_phase6_split.py`;
`data/processed_phase6_{b,c,d,d_aug}/**`;
`models/cnn/phase6_model_{b_external_adapted,c_linegroup,d_mixed,d_augmented}_best.pt`;
`results/phase6_domain_adaptation/{PHASE6_DOMAIN_ADAPTATION_REPORT.md,
dataset_inventory.json, split_manifest.csv, representation_consistency.json,
external_held_out_results.json, model_comparison.csv,
causal_attribution_check.json, all_training_set_compositions.json,
model_{b_external_adapted,c_linegroup,d_mixed,d_augmented}/{training_config.json,
training_history.json, test_metrics.json, confusion_matrix.png,
training_set_composition.json}}`.

**Modified**: `configs/dataset_config.yaml` (4 new `handwriting_phase6_*`
blocks), `configs/model_config.yaml` (new `phase6_domain_adaptation:` block).

**Never touched** (SHA-256 verified identical before/after):
`models/cnn/handwriting_cnn_leakage_free_best.pt`, `data/raw/` sample images.
Also untouched: `data/processed_leakage_free/`, `data/external_eval/` source
images, `results/evaluation/`, `results/leakage_free_evaluation/`,
`ml/cnn/preprocessing.py`, `ml/cnn/train.py`, `ml/cnn/evaluate.py`,
`backend/.env`, CNN architecture, `frontend/`, `ml/nlp/`, `ml/fusion/`.

## Reproducibility

Python/NumPy/PyTorch seeds: 42 throughout (matching every prior phase's
convention). Dataset split seed: 42. Training: Adam, lr=0.001,
weight_decay=0.0001, batch_size=16, up to 30 epochs, early-stopping patience
7 on val_loss — identical hyperparameters to the baseline for every
variant, only the training data composition differs (isolating that as the
sole variable, per the task's own experimental-control principle).
Checkpoint paths and full per-model configs recorded in each variant's
`training_config.json`.

## Test Results

`cd backend && python -m pytest tests -v`: **45 passed, 1 failed** (8 new
tests in `test_phase6_split.py`, all passing, including held-out-never-in-
training, split determinism, proxy-group integrity, checkpoint/raw-data
hash verification, and distinct-checkpoint-filename checks). The 1 failure
(`test_assess_handwriting_returns_valid_response_shape`) is the same
pre-existing, already-diagnosed issue from Phases 3-5 — unaffected by this
phase, confirmed unchanged.
