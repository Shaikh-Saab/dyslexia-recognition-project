from PIL import Image

from ml.analysis.content_scale_utils import (
    aggregate_predictions,
    detect_line_bands,
    group_bands_into_regions,
    sliding_windows,
)


def _synthetic_lines_image(num_lines: int, width: int = 400, line_height: int = 16, gap: int = 16) -> Image.Image:
    """White-background image with `num_lines` black horizontal stripes
    (simulating text lines), spaced by `gap` blank rows. _normalize_polarity
    will invert this (mean brightness > 127) to the dark-background/
    light-ink convention detect_line_bands expects."""
    height = num_lines * (line_height + gap) + gap
    image = Image.new("L", (width, height), color=255)
    pixels = image.load()
    for line_idx in range(num_lines):
        y0 = gap + line_idx * (line_height + gap)
        for y in range(y0, y0 + line_height):
            for x in range(width):
                pixels[x, y] = 0
    return image.convert("RGB")


def _blank_image(width: int = 400, height: int = 200) -> Image.Image:
    return Image.new("RGB", (width, height), color=(255, 255, 255))


def test_blank_image_returns_single_fallback_band():
    bands, normalized = detect_line_bands(_blank_image())
    assert len(bands) == 1
    assert bands[0][0] == 0
    assert bands[0][1] == normalized.height


def test_single_line_image_detects_one_band():
    bands, _ = detect_line_bands(_synthetic_lines_image(1))
    assert len(bands) == 1


def test_multi_line_image_detects_correct_band_count():
    bands, _ = detect_line_bands(_synthetic_lines_image(5))
    assert len(bands) == 5


def test_extremely_tall_image_handled_without_error():
    bands, normalized = detect_line_bands(_synthetic_lines_image(20, width=50))
    assert len(bands) == 20
    assert normalized.height > normalized.width


def test_extremely_wide_image_handled_without_error():
    bands, normalized = detect_line_bands(_synthetic_lines_image(1, width=3000))
    assert len(bands) == 1
    assert normalized.width > normalized.height


def test_detect_line_bands_is_deterministic():
    image = _synthetic_lines_image(4)
    bands_1, _ = detect_line_bands(image)
    bands_2, _ = detect_line_bands(image)
    assert bands_1 == bands_2


def test_group_bands_into_regions_respects_lines_per_region():
    bands = [(0, 10), (20, 30), (40, 50), (60, 70), (80, 90)]
    regions = group_bands_into_regions(bands, lines_per_region=2, pad_frac=0.0)
    # 5 bands grouped 2-at-a-time -> 3 regions (2,2,1)
    assert len(regions) == 3
    assert regions[0] == (0, 30)
    assert regions[1] == (40, 70)
    assert regions[2] == (80, 90)


def test_sliding_windows_respects_max_windows_cap():
    windows = sliding_windows(
        image_height=10000, avg_band_height=20, window_height_lines=3, overlap_frac=0.5, max_windows=12
    )
    assert len(windows) <= 12
    assert windows[0][0] == 0
    assert all(y1 > y0 for y0, y1 in windows)


def test_sliding_windows_covers_full_height_for_small_image():
    windows = sliding_windows(image_height=100, avg_band_height=20, window_height_lines=2, overlap_frac=0.25, max_windows=12)
    assert windows[-1][1] == 100


def test_sliding_windows_deterministic():
    windows_1 = sliding_windows(image_height=500, avg_band_height=15, window_height_lines=3, overlap_frac=0.25, max_windows=12)
    windows_2 = sliding_windows(image_height=500, avg_band_height=15, window_height_lines=3, overlap_frac=0.25, max_windows=12)
    assert windows_1 == windows_2


def test_aggregate_mean():
    pred, prob = aggregate_predictions(probs=[0.2, 0.3, 0.9], preds=[0, 0, 1], method="mean")
    assert prob == (0.2 + 0.3 + 0.9) / 3
    assert pred == (1 if prob >= 0.5 else 0)


def test_aggregate_median():
    pred, prob = aggregate_predictions(probs=[0.1, 0.6, 0.7], preds=[0, 1, 1], method="median")
    assert prob == 0.6
    assert pred == 1


def test_aggregate_majority_clear_winner():
    pred, prob = aggregate_predictions(probs=[0.9, 0.8, 0.1], preds=[1, 1, 0], method="majority")
    assert pred == 1


def test_aggregate_majority_tie_broken_by_mean_probability():
    # Tied 1-1 on predicted labels; mean probability (0.7) >= 0.5 -> predict 1.
    pred, prob = aggregate_predictions(probs=[0.9, 0.5], preds=[1, 0], method="majority")
    assert pred == 1


def test_aggregate_max_picks_highest_probability_region():
    pred, prob = aggregate_predictions(probs=[0.2, 0.95, 0.4], preds=[0, 1, 0], method="max")
    assert prob == 0.95
    assert pred == 1


def test_aggregate_unknown_method_raises():
    try:
        aggregate_predictions(probs=[0.5], preds=[0], method="not_a_real_method")
        assert False, "expected ValueError for unknown aggregation method"
    except ValueError:
        pass
