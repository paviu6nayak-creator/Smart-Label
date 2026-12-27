"""Evaluate rules-only vs rules+gemini vs rules+groq on cached tuning OCR against data/answer_key.csv.

Work on data/splits/tuning.csv ONLY. Never touches data/splits/test.csv.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.services.allergen_engine import map_tags_to_fssai
from backend.app.services.extractor import extract_fields
from backend.app.services.router import route_and_extract
from backend.app.services.validator import SUGAR_TOLERANCE_G, _norm_qty, validate_extracted

TUNING_CSV = ROOT / "data" / "splits" / "tuning.csv"
ANSWER_KEY_CSV = ROOT / "data" / "answer_key.csv"
CACHE_DIR = ROOT / "data" / "ocr_cache"
ACCURACY_REPORT_PATH = ROOT / "reports" / "tuning_accuracy.md"
COMPARISON_REPORT_PATH = ROOT / "reports" / "router_comparison.md"

FIELDS = ("mrp", "expiry_date", "mfg_date", "net_content", "sugar_per_100g", "allergens")
ROUTER_FIELDS = ("mrp", "expiry_date", "net_content", "sugar_per_100g")


def require_answer_key() -> None:
    if not ANSWER_KEY_CSV.is_file():
        raise SystemExit(
            f"Missing {ANSWER_KEY_CSV}. It holds the hand-checked correct values for each split image "
            "(columns: image_path, mrp, expiry_date, mfg_date, net_content, sugar_per_100g, allergens)."
        )


def cache_path_for(image_path: str) -> Path:
    digest = hashlib.md5(image_path.encode("utf-8")).hexdigest()[:12]
    stem = Path(image_path).stem
    return CACHE_DIR / f"{stem}_{digest}.json"


def _is_match(field: str, ext_val: object, gt_val: str) -> bool:
    if field == "mrp":
        return ext_val is not None and abs(float(ext_val) - float(gt_val)) <= 0.5
    if field in {"expiry_date", "mfg_date"}:
        return bool(ext_val) and str(ext_val).strip() == gt_val.strip()
    if field == "net_content":
        if not ext_val:
            return False
        n1, n2 = _norm_qty(str(ext_val)), _norm_qty(gt_val)
        return bool(n1 and n2 and n1[1] == n2[1] and abs(n1[0] - n2[0]) <= 1.0)
    if field == "sugar_per_100g":
        return ext_val is not None and abs(float(ext_val) - float(gt_val)) <= SUGAR_TOLERANCE_G
    if field == "allergens":
        gt_set = set(map_tags_to_fssai(gt_val))
        ext_set = set(ext_val) if isinstance(ext_val, (list, set)) else set()
        return bool(gt_set) and ext_set == gt_set
    return False


def _extract_map(ext: dict) -> dict[str, object]:
    lm = ext["legal_metrology"]
    nut = ext["nutrition_per_100g"]
    alg = ext["allergens"]
    ocr_allergens = sorted(
        set(alg["declared_allergens"]) | set(alg["trace_allergens"]) | set(alg["inferred_from_ingredients"])
    )
    return {
        "mrp": lm["mrp"],
        "expiry_date": lm["expiry_date"],
        "mfg_date": lm["mfg_date"],
        "net_content": lm["net_content"],
        "sugar_per_100g": nut["sugars_g"],
        "allergens": ocr_allergens,
    }


def run_mode(
    mode: str,
    tuning_rows: list[dict[str, str]],
    ak_by_path: dict[str, dict[str, str]],
    ocr_by_path: dict[str, list[dict]],
    delay_sec: float = 0.0,
) -> dict:
    stats = {fld: {"labeled": 0, "extracted": 0, "correct": 0} for fld in FIELDS}
    total_extracted = {fld: 0 for fld in FIELDS}
    route_counts: Counter[str] = Counter()
    source_counts = {fld: Counter() for fld in ROUTER_FIELDS}
    invalid_json_count = 0
    error_count = 0
    latencies: list[float] = []
    rejected_cases: list[dict[str, object]] = []
    alerts: list[dict[str, object]] = []

    for idx, row in enumerate(tuning_rows, 1):
        img_rel = row["image_path"]
        ak = ak_by_path.get(img_rel, row)
        ocr_lines = ocr_by_path[img_rel]

        if mode == "rules_only":
            ext = extract_fields(ocr_lines)
            route_name = "retake" if ext["ocr_quality"] == "low_confidence_retake" else "rules"
            route_counts[route_name] += 1
            for rf in ROUTER_FIELDS:
                source_counts[rf][route_name] += 1
        else:
            routed = route_and_extract(
                ocr_lines,
                image_path=str(ROOT / img_rel),
                provider=mode,
                fallback_provider=None,
            )
            ext = routed["extracted"]
            route_counts[routed["route"]] += 1
            for rf in ROUTER_FIELDS:
                source_counts[rf][routed["field_sources"][rf]] += 1
            fb_status = routed.get("fallback_status", "")
            if fb_status == "invalid_json":
                invalid_json_count += 1
            elif fb_status == "error":
                error_count += 1
            if routed.get("latency_sec", 0.0) > 0:
                latencies.append(float(routed["latency_sec"]))
            if routed.get("rejected_fields"):
                rejected_cases.append(
                    {
                        "image_path": img_rel,
                        "provider": mode,
                        "rejected": routed["rejected_fields"],
                    }
                )
            if not routed.get("fallback_cached", False) and fb_status in {"ok", "error", "invalid_json"} and delay_sec > 0:
                time.sleep(delay_sec)
                print(f"[{mode} {idx}/{len(tuning_rows)}] status={fb_status} latency={routed.get('latency_sec')}s", flush=True)

        e_map = _extract_map(ext)
        for fld in FIELDS:
            gt_raw = (ak.get(fld) or "").strip()
            has_gt = bool(map_tags_to_fssai(gt_raw)) if fld == "allergens" else bool(gt_raw)
            e_val = e_map[fld]
            has_ext = e_val is not None and e_val != "" and e_val != []
            if has_ext:
                total_extracted[fld] += 1
            if has_gt:
                stats[fld]["labeled"] += 1
                if has_ext:
                    stats[fld]["extracted"] += 1
                if _is_match(fld, e_val, gt_raw):
                    stats[fld]["correct"] += 1

        if mode == "rules_only":
            ref = {"allergens": map_tags_to_fssai(ak.get("allergens", ""))}
            val = validate_extracted(ext, ref)
            if val["critical_allergen_alert"]:
                alerts.append({"image_path": img_rel, "alerts": val["allergen_alerts"]})

    avg_lat = round(sum(latencies) / len(latencies), 3) if latencies else 0.0
    model_fields_used = sum(source_counts[rf]["model"] for rf in ROUTER_FIELDS)
    return {
        "mode": mode,
        "stats": stats,
        "total_extracted": total_extracted,
        "route_counts": dict(route_counts),
        "source_counts": {k: dict(v) for k, v in source_counts.items()},
        "model_fields_used": model_fields_used,
        "invalid_json_count": invalid_json_count,
        "error_count": error_count,
        "avg_latency_sec": avg_lat,
        "rejected_cases": rejected_cases,
        "alerts": alerts,
    }


def main() -> None:
    require_answer_key()
    with TUNING_CSV.open("r", encoding="utf-8", newline="") as f:
        tuning_rows = list(csv.DictReader(f))

    ak_by_path: dict[str, dict[str, str]] = {}
    with ANSWER_KEY_CSV.open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            ak_by_path[r["image_path"]] = r

    ocr_by_path: dict[str, list[dict]] = {}
    for row in tuning_rows:
        p = row["image_path"]
        ocr_by_path[p] = json.loads(cache_path_for(p).read_text(encoding="utf-8")).get("lines", [])

    res_rules = run_mode("rules_only", tuning_rows, ak_by_path, ocr_by_path)
    res_groq = run_mode("groq", tuning_rows, ak_by_path, ocr_by_path, delay_sec=2.1)
    res_gemini = run_mode("gemini", tuning_rows, ak_by_path, ocr_by_path, delay_sec=4.2)

    # Save reports/tuning_accuracy.md
    acc_lines = [
        "# Tuning Split Accuracy Report (Cached OCR vs `answer_key.csv`)",
        "",
        f"- **Tuning images evaluated**: {len(tuning_rows)}",
        f"- **Critical Allergen Alerts**: {len(res_rules['alerts'])}",
        "",
        "| Field | Labeled Count (GT) | Extracted Count (on Labeled) | Correct Count | Accuracy (Correct / Labeled) | Total Extracted (All 50) |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for fld in FIELDS:
        s = res_rules["stats"][fld]
        acc = f"{(s['correct'] / s['labeled']) * 100:.1f}%" if s["labeled"] > 0 else "N/A (0 labeled)"
        acc_lines.append(
            f"| `{fld}` | {s['labeled']} | {s['extracted']} | {s['correct']} | {acc} | {res_rules['total_extracted'][fld]} |"
        )
    ACCURACY_REPORT_PATH.write_text("\n".join(acc_lines), encoding="utf-8")

    # Save reports/router_comparison.md
    cmp_lines = [
        "# Auto-Router Comparison: Rules Only vs Rules + Gemini vs Rules + Groq (Tuning Split)",
        "",
        f"- **Tuning images evaluated**: {len(tuning_rows)}",
        "",
        "## Run Summary",
        "| Mode | Route Breakdown | Fields Filled by Model | Invalid JSON | API Errors | Avg Model Latency (s) | Rejected Values |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for res in (res_rules, res_gemini, res_groq):
        cmp_lines.append(
            f"| `{res['mode']}` | `{res['route_counts']}` | {res['model_fields_used']} | {res['invalid_json_count']} | {res['error_count']} | {res['avg_latency_sec']} | {len(res['rejected_cases'])} |"
        )

    cmp_lines.extend(
        [
            "",
            "## Per-Field Accuracy & Extraction Comparison",
            "| Field | Labeled (GT) | Rules Only | Rules + Gemini | Rules + Groq | Extracted (Rules / Gemini / Groq) |",
            "| :--- | ---: | ---: | ---: | ---: | :--- |",
        ]
    )
    for fld in FIELDS:
        lbl = res_rules["stats"][fld]["labeled"]

        def _fmt(r: dict) -> str:
            s = r["stats"][fld]
            return f"{(s['correct'] / s['labeled']) * 100:.1f}% ({s['correct']}/{s['labeled']})" if s["labeled"] > 0 else "N/A"

        ext_trio = f"{res_rules['total_extracted'][fld]} / {res_gemini['total_extracted'][fld]} / {res_groq['total_extracted'][fld]}"
        cmp_lines.append(
            f"| `{fld}` | {lbl} | {_fmt(res_rules)} | {_fmt(res_gemini)} | {_fmt(res_groq)} | {ext_trio} |"
        )

    all_rejected = res_gemini["rejected_cases"] + res_groq["rejected_cases"]
    cmp_lines.extend(["", "## Model Values Rejected by Validator"])
    if not all_rejected:
        cmp_lines.append("- None")
    else:
        for rc in all_rejected:
            cmp_lines.append(f"- `{rc['provider']}` | `{rc['image_path']}`: `{rc['rejected']}`")

    COMPARISON_REPORT_PATH.write_text("\n".join(cmp_lines), encoding="utf-8")
    print("\n".join(cmp_lines))


if __name__ == "__main__":
    main()
