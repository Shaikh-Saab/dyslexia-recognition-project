# External Evaluation Set — Dataset Inventory

Source: `data/external_eval/white_background_black_ink/{normal,potential_dysgraphia}/`.
Full machine-readable version: `dataset_inventory.json`. Visual review artifact:
`content_type_review_grid.png` (thumbnail + proposed classification for every image).

## 1. Basic counts

- **60 images total**: 30 in `normal/`, 30 in `potential_dysgraphia/`.
- **0 corrupt/unreadable files.**
- Formats: 38 PNG, 22 JPEG. Color modes: 34 RGBA, 22 RGB, 4 palette (`P`).
- No metadata file exists anywhere in the directory. The only label signal is
  which folder an image was placed in.

## 2. Content-type review (proposed, not authoritative — see below)

Every one of the 60 images was individually opened and visually classified.
This is presented as a **reviewable proposal**, not an automatic filter — no
image is excluded from any aggregate statistic, distribution, or sensitivity
experiment because of this label.

| Proposed content_type | Count |
|---|---|
| genuine_handwriting | 55 |
| printed_or_typeset | 3 |
| font_rendered_placeholder | 1 |
| unclear | 1 |

Flagged images (all in `normal/`):

- `Normal_1.jpg`, `Normal_2.jpg`, `Normal_17.jpg` — **printed_or_typeset**:
  typeset book/quote pages, not handwriting.
- `Normal_21.png` — **font_rendered_placeholder**: a handwriting-style font
  rendering "Lorem Ipsum" placeholder text.
- `Normal_26.png` — **unclear**: a branded "Handwriting Series" product page
  carrying both an "author" and a "Font Author" credit — ambiguous whether
  the cursive text is genuine handwritten copy-work or a font specimen.

All 30 `potential_dysgraphia/` images were classified `genuine_handwriting`,
though with notable heterogeneity in apparent age/skill level (see Section 5).

## 3. Duplicate scan (perceptual hash, same method as Phase 2)

**2 confirmed exact duplicate pairs** (Hamming distance 0), both within `normal/`:

| File A | File B |
|---|---|
| `Normal_28.png` | `Normal_4.jpg` |
| `Normal_30.png` | `Normal_7.jpg` |

19 additional pairs fall within Hamming distance ≤10 — a much weaker signal
that Phase 2 already showed produces real false positives, so these are
recorded in `dataset_inventory.json` for transparency only, not treated as
duplicates.

### Excluded from aggregate statistics

The **only** images excluded from aggregate statistics (predictions.csv still
records a prediction for every image, including these):

| Excluded filename | Kept filename | Reason |
|---|---|---|
| `Normal_28.png` | `Normal_4.jpg` | Exact duplicate (Hamming distance 0) — same physical image saved twice. |
| `Normal_30.png` | `Normal_7.jpg` | Exact duplicate (Hamming distance 0) — same physical image saved twice. |

No other image is excluded from any statistic for any reason.

## 4. Participant independence

No participant or session metadata exists for this external set.
**Participant-level independence could not be verified.** The confirmed
exact-duplicate pairs above are direct evidence that at least some images are
not independent even at the image level.

## 5. Provenance notes (paraphrased, anonymized)

- `Normal_20.jpg`, `Normal_22.jpg`, `Normal_23.jpg` carry the same visible
  watermark, indicating all three come from one online handwriting-practice/
  tutorial account — three images from one curated series, not three
  independent samples.
- `Normal_24.png`'s visible text includes an online-forum-style username
  signature, indicating it was sourced from a public handwriting-sharing
  forum post.
- `dysgraphia_4.png` is signed "Anna age 6" — a form commonly seen in
  recirculated stock examples of children's early handwriting.
- `dysgraphia_5.png`'s visible text is a first-person narrative including a
  self-reported, non-clinical mention of dysgraphia — a self-report, not a
  diagnosis.
- `dysgraphia_14.png`'s visible text explicitly states "this is a sample of
  my best handwriting" — a deliberately-labeled tracking sample.
- `dysgraphia_27.png` is adult/professional-level training notes (EMT-style
  material); its handwriting quality is visually comparable to several
  `normal/`-folder samples — an internal inconsistency worth noting.
- `dysgraphia_28.png` is a repeated pangram-copying exercise ("the quick
  brown fox..."), a structured assessment task rather than free writing.
- `dysgraphia_9.png` / `dysgraphia_17.png`: Hamming distance 3, visually very
  similar "shark" passage content — likely the same underlying sample
  photographed or cropped twice.

Combined with the absence of any metadata, this pattern indicates the two
folders were most likely assembled by searching for images that visually
resemble each category, not from a documented, consistent labeling protocol.
This is why folder labels are treated as uncertain in this evaluation (see
`EXTERNAL_EVALUATION_REPORT.md` Section 2).
