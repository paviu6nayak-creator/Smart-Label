"""Measure extract_fields() accuracy on the synthetic compliance labels.

These are computer-drawn labels with a known answer sheet
(data/compliance/labels.csv). The `text_lines` column holds the exact
text the OCR would read, so this isolates the *extraction* logic
(regular-expression field parsing) from OCR recognition.

    python src/eval/eval_extraction_synthetic.py
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.services.extractor import extract_fields  # noqa: E402

DATA_DIR = ROOT / "data" / "compliance"
LABELS = DATA_DIR / "labels.csv"

# (answer-sheet column, extracted field path)
FIELD_MAP = [
    ("mrp", ("legal_metrology", "mrp")),
    ("net_quantity", ("legal_metrology", "net_content")),
    ("expiry_or_use_by_date", ("legal_metrology", "expiry_date")),
    ("manufacture_date", ("legal_metrology", "mfg_date")),
]


def _text_lines(row: dict[str, str]) -> list[dict]:
    return [
        {
            "text": t,
            "confidence": 0.99,
            "box": [[0, i * 46], [900, i * 46], [900, i * 46 + 30], [0, i * 46 + 30]],
        }
        for i, t in enumerate(json.loads(row["text_lines"]))
    ]


def _get(extracted: dict, path: tuple[str, str]):
    return extracted[path[0]][path[1]]


def main() -> None:
    with LABELS.open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r.get("text_lines")]

    stats: dict[str, dict[str, int]] = {
        name: {"labeled": 0, "present_truth": 0, "correct": 0, "false_pos": 0, "false_neg": 0}
        for name, _ in FIELD_MAP
    }

    for row in rows:
        extracted = extract_fields(_text_lines(row))
        for col, path in FIELD_MAP:
            truth_str = row.get(col, "").strip()
            if truth_str not in ("0", "1"):
                continue
            truth = truth_str == "1"
            value = _get(extracted, path)
            found = bool(value)
            s = stats[col]
            s["labeled"] += 1
            s["present_truth"] += truth
            if truth == found:
                s["correct"] += 1
            else:
                s["false_pos" if found else "false_neg"] += 1

    lines = ["# Extraction accuracy (synthetic labels, OCR isolated)", ""]
    total_lab, total_cor = 0, 0
    for name, s in stats.items():
        acc = s["correct"] / s["labeled"] if s["labeled"] else 0.0
        total_lab += s["labeled"]
        total_cor += s["correct"]
        lines.append(
            f"- `{name}`: {s['correct']}/{s['labeled']} "
            f"({acc:.1%})  [truth present: {s['present_truth']}, "
            f"false +: {s['false_pos']}, false -: {s['false_neg']}]"
        )
    lines.append("")
    lines.append(f"**Overall extraction accuracy: {total_cor}/{total_lab} ({total_cor / total_lab:.1%})**")
    report = ROOT / "reports" / "extraction_synthetic_text.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
