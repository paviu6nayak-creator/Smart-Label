"""Evaluate rule-based extractor + validator on data/splits/tuning.csv cached OCR ONLY."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.services.allergen_engine import map_tags_to_fssai
from backend.app.services.extractor import extract_fields
from backend.app.services.validator import lookup_packsense, validate_extracted

TUNING_CSV = ROOT / "data" / "splits" / "tuning.csv"
ANSWER_KEY_CSV = ROOT / "data" / "answer_key.csv"
CACHE_DIR = ROOT / "data" / "ocr_cache"
REPORT_PATH = ROOT / "reports" / "tuning_validation_report.md"


def cache_path_for(image_path: str) -> Path:
    digest = hashlib.md5(image_path.encode("utf-8")).hexdigest()[:12]
    stem = Path(image_path).stem
    return CACHE_DIR / f"{stem}_{digest}.json"


def _extract_barcode(notes: str) -> str | None:
    m = re.search(r"code=([0-9]+)", notes or "")
    return m.group(1) if m else None


def main() -> None:
    with TUNING_CSV.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    answer_key_by_path: dict[str, dict[str, str]] = {}
    if ANSWER_KEY_CSV.exists():
        with ANSWER_KEY_CSV.open("r", encoding="utf-8", newline="") as f:
            for ak_row in csv.DictReader(f):
                answer_key_by_path[ak_row["image_path"]] = ak_row

    quality_counts: Counter[str] = Counter()
    overall_counts: Counter[str] = Counter()
    sugar_status: Counter[str] = Counter()
    net_status: Counter[str] = Counter()
    allergen_status: Counter[str] = Counter()
    critical_alerts = 0
    lm_extracted = Counter()

    samples: list[dict] = []

    for row in rows:
        ak = answer_key_by_path.get(row["image_path"], row)
        c_path = cache_path_for(row["image_path"])
        c_data = json.loads(c_path.read_text(encoding="utf-8"))
        ocr_lines = c_data.get("lines", [])

        extracted = extract_fields(ocr_lines)
        quality_counts[extracted["ocr_quality"]] += 1

        lm = extracted["legal_metrology"]
        if lm["mrp"] is not None:
            lm_extracted["mrp"] += 1
        if lm["net_content"]:
            lm_extracted["net_content"] += 1
        if lm["mfg_date"]:
            lm_extracted["mfg_date"] += 1
        if lm["expiry_date"]:
            lm_extracted["expiry_date"] += 1

        # Build reference from answer_key.csv + PackSense fallback (via barcode in notes)
        barcode = _extract_barcode(ak.get("notes", ""))
        ps = lookup_packsense(barcode) if barcode else None

        db_sugar = float(ak["sugar_per_100g"]) if ak.get("sugar_per_100g") else None
        if db_sugar is None and ps and pd.notna(ps.get("sugars")):
            db_sugar = float(ps["sugars"])

        db_net = ak.get("net_content") or ""
        if not db_net and ps and pd.notna(ps.get("quantity_amount")):
            unit = "" if pd.isna(ps.get("quantity_unit")) else str(ps.get("quantity_unit")).strip()
            db_net = f"{ps['quantity_amount']} {unit}".strip()

        db_allergens = map_tags_to_fssai(ak.get("allergens", ""))
        if ps and pd.notna(ps.get("allergens_tags")):
            for cat in map_tags_to_fssai(str(ps["allergens_tags"])):
                if cat not in db_allergens:
                    db_allergens.append(cat)

        ref = {
            "sugar_per_100g": db_sugar,
            "net_content": db_net,
            "allergens": db_allergens,
            "mrp": ak.get("mrp") or None,
            "expiry_date": ak.get("expiry_date") or None,
        }
        val = validate_extracted(extracted, ref)
        overall_counts[val["overall_status"]] += 1
        sugar_status[val["fields"]["sugar_per_100g"]["status"]] += 1
        net_status[val["fields"]["net_content"]["status"]] += 1
        allergen_status[val["fields"]["allergens"]["status"]] += 1
        if val["critical_allergen_alert"]:
            critical_alerts += 1

        if (row["source"] == "indian_off" and len([s for s in samples if s["source"] == "indian_off"]) < 3) or (
            row["source"] == "flipkart_legal_metrology"
            and lm["mrp"] is not None
            and len([s for s in samples if s["source"] == "flipkart_legal_metrology"]) < 2
        ):
            samples.append(
                {
                    "image_path": row["image_path"],
                    "source": row["source"],
                    "extracted": extracted,
                    "validation": val,
                }
            )

    lines = [
        "# Tuning Split Validation Report (Cached OCR Only)",
        "",
        f"- **Total tuning images evaluated**: {len(rows)}",
        f"- **OCR Quality Gate**: {dict(quality_counts)}",
        f"- **Overall Validation Status**: {dict(overall_counts)}",
        f"- **Critical Allergen Alerts**: {critical_alerts}",
        "",
        "## Legal Metrology Extraction Counts (across 50 tuning images)",
        f"- `mrp` extracted: {lm_extracted['mrp']}",
        f"- `net_content` extracted: {lm_extracted['net_content']}",
        f"- `mfg_date` extracted: {lm_extracted['mfg_date']}",
        f"- `expiry_date` extracted: {lm_extracted['expiry_date']}",
        "",
        "## Field Validation Breakdown",
        f"- `sugar_per_100g`: {dict(sugar_status)}",
        f"- `net_content`: {dict(net_status)}",
        f"- `allergens`: {dict(allergen_status)}",
        "",
    ]
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")

    print("\n".join(lines))
    print("=== SAMPLE STRUCTURED VALIDATION OUTPUTS ===")
    for i, s in enumerate(samples, 1):
        print(f"\n--- Sample {i}: {s['image_path']} ({s['source']}) ---")
        print(json.dumps({"extracted": s["extracted"], "validation": s["validation"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
