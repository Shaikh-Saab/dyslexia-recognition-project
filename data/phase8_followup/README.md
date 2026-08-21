# Phase 8 Follow-Up Dataset (Robustness / Prompt-Ablation Set)

This directory holds images collected specifically to test Phase 8's failure-correlate hypothesis (blur,
significant rotation, visual clutter) and to run a prompt ablation. It is **independent of, and never
overlaps with**, `data/external_eval/` (Phase 7) or `data/phase8_external_eval/` (Phase 8 primary) — verified
by `backend/ml/data_prep/build_phase8_followup_inventory.py`.

## What this is NOT

- **Not a training set**, **not ground truth**, **not the protected Phase 8 evaluation set**. Labels are
  `provisional_label`, sourced from each image's origin description, never independently clinically verified.
- **Not used to tune Phase 7/8's prompt or infrastructure.** All new prompt variants live in
  `backend/ml/analysis/phase8_followup_prompts.py`; `ml/vision/prompt.py` is imported read-only for the
  control condition and otherwise untouched.

## Critical limitation — read before interpreting any result from this set

**A bounded search pass (matching Phase 8's original sourcing effort) found zero new openly-licensed
dysgraphia-labeled images beyond the ~5 already used across Phase 8's primary and exploratory sets.**
`Category:Dysgraphia` on Wikimedia Commons contains no files beyond the ones Phase 8 already used; the one
additional Openverse hit for "dysgraphia" (a stylized silhouette graphic, not a real handwriting photo) was
visually inspected and excluded as a non-photographic illustration.

**Consequence: this dataset is 100% `normal`-labeled.** The blur/rotation/clutter robustness experiment run
against it can only test the **false-positive** side of Phase 8's hypothesis (does a difficult presentation
condition cause a normal image to be misflagged) — it cannot test the **false-negative** side (does a
difficult condition cause real dysgraphia signal to be missed), which was actually Phase 8's larger concern
(50% FNR). This is documented prominently, not discovered as a surprise later, and is repeated in the
follow-up report's limitations section.

## Directory structure

```
data/phase8_followup/
    normal/       6 images, spanning: rotation (x2, both ~90 degrees), blur (shallow depth-of-field),
                  visual clutter (x2: background objects; glare/reflections through glass), and one
                  clear/baseline image for contrast
    potential_dysgraphia/   empty -- see limitation above
    excluded/     2 images collected but excluded, with reasons in metadata.csv (a multi-writer sticky-note
                  wall collage; an antique/worn notebook with a style mismatch to modern handwriting)
    metadata.csv  full provenance + condition metadata, one row per image including excluded ones
```

## Sourcing

Same method as Phase 8: Wikimedia Commons / Openverse (Flickr) search for openly-licensed images (CC-BY /
CC-BY-SA / CC0), per-image license verification, visual inspection before inclusion.
