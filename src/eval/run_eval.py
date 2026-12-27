"""One-command evaluation script for Smart Label (--split tuning | test).

Uses data/ocr_cache/ and data/llm_cache/ so repeated runs make zero extra API calls.
Defaults to --split tuning. Do NOT run --split test until final blind evaluation.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app import config
from backend.app.services.allergen_engine import map_tags_to_fssai
from backend.app.services.extractor import extract_fields
from backend.app.services.router import route_and_extract
from backend.app.services.validator import SUGAR_TOLERANCE_G, _norm_qty, validate_extracted

ANSWER_KEY_CSV = ROOT / "data" / "answer_key.csv"
OCR_CACHE_DIR = ROOT / "data" / "ocr_cache"
REPORTS_DIR = ROOT / "reports"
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
    return OCR_CACHE_DIR / f"{stem}_{digest}.json"


def load_or_run_ocr(image_path: str) -> list[dict]:
    c_path = cache_path_for(image_path)
    if c_path.exists():
        return json.loads(c_path.read_text(encoding="utf-8")).get("lines", [])
    from backend.app.services.ocr import run_ocr

    OCR_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    lines = run_ocr(str(ROOT / image_path))
    elapsed = round(time.perf_counter() - t0, 4)
    c_path.write_text(
        json.dumps({"image_path": image_path, "elapsed_sec": elapsed, "lines": lines}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return lines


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


def evaluate_split(split_name: str, provider: str) -> str:
    split_csv = ROOT / "data" / "splits" / f"{split_name}.csv"
    if not split_csv.exists():
        raise FileNotFoundError(f"Split file not found: {split_csv}")

    with split_csv.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    ak_by_path: dict[str, dict[str, str]] = {}
    with ANSWER_KEY_CSV.open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            ak_by_path[r["image_path"]] = r

    rules_stats = {fld: {"labeled": 0, "extracted": 0, "correct": 0} for fld in FIELDS}
    router_stats = {fld: {"labeled": 0, "extracted": 0, "correct": 0} for fld in FIELDS}
    tot_rules = {fld: 0 for fld in FIELDS}
    tot_router = {fld: 0 for fld in FIELDS}
    route_counts: Counter[str] = Counter()
    provenance = {fld: Counter() for fld in ROUTER_FIELDS}
    alerts = 0

    for row in rows:
        img_rel = row["image_path"]
        ak = ak_by_path.get(img_rel, row)
        ocr_lines = load_or_run_ocr(img_rel)

        ext_rules = extract_fields(ocr_lines)
        routed = route_and_extract(
            ocr_lines,
            image_path=str(ROOT / img_rel),
            provider=provider,
            fallback_provider="gemini" if provider == "groq" else None,
        )
        ext_router = routed["extracted"]
        route_counts[routed["route"]] += 1
        for rf in ROUTER_FIELDS:
            provenance[rf][routed["field_sources"][rf]] += 1

        ref = {"allergens": map_tags_to_fssai(ak.get("allergens", ""))}
        if validate_extracted(ext_router, ref)["critical_allergen_alert"]:
            alerts += 1

        for stats_d, tot_d, emap in (
            (rules_stats, tot_rules, _extract_map(ext_rules)),
            (router_stats, tot_router, _extract_map(ext_router)),
        ):
            for fld in FIELDS:
                gt_raw = (ak.get(fld) or "").strip()
                has_gt = bool(map_tags_to_fssai(gt_raw)) if fld == "allergens" else bool(gt_raw)
                eval_val = emap[fld]
                has_ext = eval_val is not None and eval_val != "" and eval_val != []
                if has_ext:
                    tot_d[fld] += 1
                if has_gt:
                    stats_d[fld]["labeled"] += 1
                    if has_ext:
                        stats_d[fld]["extracted"] += 1
                    if _is_match(fld, eval_val, gt_raw):
                        stats_d[fld]["correct"] += 1

    lines = [
        f"# Smart Label Evaluation Report (`{split_name}` split)",
        "",
        f"- **Images evaluated**: {len(rows)}",
        f"- **Primary provider**: `{provider}` (fallback: `{'gemini' if provider == 'groq' else 'none'}`)",
        f"- **Route breakdown**: {dict(route_counts)}",
        f"- **Critical Allergen Alerts**: {alerts}",
        "",
        "| Field | Labeled (GT) | Rules-Only Accuracy | Rules+Router Accuracy | Extracted (Rules / Router) |",
        "| :--- | ---: | ---: | ---: | :--- |",
    ]
    for fld in FIELDS:
        rs, ms = rules_stats[fld], router_stats[fld]
        r_acc = f"{(rs['correct'] / rs['labeled']) * 100:.1f}% ({rs['correct']}/{rs['labeled']})" if rs["labeled"] else "N/A"
        m_acc = f"{(ms['correct'] / ms['labeled']) * 100:.1f}% ({ms['correct']}/{ms['labeled']})" if ms["labeled"] else "N/A"
        lines.append(f"| `{fld}` | {rs['labeled']} | {r_acc} | {m_acc} | {tot_rules[fld]} / {tot_router[fld]} |")

    lines.extend(["", "## Field Provenance", "| Field | `rules` | `model` | `retake` |", "| :--- | ---: | ---: | ---: |"])
    for rf in ROUTER_FIELDS:
        c = provenance[rf]
        lines.append(f"| `{rf}` | {c['rules']} | {c['model']} | {c['retake']} |")

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = REPORTS_DIR / f"eval_{split_name}_report.md"
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return "\n".join(lines) + f"\n\nSaved to {out_path}"


def main() -> None:
    require_answer_key()
    parser = argparse.ArgumentParser(description="Run Smart Label evaluation on tuning or test split.")
    parser.add_argument("--split", choices=["tuning", "test"], default="tuning")
    parser.add_argument("--provider", choices=["none", "groq", "gemini"], default=config.LLM_PROVIDER or "none")
    args = parser.parse_args()
    print(evaluate_split(args.split, args.provider))


if __name__ == "__main__":
    main()
