"""Find the FSSAI logo in a label photo with a small trained detector (YOLOv8n, ONNX)."""

from __future__ import annotations

import logging
import re
import threading
from pathlib import Path
from typing import Any

import cv2
import numpy as np

logger = logging.getLogger(__name__)

WEIGHTS = Path(__file__).resolve().parent.parent / "weights" / "fssai_logo.onnx"
INPUT_SIZE = 640
CONFIDENCE = 0.40
NMS_IOU = 0.45

_NET: Any | None = None
_LOCK = threading.Lock()  # an OpenCV DNN network must not be shared between threads


def _letterbox(image: np.ndarray) -> tuple[np.ndarray, float, int, int]:
    """Resize keeping the aspect ratio and pad to a square."""
    height, width = image.shape[:2]
    scale = INPUT_SIZE / max(height, width)
    new_w, new_h = max(1, round(width * scale)), max(1, round(height * scale))
    canvas = np.full((INPUT_SIZE, INPUT_SIZE, 3), 114, np.uint8)
    left, top = (INPUT_SIZE - new_w) // 2, (INPUT_SIZE - new_h) // 2
    canvas[top : top + new_h, left : left + new_w] = cv2.resize(image, (new_w, new_h))
    return canvas, scale, left, top


def detect_logos(image: np.ndarray, weights: Path = WEIGHTS, confidence: float = CONFIDENCE) -> list[dict[str, Any]]:
    """Return ``[{"box": [x1, y1, x2, y2], "confidence": c}]`` in the image's pixel coordinates."""
    global _NET
    canvas, scale, left, top = _letterbox(image)
    blob = cv2.dnn.blobFromImage(canvas, 1 / 255.0, swapRB=True)
    with _LOCK:
        if weights == WEIGHTS:
            if _NET is None:
                _NET = cv2.dnn.readNetFromONNX(str(weights))
            net = _NET
        else:
            net = cv2.dnn.readNetFromONNX(str(weights))
        net.setInput(blob)
        output = net.forward()[0]  # shape (5, anchors): centre x, centre y, width, height, score

    output = output[:, output[4] >= confidence]
    boxes, scores = [], []
    for cx, cy, w, h, score in output.T:
        boxes.append([float((cx - w / 2 - left) / scale), float((cy - h / 2 - top) / scale), float(w / scale), float(h / scale)])
        scores.append(float(score))
    keep = cv2.dnn.NMSBoxes(boxes, scores, confidence, NMS_IOU) if boxes else []
    height, width = image.shape[:2]
    found = []
    for index in np.asarray(keep).reshape(-1):
        x, y, w, h = boxes[index]
        found.append(
            {
                "box": [max(0.0, x), max(0.0, y), min(float(width), x + w), min(float(height), y + h)],
                "confidence": scores[index],
            }
        )
    return found


# 14 digits starting with 1 (licence) or 2 (registration), possibly spaced or hyphenated
LICENCE_NUMBER = re.compile(r"(?<!\d)[12](?:[\s-]?\d){13}(?!\d)")
# How far the number may sit from the logo, measured in logo widths / heights
NEAR_WIDTHS = 1.5
NEAR_HEIGHTS = 3.0


def licence_near_logo(logos: list[dict[str, Any]], ocr_lines: list[dict[str, Any]]) -> str:
    """Return the 14-digit number closest to a logo, or "" if none is near enough.

    ``ocr_lines`` must use the same pixel coordinates as the image the logos were found in.
    """
    best: tuple[float, str] | None = None
    for line in ocr_lines:
        match = LICENCE_NUMBER.search(str(line.get("text") or ""))
        box = line.get("box")
        if not match or not box:
            continue
        xs, ys = [float(p[0]) for p in box], [float(p[1]) for p in box]
        for logo in logos:
            x1, y1, x2, y2 = logo["box"]
            width, height = max(x2 - x1, 1.0), max(y2 - y1, 1.0)
            gap_x = max(x1 - max(xs), min(xs) - x2, 0.0) / width
            gap_y = max(y1 - max(ys), min(ys) - y2, 0.0) / height
            if gap_x <= NEAR_WIDTHS and gap_y <= NEAR_HEIGHTS:
                distance = (gap_x**2 + gap_y**2) ** 0.5
                if best is None or distance < best[0]:
                    best = (distance, match.group(0))
    return best[1] if best else ""
