# Phase 8 Follow-Up: Gemini Robustness + Prompt Ablation — Report

**Scope note.** This report documents a follow-up experiment within an undergraduate final-year-project
research prototype for **potential indicators** of dysgraphia. It is **not a medical diagnostic system**, and
nothing here constitutes clinical validation. Every substantive claim is tagged **MEASURED RESULT**,
**INTERPRETATION**, **HYPOTHESIS**, **LIMITATION**, or **RECOMMENDATION**.

---

## 1. Objective

Test whether Phase 8's failure-correlate hypothesis (blur, significant rotation, visual clutter caused all 3
of its misclassifications) replicates on a purpose-built robustness dataset, and whether a more carefully
structured prompt can reduce these failures — without touching Phase 8's protected results in any way.

## 2. Relationship to Phase 8

Phase 8 (n=12, 4 potential_dysgraphia / 8 normal) found 75% accuracy and a 50% false-negative rate, with all
3 errors correlating with blur/rotation/clutter — but on only 3 error cases, hence "Category E —
inconclusive." This follow-up is exactly the recommended next step, executed under a hard constraint: **Phase
8's 12-image evaluation set and results were never re-read, re-scored, or touched** — confirmed by checksum
and file-count comparison before and after this work (Section 6, Section 8).

## 3. Research questions

RQ1: Does Gemini's performance degrade systematically under blur/rotation/clutter/difficult photography?
RQ2: Can a structured prompt improve classification vs. the existing Phase 7/8 prompt? RQ3: Does any
improvement generalize across conditions or only a subset? RQ4: Does Gemini remain too unreliable on positive
dysgraphia examples to justify a production switch?

## 4. Dataset

`data/phase8_followup/` — **6 new images, all `normal`-labeled**, sourced independently of Phase 7/8, spanning
5 condition categories: rotation (×2, both photographed at ~90°), blur (shallow-depth-of-field macro photo),
"photograph_difficult" (post-it photographed through glass with strong reflections), clutter (index cards
amid desk objects), and one clear/baseline image. 2 images were collected and excluded (a multi-writer
sticky-note wall collage; an antique/worn notebook — style mismatch, same reasoning Phase 8 used for its
Sütterlin-script exclusion). Full provenance in `data/phase8_followup/metadata.csv`.

