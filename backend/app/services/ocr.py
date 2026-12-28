"""Pretrained PaddleOCR service for Smart Label (CPU-optimized mobile models)."""

from __future__ import annotations

import logging
import threading
from typing import Any

import cv2
import numpy as np

logger = logging.getLogger(__name__)

MAX_IMAGE_SIDE = 1280
UPSCALE_MIN_SIDE = 1400
MAX_UPSCALED_SIDE = 2400
OCR_RETRY_CONFIDENCE = 0.70
OCR_RETRY_MIN_READABLE_LINES = 5

# PaddleOCR is shared by all requests and is not safe to call from several threads at once.
_OCR_LOCK = threading.Lock()


class ImageReadError(ValueError):
    """Raised when a file cannot be decoded as an image."""


def _create_ocr_singleton() -> Any:
    """Initialize lightweight mobile PaddleOCR once as a module-level singleton."""
    from paddleocr import PaddleOCR

    kwargs: dict[str, Any] = {
        "lang": "en",
        "text_detection_model_name": "PP-OCRv5_mobile_det",
        "text_recognition_model_name": "PP-OCRv5_mobile_rec",
        "use_doc_orientation_classify": False,
        "use_doc_unwarping": False,
        "use_textline_orientation": False,
        "text_det_limit_side_len": MAX_IMAGE_SIDE,
    }
    try:
        return PaddleOCR(**kwargs)
    except (TypeError, ValueError):
        # Fallback to PP-OCRv4 or minimal signature if mobile model names differ
        try:
            return PaddleOCR(
                lang="en",
                ocr_version="PP-OCRv4",
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
            )
        except TypeError:
            return PaddleOCR(lang="en", use_angle_cls=False)


# Lazily initialized once, on the first OCR request.  This keeps application startup
# and unit tests independent of PaddleOCR model loading.
_OCR_ENGINE: Any | None = None


def _get_ocr_engine() -> Any:
    global _OCR_ENGINE
    if _OCR_ENGINE is None:
        _OCR_ENGINE = _create_ocr_singleton()
    return _OCR_ENGINE


