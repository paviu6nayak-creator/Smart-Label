"""Measure the declaration checks against the synthetic dataset.

    python src/eval/eval_compliance.py                 # project OCR (PaddleOCR)
    python src/eval/eval_compliance.py --engine text   # skip OCR, test the rules alone
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.services.compliance import check_compliance  # noqa: E402
from backend.app.services.extractor import extract_fields  # noqa: E402

DATA_DIR = ROOT / "data" / "compliance"


def _text_lines(row: dict[str, str]) -> list[dict]:
    return [
        {"text": t, "confidence": 0.99, "box": [[0, i * 46], [900, i * 46], [900, i * 46 + 30], [0, i * 46 + 30]]}
        for i, t in enumerate(json.loads(row["text_lines"]))
    ]


def _ocr_lines(engine: str, image_path: str) -> list[dict]:
    if engine == "paddle":
        from backend.app.services.ocr import run_ocr

        return run_ocr(image_path)
    from rapidocr_onnxruntime import RapidOCR  # optional stand-in: pip install rapidocr-onnxruntime

    global _RAPID
    if "_RAPID" not in globals():
        _RAPID = RapidOCR()
    result, _ = _RAPID(image_path)
    return [{"box": box, "text": text, "confidence": float(score)} for box, text, score in result or []]


def evaluate(engine: str, data_dir: Path = DATA_DIR) -> dict[str, dict[str, int]]:
    """Count correct answers, false alarms (false True) and misses (false False) per check."""
    with (data_dir / "labels.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    stats: dict[str, dict[str, int]] = {}
    for row in rows:
        path = str(data_dir / row["image_path"])
        lines = _text_lines(row) if engine == "text" else _ocr_lines(engine, path)
        result = check_compliance(lines, extract_fields(lines), {"product_name": row["product_name"]}, image_path=path)
        checks = {**result["fssai"], **result["legal_metrology"]}
        for name in (k for k in row if k not in ("image_path", "product_name", "text_lines")):
            truth = row[name] == "1"
            found = bool(checks.get(name, {}).get("present"))
            s = stats.setdefault(name, {"total": 0, "correct": 0, "false_true": 0, "false_false": 0})
            s["total"] += 1
            s["correct"] += truth == found
            s["false_true"] += found and not truth
            s["false_false"] += truth and not found
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", choices=["paddle", "rapidocr", "text"], default="paddle")
    parser.add_argument("--data", type=Path, default=DATA_DIR)
    args = parser.parse_args()
    stats = evaluate(args.engine, args.data)
    total = sum(s["total"] for s in stats.values())
    correct = sum(s["correct"] for s in stats.values())
    out = [
        f"# Declaration checks on SYNTHETIC labels (engine: {args.engine})",
        "",
        f"Overall: {correct}/{total} ({correct / total:.1%}). These are computer-drawn labels, not real packages.",
        "",
        "| Check | Correct | Wrongly True | Wrongly False |",
        "| :--- | ---: | ---: | ---: |",
    ]
    out += [f"| `{k}` | {s['correct']}/{s['total']} | {s['false_true']} | {s['false_false']} |" for k, s in stats.items()]
    suffix = "" if args.data == DATA_DIR else f"_{args.data.name}"
    report = ROOT / "reports" / f"compliance_synthetic_{args.engine}{suffix}.md"
    report.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
