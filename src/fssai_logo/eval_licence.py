"""Test "the 14-digit number next to the logo is the licence number" on drawn pack labels.

Run after train.py. Each logo comes from an image its detector never trained on. OCR is RapidOCR.

    pip install rapidocr-onnxruntime
    python src/fssai_logo/eval_licence.py --images "path/to/FSSAI DATASET"
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

import cv2
import numpy as np
from rapidocr_onnxruntime import RapidOCR

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))
from backend.app.services.logo_detector import detect_logos, licence_near_logo  # noqa: E402
from train import make_folds  # noqa: E402

PACKS = 120


def draw_pack(logo: np.ndarray | None, rng: random.Random) -> tuple[np.ndarray, str]:
    """A plain pack label: ingredients, a barcode number and, beside the logo, a bare 14-digit number."""
    canvas = np.full((1400, 1100, 3), [rng.randint(215, 255) for _ in range(3)], np.uint8)

    def write(text: str, x: int, y: int, scale: float) -> None:
        cv2.putText(canvas, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, (20, 20, 20), 2, cv2.LINE_AA)

    write("CRUNCHY SNACK MIX", 60, 90, 1.6)
    write("Ingredients: gram flour, peanuts, oil, salt, spices", 60, 160, 0.9)
    write("Net Qty: 200 g   MRP Rs. 50.00", 60, 210, 0.9)
    number = str(rng.choice([1, 2])) + "".join(rng.choice("0123456789") for _ in range(13))
    write("8901" + "".join(rng.choice("0123456789") for _ in range(9)), 650, 1340, 1.0)  # 13-digit barcode
    if logo is None:
        write(number, 60, 1340, 0.9)  # 14 digits with no logo must not be taken
        return canvas, ""
    width = rng.randint(150, 320)
    height = int(width * logo.shape[0] / logo.shape[1])
    x, y = rng.randint(60, 560), rng.randint(350, 850)
    canvas[y : y + height, x : x + width] = cv2.resize(logo, (width, height), interpolation=cv2.INTER_AREA)
    if rng.random() < 0.7:  # below the logo
        write(number, max(10, x + rng.randint(-20, 20)), y + height + rng.randint(30, 80), rng.uniform(0.7, 1.0))
    else:  # to the right of it
        write(number, x + width + rng.randint(15, 60), y + height // 2 + 10, 0.7)
    return canvas, number


def read_lines(engine: RapidOCR, image: np.ndarray) -> list[dict]:
    result, _ = engine(image)
    return [{"box": box, "text": text, "confidence": float(score)} for box, text, score in (result or [])]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--images", type=Path, required=True)
    parser.add_argument("--work", type=Path, default=ROOT / "models" / "fssai_logo")
    args = parser.parse_args()
    work = args.work.resolve()
    labels = json.loads((ROOT / "data" / "fssai_logo" / "labels.json").read_text())
    pool = []
    for fold, names in enumerate(make_folds(labels)):
        model = work / f"fold{fold}" / "run" / "weights" / "last.onnx"
        for name in names:
            image = cv2.imread(str(args.images / name))
            for x1, y1, x2, y2 in labels[name]["boxes"]:
                if x2 - x1 >= 150:  # sharp enough to print on a label
                    pool.append((image[int(y1) : int(y2), int(x1) : int(x2)], model))
    rng, engine = random.Random(7), RapidOCR()
    counts = {"packs_with_logo": 0, "logo_found": 0, "licence_exact": 0, "licence_wrong": 0,
              "packs_without_logo": 0, "false_licence": 0}
    for index in range(PACKS):
        logo, model = rng.choice(pool)
        with_logo = index % 4 != 0
        image, number = draw_pack(logo if with_logo else None, rng)
        found = detect_logos(image, weights=model)
        read = licence_near_logo(found, read_lines(engine, image)) if found else ""
        read = "".join(ch for ch in read if ch.isdigit())
        if with_logo:
            counts["packs_with_logo"] += 1
            counts["logo_found"] += bool(found)
            counts["licence_exact"] += read == number
            counts["licence_wrong"] += bool(read) and read != number
        else:
            counts["packs_without_logo"] += 1
            counts["false_licence"] += bool(read)
    print(json.dumps(counts))


if __name__ == "__main__":
    main()