**LIMITATION, stated up front (this shapes everything below).** A bounded search pass for additional
openly-licensed dysgraphia-labeled images (matching Phase 8's original sourcing effort) found **zero new
usable candidates** — `Category:Dysgraphia` on Wikimedia Commons contains nothing beyond what Phase 8 already
used, and the one new Openverse hit was a stylized illustration, not a real handwriting photo, and was
excluded after visual inspection. **This dataset is 100% normal-labeled.** Consequently, this follow-up can
only test the **false-positive** side of Phase 8's hypothesis — whether difficult conditions cause normal
images to be misflagged — not the **false-negative** side, which was Phase 8's larger concern (50% FNR).

## 5. Dataset provenance

Every image's `metadata.csv` row records source URL, license (CC-BY / CC-BY-SA, all individually verified),
creator, and collection date. Labels are `provisional_label` (all `low_potential_dysgraphia` here), never
`ground_truth`.

## 6. Experimental controls

`backend/ml/data_prep/build_phase8_followup_inventory.py` (reusing Phase 4/6/8's exact perceptual-hashing
method and thresholds) confirmed **zero duplicate images within the new set, zero overlap with Phase 7's
60-image set, and zero overlap with Phase 8's protected 12-image primary set** — a hard-stop check that would
have raised `SystemExit` on any collision. None occurred. Phase 7/8 checksums (CNN checkpoints, both eval
scripts) were re-verified identical before and after this follow-up (Section 8).

## 7. Prompt variants

Three pre-specified variants, defined in `backend/ml/analysis/phase8_followup_prompts.py`:
- **A_baseline** — the exact historical Phase 7/8 prompt, imported directly from `ml/vision/prompt.py`
  (`PROMPTS["A_baseline"] is HANDWRITING_ASSESSMENT_PROMPT`, verified by a passing test), never redefined.
- **B_structured** — explicitly separates "handwriting characteristics" from "image/presentation artifacts"
  and instructs the model not to treat blur/rotation/shadows/clutter as handwriting evidence.
- **C_structured_quality_aware** — B's content plus an explicit 4-step procedure: assess image quality first,
  mentally discount artifacts, then judge only the remaining handwriting evidence, using
  `insufficient_evidence` only when genuinely warranted after that correction.

No Prompt D was added — three pre-specified variants is a bounded, meaningful ablation.

## 8. Label-leakage safeguards

`PromptableGeminiProvider` (the new prompt-injectable provider built for this experiment) implements the same
`VisionProvider` interface Gemini's production provider does, and flows through the same unmodified
`ml.vision.service.assess_image(provider, image_bytes, mime_type)` call — inheriting Phase 7/8's structural
guarantee for free: there is no parameter through which a label could reach the prompt. Verified by 5 passing
tests in `backend/tests/test_phase8_followup_integrity.py`, including an explicit signature check.

## 9. Robustness methodology

Every included image was run through all 3 prompts (18 API calls total). Metrics are computed per prompt, and
a `condition × prompt` breakdown was attempted for the robustness table (Section 12) — but with only 6 images
across 5 conditions, essentially every cell has n<3 and is reported as `"insufficient sample"` rather than a
misleadingly precise number (`robustness_results.csv`, 15/15 rows insufficient at the per-cell level).

## 10. Prompt-ablation results

**MEASURED RESULT** (`prompt_comparison.csv`, n=6 per prompt, all `normal`-labeled — precision/recall/FNR are
mathematically undefined with zero positive-class examples and are correctly reported as such, not
fabricated):

| Prompt | n | n classified | Accuracy (of classified) | False-positive rate | `insufficient_evidence` count |
|---|---:|---:|---:|---:|---:|
| A_baseline | 6 | 3 | 33.3% | 66.7% | 3 |
| B_structured | 6 | 5 | **80.0%** | **20.0%** | 1 |
| C_structured_quality_aware | 6 | 5 | **80.0%** | **20.0%** | 1 |

**Frozen winner: B_structured** (`frozen_prompt_choice.json`). The pre-registered criterion (lowest FNR) was
inapplicable — documented explicitly, not silently substituted — because FNR is undefined without any
positive-class examples; the script's documented fallback (lowest false-positive rate, tie-broken by fewest
`insufficient_evidence` outcomes) produced an exact tie between B and C, resolved by stable sort order in
favor of B. **INTERPRETATION.** B and C perform identically on this small set; either would have been a
defensible choice. The tie itself is informative: the extra "step-by-step quality correction" procedure in C
did not measurably outperform B's simpler artifact/content distinction, at least at n=6.

## 11. Overall Gemini results

Both structured prompts cut the false-positive rate by more than two-thirds (66.7% → 20%) and roughly halved
unnecessary abstention (50% → 16.7%) relative to the baseline, on this admittedly tiny, all-normal set. **This
is a real, consistent, encouraging signal for RQ2** — but see Section 17 for why it cannot yet answer RQ3/RQ4.

## 12. Condition-specific results

**MEASURED RESULT.** Every cell in `robustness_results.csv` has n<3 and is marked `"insufficient sample"` —
the honest, correct outcome given 6 images spread across 5 conditions. `robustness_by_condition.png` shows an
explicit "no chart" placeholder rather than a misleading bar chart of near-zero-n data.

**INTERPRETATION (from the raw per-image records, `error_analysis.csv`, not the aggregated/insufficient-n
table).** The baseline prompt's 3 abstentions were exactly the blur, "photograph_difficult", and clutter
images — a direct, image-level replication of Phase 8's finding that difficult presentation conditions
correlate with unreliable output. The 2 rotation images behaved differently: neither triggered an abstention;
one was classified correctly, one was misclassified (moderate) — under **all three prompts identically**. So
the replication is real but **condition-specific, not uniform**: blur/clutter/difficult-photo drove
*abstention* in the baseline; rotation did not prevent classification but didn't guarantee correctness either.

## 13. Error analysis

