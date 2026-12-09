"""Pretrained PaddleOCR service for Smart Label (CPU-optimized mobile models)."""

from __future__ import annotations

import logging
from typing import Any

import cv2
import numpy as np

logger = logging.getLogger(__name__)

MAX_IMAGE_SIDE = 1280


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


# Module-level singleton: initialized once on import, never re-initialized across images.
_OCR_ENGINE: Any = _create_ocr_singleton()


def _load_and_resize_image(image_path: str, max_side: int = MAX_IMAGE_SIDE) -> np.ndarray:
    """Read image in memory and downscale so max(height, width) <= max_side."""
    img = cv2.imread(image_path)
    if img is None:
        raise ValueError(f"Could not read image: {image_path}")
    h, w = img.shape[:2]
    longest = max(h, w)
    if longest > max_side:
        scale = max_side / float(longest)
        new_w = max(1, int(round(w * scale)))
        new_h = max(1, int(round(h * scale)))
        img = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)
    return img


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


def run_ocr(image_path: str) -> list[dict[str, Any]]:
    """Run pretrained English PaddleOCR on a resized image and return top-to-bottom sorted lines."""
    img = _load_and_resize_image(image_path, MAX_IMAGE_SIDE)
    if hasattr(_OCR_ENGINE, "predict"):
        raw = _OCR_ENGINE.predict(img)
    else:
        raw = _OCR_ENGINE.ocr(img, cls=False)
    return _parse_predict_output(raw)
