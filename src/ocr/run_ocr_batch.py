"""Batch-run pretrained PaddleOCR on data/splits/tuning.csv ONLY.

Caches per-image JSON results in data/ocr_cache/ and writes reports/ocr_baseline_report.md.
Never touches data/splits/test.csv.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.services.ocr import run_ocr

TUNING_CSV = ROOT / "data" / "splits" / "tuning.csv"
CACHE_DIR = ROOT / "data" / "ocr_cache"
REPORT_PATH = ROOT / "reports" / "ocr_baseline_report.md"


def cache_path_for(image_path: str) -> Path:
    digest = hashlib.md5(image_path.encode("utf-8")).hexdigest()[:12]
    stem = Path(image_path).stem
    return CACHE_DIR / f"{stem}_{digest}.json"


def main() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)

    with TUNING_CSV.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    total = len(rows)
    failures: list[tuple[str, str]] = []
    times: list[float] = []
    confidences: list[float] = []

    for idx, row in enumerate(rows, 1):
        rel_path = row["image_path"]
        abs_path = ROOT / rel_path
        c_path = cache_path_for(rel_path)

        if c_path.exists():
            cached = json.loads(c_path.read_text(encoding="utf-8"))
            times.append(float(cached.get("elapsed_sec", 0.0)))
            for item in cached.get("lines", []):
                confidences.append(float(item.get("confidence", 0.0)))
            continue

        t0 = time.perf_counter()
        try:
            lines = run_ocr(str(abs_path))
            elapsed = time.perf_counter() - t0
            times.append(elapsed)
            for item in lines:
                confidences.append(float(item.get("confidence", 0.0)))
            payload = {
                "image_path": rel_path,
                "source": row["source"],
                "elapsed_sec": round(elapsed, 4),
                "lines": lines,
            }
            c_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"[{idx}/{total}] OK {rel_path} ({len(lines)} lines, {elapsed:.2f}s)", flush=True)
        except Exception as exc:
            elapsed = time.perf_counter() - t0
            failures.append((rel_path, f"{type(exc).__name__}: {exc}"))
            print(f"[{idx}/{total}] FAIL {rel_path} -> {type(exc).__name__}: {exc}", flush=True)

    avg_time = sum(times) / len(times) if times else 0.0
    avg_conf = sum(confidences) / len(confidences) if confidences else 0.0

    report_lines = [
        "# PaddleOCR Baseline Report (Tuning Split Only)",
        "",
        f"- **Total tuning images**: {total}",
        f"- **Succeeded**: {total - len(failures)}",
        f"- **Failures**: {len(failures)}",
        f"- **Average inference time**: {avg_time:.2f} s/image",
        f"- **Average OCR confidence**: {avg_conf:.4f}",
        "",
    ]
    if failures:
        report_lines.append("## Failures")
        for p, err in failures[:20]:
            report_lines.append(f"- `{p}`: `{err}`")

    REPORT_PATH.write_text("\n".join(report_lines), encoding="utf-8")
    print(f"\nSaved report to {REPORT_PATH}")


if __name__ == "__main__":
    main()
