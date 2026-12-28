"""Train the FSSAI logo detector and measure it with grouped cross-validation.

    pip install ultralytics onnx
    python src/fssai_logo/train.py --images "path/to/FSSAI DATASET" --negatives path/to/photos_without_logo

``data/fssai_logo/labels.json`` holds the logo boxes. Images in the same group (near-duplicates)
always fall on the same side of a split. Every image is scored by a model that never saw it.
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.app.services.logo_detector import CONFIDENCE, WEIGHTS, detect_logos  # noqa: E402

FOLDS = 4
SYNTHETIC = 120
TRAIN_ARGS = dict(imgsz=480, epochs=40, batch=16, freeze=10, workers=2, device="cpu", seed=0,
                  degrees=10, scale=0.6, translate=0.15, perspective=0.0005, fliplr=0.0, mosaic=1.0,
                  close_mosaic=8, plots=False, val=False, verbose=False)


def make_folds(labels: dict) -> list[list[str]]:
    groups: dict[int, list[str]] = {}
    for name, item in labels.items():
        groups.setdefault(item["group"], []).append(name)
    order = list(groups.values())
    random.Random(0).shuffle(order)
    order.sort(key=len, reverse=True)
    folds: list[list[str]] = [[] for _ in range(FOLDS)]
    for group in order:
        min(folds, key=len).extend(group)
    return folds


def composite(crops: list, backgrounds: list, rng: random.Random) -> tuple[np.ndarray, list]:
    """Paste training logos at random size, angle and colour onto photos that have no logo."""
    canvas = cv2.resize(cv2.imread(str(rng.choice(backgrounds))), (640, 640))
    if rng.random() < 0.3:  # a flat pale packet colour
        canvas[:] = [rng.randint(150, 255) for _ in range(3)]
    boxes: list = []
    for _ in range(rng.choice([0, 1, 1, 1, 2])):
        logo = rng.choice(crops).copy()
        width = int(640 * float(np.exp(rng.uniform(np.log(0.05), np.log(0.55)))))
        height = max(8, int(width * logo.shape[0] / logo.shape[1]))
        if height >= 600:
            continue
        logo = cv2.resize(logo, (width, height), interpolation=cv2.INTER_AREA)
        if rng.random() < 0.2:  # many packs print the logo in a single colour
            gray = cv2.cvtColor(logo, cv2.COLOR_BGR2GRAY)
            logo = cv2.cvtColor(cv2.normalize(gray, None, 0, 255, cv2.NORM_MINMAX), cv2.COLOR_GRAY2BGR)
        x, y = rng.randint(0, 640 - width), rng.randint(0, 640 - height)
        if any(x < b[2] and x + width > b[0] and y < b[3] and y + height > b[1] for b in boxes):
            continue
        canvas[y : y + height, x : x + width] = logo
        boxes.append([x, y, x + width, y + height])
    if rng.random() < 0.5:
        canvas = cv2.GaussianBlur(canvas, (0, 0), rng.uniform(0.3, 1.2))
    canvas = cv2.convertScaleAbs(canvas, alpha=rng.uniform(0.7, 1.25), beta=rng.uniform(-25, 25))
    return canvas, boxes


def write_sample(folder: Path, stem: str, image: np.ndarray, boxes: list) -> None:
    height, width = image.shape[:2]
    cv2.imwrite(str(folder / "images" / f"{stem}.jpg"), image)
    lines = [f"0 {(x1 + x2) / 2 / width} {(y1 + y2) / 2 / height} {(x2 - x1) / width} {(y2 - y1) / height}"
             for x1, y1, x2, y2 in boxes]
    (folder / "labels" / f"{stem}.txt").write_text("\n".join(lines))


def train(names: list[str], labels: dict, images: Path, backgrounds: list, work: Path, base: str) -> Path:
    from ultralytics import YOLO

    shutil.rmtree(work, ignore_errors=True)
    for sub in ("images", "labels"):
        (work / "data" / sub).mkdir(parents=True)
    crops = []
    for index, name in enumerate(names):
        image = cv2.imread(str(images / name))
        write_sample(work / "data", f"real{index}", image, labels[name]["boxes"])
        for x1, y1, x2, y2 in labels[name]["boxes"]:
            if x2 - x1 >= 80:
                crops.append(image[int(y1) : int(y2), int(x1) : int(x2)])
    rng = random.Random(1)
    for index in range(SYNTHETIC):
        write_sample(work / "data", f"synth{index}", *composite(crops, backgrounds, rng))
    config = work / "data.yaml"
    config.write_text(f"path: {work / 'data'}\ntrain: images\nval: images\nnames: {{0: fssai_logo}}\n")
    model = YOLO(base)
    model.train(data=str(config), project=str(work), name="run", exist_ok=True, **TRAIN_ARGS)
    exported = YOLO(str(work / "run" / "weights" / "last.pt")).export(format="onnx", imgsz=640, opset=12)
    return Path(exported)


def iou(a: list, b: list) -> float:
    w = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - w * h
    return w * h / union if union else 0.0


def evaluate(results: list) -> dict:
    """``results`` is one (detections, true_boxes) pair per image; a hit needs IoU >= 0.5."""
    scored, truth_count, images_found, images_with_logo = [], 0, 0, 0
    for detections, truth in results:
        truth_count += len(truth)
        used: set[int] = set()
        for det in sorted(detections, key=lambda d: -d["confidence"]):
            best = max((i for i in range(len(truth)) if i not in used), key=lambda i: iou(det["box"], truth[i]), default=None)
            hit = best is not None and iou(det["box"], truth[best]) >= 0.5
            if hit:
                used.add(best)
            scored.append((det["confidence"], hit))
        images_with_logo += bool(truth)
        images_found += bool(used)
    scored.sort(reverse=True)
    hits = np.cumsum([hit for _, hit in scored])
    precision_curve = hits / np.arange(1, len(scored) + 1)
    envelope = np.maximum.accumulate(precision_curve[::-1])[::-1]
    ap50 = float(sum(p for p, (_, hit) in zip(envelope, scored) if hit) / max(truth_count, 1))
    kept = [hit for conf, hit in scored if conf >= CONFIDENCE]
    return {
        "logos": truth_count,
        "found": int(sum(kept)),
        "false_detections": len(kept) - int(sum(kept)),
        "recall": sum(kept) / max(truth_count, 1),
        "precision": sum(kept) / max(len(kept), 1),
        "ap50": ap50,
        "images_with_logo": images_with_logo,
        "images_found": images_found,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--images", type=Path, required=True)
    parser.add_argument("--negatives", type=Path, required=True, help="photos without the logo")
    parser.add_argument("--base", default="yolov8n.pt")
    parser.add_argument("--work", type=Path, default=ROOT / "models" / "fssai_logo")
    args = parser.parse_args()
    work = args.work.resolve()
    labels = json.loads((ROOT / "data" / "fssai_logo" / "labels.json").read_text())
    negatives = sorted(args.negatives.glob("*.jpg"))
    random.Random(0).shuffle(negatives)
    backgrounds, unseen = negatives[: len(negatives) // 2], negatives[len(negatives) // 2 :]

    results, false_alarm_images, per_image = [], 0, {}
    for number, test_names in enumerate(make_folds(labels)):
        train_names = [n for n in labels if n not in test_names]
        model = train(train_names, labels, args.images, backgrounds, work / f"fold{number}", args.base)
        for name in test_names:
            # Low threshold so AP can be computed; the other figures apply CONFIDENCE.
            detections = detect_logos(cv2.imread(str(args.images / name)), weights=model, confidence=0.01)
            results.append((detections, labels[name]["boxes"]))
            per_image[name] = {"fold": number, "detections": detections}
        for path in unseen[number::FOLDS]:
            false_alarm_images += bool(detect_logos(cv2.imread(str(path)), weights=model))
        print(f"FOLD {number} done: {evaluate(results[-len(test_names):])}", flush=True)

    report = evaluate(results) | {"negative_images": len(unseen), "negative_images_flagged": false_alarm_images}
    print("CROSS-VALIDATION", json.dumps(report), flush=True)
    (work / "cv_results.json").write_text(json.dumps({"summary": report, "images": per_image}))

    final = train(list(labels), labels, args.images, backgrounds, work / "final", args.base)
    WEIGHTS.parent.mkdir(exist_ok=True)
    shutil.copy(final, WEIGHTS)
    flagged = sum(bool(detect_logos(cv2.imread(str(p)))) for p in unseen)
    print(f"FINAL model saved; flags {flagged}/{len(unseen)} unseen photos without a logo", flush=True)


if __name__ == "__main__":
    main()