**MEASURED RESULT** (`error_analysis.csv`, 9 rows — 1 misclassification that persisted across all 3 prompts,
plus abstentions):
- `commons_postit_household.jpg` (rotation, ~90°) was called `moderate` by **all three prompts**, with
  near-identical cited observations each time: "highly inconsistent letter sizing" and "mixing of uppercase
  and lowercase letters within words." **INTERPRETATION.** This looks like a content-based judgment, not a
  rotation-artifact misread — the structured prompts explicitly instructed the model to discount rotation,
  and it still flagged the same handwriting-level observations. Classified as: **possible normal-variation
  false positive** (category 4) — a casual, quickly-written list genuinely has more size/case irregularity
  than careful writing, which the fixed prompt's own caveat already warns can happen. This is a judgment call
  based on the consistency of Gemini's cited reasoning across prompts, not asserted as certain.
- `flickr_recipes_index_card.jpg` (blur) and `flickr_prescription_note.jpg` (photograph_difficult) both went
  from baseline `insufficient_evidence` to correct `low` under both structured prompts — classified as
  **likely image-quality failures that the structured prompts corrected** (category 1), consistent with their
  explicit artifact-discounting instructions.
- `flickr_hipster_organizer.jpg` (clutter) stayed `insufficient_evidence` under **all three prompts** —
  classified as **insufficient evidence, unresolved by prompting** (category 5); Gemini's own observations
  describe the handwriting as photographed "at an angle" and "from a distance," suggesting this specific
  image's content really may be too small/oblique for any of these prompts to respond confidently to.

No causal claim is asserted beyond what the consistency of Gemini's own cited observations supports.

## 14. Consistency

**MEASURED RESULT** (`consistency_results.json`, frozen prompt B_structured, 6 images × 3 runs, all 18 calls
succeeded — no API errors, no correction for missing data needed): mean risk-level agreement 66.7% (4/6
images unanimous), mean binary-classification agreement 66.7% (identical here, since the 2 fluctuations
crossed between `low` and `insufficient_evidence`, which differs under both metrics), mean risk-score stdev
0.013 among evaluable runs (very low — when a numeric score was given, it was highly stable).

**INTERPRETATION.** The 2 non-unanimous images are exactly `flickr_prescription_note.jpg` and
`flickr_hipster_organizer.jpg` — the two hardest-condition images, both flickering specifically between `low`
and `insufficient_evidence` (never crossing into a false positive). This is a coherent finding: instability
concentrates at the "is there enough evidence" boundary for difficult images, not in the underlying
risk-level judgment once evidence is deemed sufficient.

## 15. CNN comparison

**MEASURED RESULT.** The CNN predicted `potential_dysgraphia` for all 6/6 images (100% false-positive rate on
this all-normal set) — the identical degenerate constant-positive pattern documented in Phases 4-8, now
reproduced for a **third independent dataset**. **INTERPRETATION.** Per this phase's framing: this is not
evidence that "Gemini beats the CNN" (already established, not the question) — it's confirmation that the
CNN's domain-shift problem is not specific to any one dataset's quirks; the real subject remains whether
Gemini itself is robust enough, which Section 11-14 addresses with genuine nuance.

## 16. API reliability

**MEASURED RESULT.** 36 total Gemini calls across this follow-up (18 ablation + 18 consistency), all within a
single day, with only 1 transient `504` (recovered on retry, zero final failures) and **no quota exhaustion**
— unlike Phase 7's more clustered testing. **LIMITATION.** As Phase 8 already noted, this should not be read
as "the free-tier constraint is gone"; it may simply reflect this session's lighter, more spread-out call
pattern.

## 17. Limitations

- **The central open question from Phase 8 — does Gemini's 50% false-negative rate on real dysgraphia
  examples improve with better prompting — was NOT tested at all in this follow-up**, because zero new
  dysgraphia-labeled images could be sourced. This is the most important limitation in this report: the
  prompt-ablation win (Section 10-11) is real but measured entirely on the false-positive side.
- n=6 is extremely small; a single image's outcome moves every percentage by ~17-20 points.
- The persistent `postit_household` false positive (Section 13) means the structured prompts did not fix
  every failure — improvement was partial and condition-specific (Section 12), not universal.
- B and C tied exactly on this ablation set; the choice between them is not strongly evidenced.
- No independent holdout was used (Decision 1, pre-confirmed with the user) — this entire ablation is
  exploratory/post-hoc, not a statistically independent validation of the winning prompt.
- Labels are provisional external labels (source descriptions), never clinically verified.

## 18. Interpretation

