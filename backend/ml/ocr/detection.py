"""Detects whether an image contains any text/handwriting-shaped regions at
all, so the app can reject clearly-off-topic uploads (a photo of a random
object, a blank page) before running the (already fragile) dysgraphia CNN on
content it was never going to meaningfully assess.

Deliberately uses EasyOCR's *detection* stage only (`reader.detect()`), not
full text recognition. Dysgraphic handwriting is, by definition, sometimes
hard to read -- gating on successful character recognition would risk
rejecting exactly the illegible samples this app exists to assess. Gating on
detected text-*region* presence (stroke/character-shaped groupings) avoids
that failure mode, though it's still a heuristic: very faint handwriting
could be missed, and dense non-text textures could occasionally be mistaken
for text.
"""

from functools import lru_cache

import easyocr
import numpy as np
from PIL import Image


@lru_cache
def get_ocr_reader() -> easyocr.Reader:
    """Loads the OCR detector once and caches it; reused across requests."""
    return easyocr.Reader(["en"], gpu=False)


def has_detectable_text(image: Image.Image) -> bool:
    reader = get_ocr_reader()
    arr = np.array(image.convert("RGB"))
    horizontal_list, free_list = reader.detect(arr)
    # detect() returns one list per image in the batch (batch size 1 here).
    return bool(horizontal_list[0]) or bool(free_list[0])
