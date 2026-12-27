"""Tests for the selective OCR enhancement policy (no PaddleOCR model required)."""

import numpy as np

from backend.app.services.ocr import (
    _best_ocr_result,
    _enhance_for_ocr,
    _should_retry_with_enhancement,
)


def _lines(confidences: list[float]) -> list[dict]:
    return [
        {"text": f"label {index}", "confidence": confidence, "box": []}
        for index, confidence in enumerate(confidences)
    ]


def test_good_ocr_does_not_trigger_a_second_pass():
    assert _should_retry_with_enhancement(_lines([0.91, 0.88, 0.89, 0.92, 0.87])) is False


def test_low_confidence_or_too_few_lines_triggers_a_second_pass():
    assert _should_retry_with_enhancement(_lines([0.55, 0.60, 0.57, 0.61, 0.58])) is True
    assert _should_retry_with_enhancement(_lines([0.95, 0.94])) is True


def test_better_enhanced_result_is_selected_but_a_worse_one_is_not():
    original = _lines([0.62, 0.60, 0.58, 0.61])
    improved = _lines([0.81, 0.79, 0.83, 0.80, 0.78])
    worse = _lines([0.50, 0.51, 0.52, 0.49, 0.50])

    assert _best_ocr_result(original, improved) == improved
    assert _best_ocr_result(original, worse) == original


def test_enhancement_preserves_image_shape_and_type():
    image = np.full((32, 48, 3), 120, dtype=np.uint8)
    image[8:24, 12:36] = (40, 40, 40)
    enhanced = _enhance_for_ocr(image)

    assert enhanced.shape == image.shape
    assert enhanced.dtype == image.dtype


def test_small_image_upscaling_lanczos4_and_sharpness(tmp_path):
    import cv2
    from backend.app.services.ocr import _load_and_resize_image, compute_sharpness

    small_path = tmp_path / "small_screenshot.png"
    img = np.full((300, 400, 3), 240, dtype=np.uint8)
    cv2.putText(img, "SUGAR 10g", (20, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 20, 20), 2)
    cv2.imwrite(str(small_path), img)

    upscaled = _load_and_resize_image(str(small_path))
    # 400x300 (< 600px) -> 3x upscaled to 1200x900
    assert upscaled.shape[:2] == (900, 1200)
    assert compute_sharpness(upscaled) > 0.0

    med_path = tmp_path / "medium_screenshot.png"
    med = np.full((800, 1000, 3), 240, dtype=np.uint8)
    cv2.imwrite(str(med_path), med)
    upscaled_med = _load_and_resize_image(str(med_path))
    # 1000x800 (< 1400px) -> 2x upscaled to 2000x1600
    assert upscaled_med.shape[:2] == (1600, 2000)