**INTERPRETATION.** Phase 8's blur/rotation/clutter hypothesis replicated partially and unevenly: blur and
difficult-photograph conditions reliably triggered baseline abstention (matching Phase 8's pattern), rotation
did not reliably trigger any particular failure mode, and structured prompting substantially reduced both
false positives and unnecessary abstention on the conditions it did help with — but left one specific,
content-grounded false positive completely unchanged across all three prompts. The overall picture is
**"promising but narrower and less complete than a clean confirmation would look like"** — exactly the kind
of nuanced, non-forced result this experiment was designed to allow.

## 19. Production implications

No production code was changed. `unified_vision_provider` remains `"cnn"` (verified: `backend/app/config.py`
still defines the default as `"cnn"`, and no override exists in `backend/.env`). `/assess/handwriting` and
`/assess/handwriting-llm` are untouched (confirmed via `git diff`, zero changes). `ml/vision/gemini_provider.py`
was never edited — `PromptableGeminiProvider` is a self-contained duplicate built specifically for this
experiment, kept in `backend/ml/analysis/`, not wired into the production provider abstraction.

## 20. Recommendation

**RECOMMENDATION.** B_structured (or C, given the tie) is a promising candidate for a future, properly-scoped
ablation — but the single highest-priority next step is unchanged from Phase 8's own recommendation and
remains unmet: **source or collect genuine dysgraphia-labeled examples spanning difficult conditions**,
without which no evidence about the false-negative side of Gemini's reliability can be gathered through
open-web sourcing alone (now confirmed exhausted across two independent search efforts). A licensed dataset
or consented direct collection is likely required to make further progress on RQ4. Do not adopt a "winning"
prompt into production configuration based on this ablation alone; treat it as a documented, promising
starting point for the next, larger-scale test.

---

## Decision framework (Part 15)

**Q1 — Did the blur/rotation/clutter failure pattern replicate?**
**PARTIALLY.** Blur and difficult-photograph conditions replicated cleanly (both triggered baseline
abstention, matching Phase 8). Rotation did not replicate as cleanly — it caused neither reliable abstention
nor reliable misclassification (1 correct, 1 incorrect, both by all 3 prompts identically).

**Q2 — Did the structured prompt improve performance?**
**YES**, substantially on the metrics this dataset could measure: false-positive rate dropped from 66.7% to
20%, unnecessary abstention dropped from 50% to 16.7%, consistently for both B and C.

**Q3 — Did the prompt improve dysgraphia sensitivity without substantially increasing false positives?**
**NOT TESTABLE WITH AVAILABLE DATA.** Zero dysgraphia examples exist in this dataset — the sensitivity half of
this question has no evidence either way. The false-positive half of the question has a clear, measured
answer: false positives *decreased*, they did not increase.

**Q4 — Does the evidence now justify making Gemini the primary production vision provider?**
**NOT YET.** Six new images, all one class, with zero new evidence on the exact failure mode (missed
dysgraphia cases) that was Phase 8's central concern.

**Q5 — Can we now claim a random Google/web image of dysgraphia handwriting will be correctly classified?**
**NO** — unchanged from Phase 8. This follow-up contributed no new evidence about dysgraphia-labeled images
specifically, so the answer defaults to Phase 8's own cautious "sometimes, with caveats," not strengthened or
weakened here.

**Q6 — What additional evidence is required before changing `unified_vision_provider` from `"cnn"` to
`"gemini"`?**
1. Genuine dysgraphia-labeled images spanning blur/rotation/clutter conditions — the single biggest gap,
   requiring a licensed dataset or consented collection rather than further open-web search.
2. Confirmation that the false-positive reduction observed here replicates on a larger normal-labeled sample.
3. Direct measurement of whether the structured prompt changes the false-negative rate on real dysgraphia
   examples — completely untested by this follow-up.
4. A larger, ideally multi-day consistency run once a bigger dataset exists.
5. A genuine, pre-registered dev/holdout split, once dataset size makes one statistically meaningful.

---

*Generated as part of the Phase 8 follow-up. Does not supersede, modify, or re-score Phase 7's or Phase 8's
results, both of which remain exactly as originally reported. `unified_vision_provider` remains `"cnn"`;
`/assess/handwriting` and `/assess/handwriting-llm` are unchanged. No new phase was started.*