def compute_sharpness(img: np.ndarray) -> float:
    """Evaluate Laplacian variance sharpness on an image (used after upscaling)."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def _upscale_and_sharpen_small_image(img: np.ndarray) -> np.ndarray:
    """Upscale low-res images/screenshots (<1400px) 2x-3x with Lanczos4, light denoise, and unsharp mask."""
    h, w = img.shape[:2]
    longest = max(h, w)
    if longest >= UPSCALE_MIN_SIDE:
        return img

    factor = 3.0 if longest < 600 else 2.0
    if longest * factor > MAX_UPSCALED_SIDE:
        factor = MAX_UPSCALED_SIDE / float(longest)
    new_w = max(1, int(round(w * factor)))
    new_h = max(1, int(round(h * factor)))

    upscaled = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_LANCZOS4)
    # Light edge-preserving denoise for JPEG/screenshot compression artifacts
    denoised = cv2.bilateralFilter(upscaled, d=5, sigmaColor=25, sigmaSpace=25)
    # Gentle unsharp masking to crisp up small UI/label text
    blurred = cv2.GaussianBlur(denoised, (0, 0), 1.0)
    return cv2.addWeighted(denoised, 1.30, blurred, -0.30, 0)


def _load_and_resize_image(image_path: str, max_side: int = MAX_IMAGE_SIDE) -> np.ndarray:
    """Read image, downscale oversized camera photos, or upscale low-res screenshots."""
    img = cv2.imread(image_path)
    if img is None:
        raise ImageReadError(f"Could not read image: {image_path}")
    h, w = img.shape[:2]
    longest = max(h, w)
    if longest > MAX_UPSCALED_SIDE:
        scale = max_side / float(longest)
        new_w = max(1, int(round(w * scale)))
        new_h = max(1, int(round(h * scale)))
        img = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)
    elif longest < UPSCALE_MIN_SIDE:
        img = _upscale_and_sharpen_small_image(img)
    return img


def load_for_ocr(image_path: str) -> np.ndarray | None:
    """The image as OCR sees it, so other detectors share its coordinates. None if unreadable."""
    try:
        return _load_and_resize_image(image_path)
    except ImageReadError:
        return None


def _enhance_for_ocr(img: np.ndarray) -> np.ndarray:
    """Improve local contrast on difficult labels while retaining colour boundaries.

    This is deliberately a fallback rather than the default pass: aggressive
    thresholding can erase faint characters or barcode detail on already-good photos.
    """
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    lightness, a_channel, b_channel = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced_lightness = clahe.apply(lightness)
    enhanced = cv2.cvtColor(
        cv2.merge((enhanced_lightness, a_channel, b_channel)), cv2.COLOR_LAB2BGR
    )
    # No non-local-means denoising: it took over a second per photo.
    blurred = cv2.GaussianBlur(enhanced, (0, 0), 1.0)
    return cv2.addWeighted(enhanced, 1.35, blurred, -0.35, 0)


def _readable_line_count(lines: list[dict[str, Any]]) -> int:
    return sum(1 for item in lines if len(str(item.get("text") or "").strip()) >= 2)


def _mean_confidence(lines: list[dict[str, Any]]) -> float:
    confidences = [float(item.get("confidence", 0.0)) for item in lines]
    return sum(confidences) / len(confidences) if confidences else 0.0


def _should_retry_with_enhancement(lines: list[dict[str, Any]]) -> bool:
    """Retry only when the normal OCR result is unlikely to be usable."""
    return (
        _mean_confidence(lines) < OCR_RETRY_CONFIDENCE
        or _readable_line_count(lines) < OCR_RETRY_MIN_READABLE_LINES
    )


def _result_quality(lines: list[dict[str, Any]]) -> float:
    """Confidence-led score with a small reward for additional readable lines."""
    return _mean_confidence(lines) + min(_readable_line_count(lines), 15) * 0.01


def _best_ocr_result(
    original: list[dict[str, Any]], enhanced: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    return enhanced if _result_quality(enhanced) > _result_quality(original) else original


def _run_engine(engine: Any, image: np.ndarray) -> list[dict[str, Any]]:
    raw = engine.predict(image) if hasattr(engine, "predict") else engine.ocr(image, cls=False)
    return _parse_predict_output(raw)


def _parse_predict_output(raw: Any) -> list[dict[str, Any]]:
    """Normalize PaddleOCR 3.x .predict() or 2.x .ocr() output to sorted list[dict]."""
    items: list[dict[str, Any]] = []
    if not raw:
        return items

    first = raw[0] if isinstance(raw, list) and raw else raw
    if isinstance(first, dict) or (hasattr(first, "get") and "rec_texts" in first):
        texts = first.get("rec_texts") or []
        scores = first.get("rec_scores") or []
        polys = first.get("dt_polys") or first.get("rec_polys") or []
        for idx, text in enumerate(texts):
            box = (
                polys[idx].tolist()
                if idx < len(polys) and hasattr(polys[idx], "tolist")
                else list(polys[idx])
                if idx < len(polys)
                else []
            )
            conf = float(scores[idx]) if idx < len(scores) else 0.0
            items.append({"text": str(text), "box": box, "confidence": conf})
    elif isinstance(first, list):
        for line in first:
            if not line or len(line) < 2:
                continue
            box = line[0]
            text_info = line[1]
            items.append(
                {
                    "text": str(text_info[0]),
                    "box": [list(pt) for pt in box],
                    "confidence": float(text_info[1]),
                }
            )

    def _sort_key(entry: dict[str, Any]) -> tuple[float, float]:
        box = entry.get("box") or []
        if not box:
            return (0.0, 0.0)
        ys = [float(pt[1]) for pt in box if len(pt) >= 2]
        xs = [float(pt[0]) for pt in box if len(pt) >= 2]
        return (min(ys) if ys else 0.0, min(xs) if xs else 0.0)

    items.sort(key=_sort_key)
    return items


def warm_up() -> None:
    """Load the OCR models ahead of time so the first scan does not wait for them."""
    try:
        with _OCR_LOCK:
            _get_ocr_engine()
    except Exception:  # the first request will try again and report the error
        logger.warning("Could not load the OCR models at startup", exc_info=True)


def run_ocr(image_path: str) -> list[dict[str, Any]]:
    """Run OCR and retry a contrast-enhanced image only when the first pass is weak."""
    img = _load_and_resize_image(image_path, MAX_IMAGE_SIDE)
    with _OCR_LOCK:
        return _run_with_retry(img, image_path)


def _run_with_retry(img: np.ndarray, image_path: str) -> list[dict[str, Any]]:
    engine = _get_ocr_engine()
    original_lines = _run_engine(engine, img)
    if not _should_retry_with_enhancement(original_lines):
        return original_lines

    enhanced_lines = _run_engine(engine, _enhance_for_ocr(img))
    selected = _best_ocr_result(original_lines, enhanced_lines)
    if selected is enhanced_lines:
        logger.info("Using contrast-enhanced OCR result for %s", image_path)
    return selected
