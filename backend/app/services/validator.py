"""Cross-verification validator comparing OCR-extracted fields against Reference DB / Ground Truth."""

from __future__ import annotations

import calendar
import logging
import re
from datetime import date
from typing import Any

import pandas as pd

from backend.app.config import DATA_DIR
from backend.app.services.allergen_engine import map_tags_to_fssai, map_text_to_fssai
from backend.app.services.off_client import fetch_product_by_barcode

logger = logging.getLogger(__name__)

_PACKSENSE_INDEX: dict[str, dict[str, Any]] | None = None
SUGAR_TOLERANCE_G = 1.0


def _load_packsense_index() -> dict[str, dict[str, Any]]:
    global _PACKSENSE_INDEX
    if _PACKSENSE_INDEX is not None:
        return _PACKSENSE_INDEX

    csv_path = DATA_DIR / "packsense_india_usable.csv"
    if not csv_path.exists():
        logger.warning("PackSense file not found at %s; using Open Food Facts only", csv_path)
        _PACKSENSE_INDEX = {}
        return _PACKSENSE_INDEX

    df = pd.read_csv(csv_path, dtype={"code": str}, low_memory=False)
    index: dict[str, dict[str, Any]] = {}
    for _, row in df.iterrows():
        code = str(row.get("code") or "").strip()
        if code:
            index[code] = row.to_dict()
    _PACKSENSE_INDEX = index
    return _PACKSENSE_INDEX


def normalize_barcode(barcode: str | None) -> str:
    """Normalize barcode string by stripping whitespace/hyphens while preserving leading zeros."""
    return re.sub(r"[\s\-]+", "", str(barcode or "")).strip()


def lookup_packsense(barcode: str | None) -> dict[str, Any] | None:
    """Lookup a product in data/packsense_india_usable.csv by string barcode."""
    code = normalize_barcode(barcode)
    if not code:
        return None
    idx = _load_packsense_index()
    if code in idx:
        return idx[code]
    # Try 13-digit zero-padded or stripped leading-zero fallback if needed
    padded = code.zfill(13)
    if padded in idx:
        return idx[padded]
    stripped = code.lstrip("0")
    return idx.get(stripped)


def packsense_product(row: dict[str, Any]) -> dict[str, Any]:
    """Turn a raw PackSense row into the same shape as an Open Food Facts product."""

    def text(key: str) -> str:
        value = row.get(key)
        return "" if value is None or pd.isna(value) else str(value).strip()

    def number(key: str) -> float | None:
        try:
            return float(text(key))
        except ValueError:
            return None

    amount = text("quantity_amount").removesuffix(".0")
    prepared = text("nutrition_preparation") == "prepared"
    columns = {
        "sugars_g": "sugars",
        "carbohydrates_g": "carbohydrates",
        "fat_g": "fat",
        "protein_g": "proteins",
        "sodium_g": "sodium",
        "energy_kcal": "energy_kcal",
    }
    tags = [t.split(":")[-1].replace("-", " ") for t in re.split(r"[|,;]+", text("allergens_tags")) if t]
    return {
        "product_name": text("product_name"),
        "brands": text("brands"),
        "quantity": f"{amount} {text('quantity_unit')}".strip() if amount else "",
        "ingredients_text": "",
        "allergens": tags,
        "nutrition_per_100g": {k: None if prepared else number(v) for k, v in columns.items()},
    }


def build_reference_from_barcode(barcode: str | None) -> dict[str, Any]:
    """Build unified reference dictionary from PackSense CSV + Open Food Facts API."""
    code = normalize_barcode(barcode)
    if not code:
        return {}
    ps = lookup_packsense(code)
    off = fetch_product_by_barcode(code)

    ref: dict[str, Any] = {"barcode": code, "sources": []}
    if ps:
        ref["sources"].append("packsense")
    if off.get("status") == "found":
        ref["sources"].append("openfoodfacts")

    # Sugar per 100g: prefer OFF if present, else PackSense (if per 100g/100ml)
    off_sugar = off.get("nutrition_per_100g", {}).get("sugars_g") if off.get("status") == "found" else None
    ps_sugar = None
    if ps and pd.notna(ps.get("sugars")):
        try:
            ps_sugar = float(ps["sugars"])
        except (TypeError, ValueError):
            ps_sugar = None
    ref["sugar_per_100g"] = off_sugar if off_sugar is not None else ps_sugar

    # Net content
    off_qty = off.get("quantity", "") if off.get("status") == "found" else ""
    ps_qty = ""
    if ps and pd.notna(ps.get("quantity_amount")):
        unit = "" if pd.isna(ps.get("quantity_unit")) else str(ps.get("quantity_unit")).strip()
        ps_qty = f"{ps['quantity_amount']} {unit}".strip()
    ref["net_content"] = off_qty or ps_qty

    # Allergens (normalized strictly to the 8 FSSAI categories)
    allergens_set: list[str] = []
    if off.get("status") == "found":
        for cat in map_tags_to_fssai(off.get("allergens", [])) + map_text_to_fssai(off.get("ingredients_text", "")):
            if cat not in allergens_set:
                allergens_set.append(cat)
    if ps and pd.notna(ps.get("allergens_tags")):
        for cat in map_tags_to_fssai(str(ps.get("allergens_tags"))):
            if cat not in allergens_set:
                allergens_set.append(cat)
    ref["allergens"] = allergens_set
    ref["product_name"] = (off.get("product_name") if off.get("status") == "found" else "") or (
        "" if not ps or pd.isna(ps.get("product_name")) else str(ps.get("product_name"))
    )
    return ref


def _norm_qty(q: str) -> tuple[float, str] | None:
    if not q:
        return None
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*(kg|gm|g|ml|ltr|l)\b", q.lower())
    if not m:
        return None
    val = float(m.group(1))
    unit = {"gm": "g", "ltr": "l"}.get(m.group(2), m.group(2))
    if unit == "kg":
        val, unit = val * 1000.0, "g"
    elif unit == "l":
        val, unit = val * 1000.0, "ml"
    return val, unit


def _is_expired(expiry: str, month_only: bool, today: date) -> bool:
    try:
        day = date.fromisoformat(expiry)
    except ValueError:
        return False
    if month_only:
        day = day.replace(day=calendar.monthrange(day.year, day.month)[1])
    return day < today


def validate_extracted(extracted: dict[str, Any], reference: dict[str, Any]) -> dict[str, Any]:
    """Compare OCR-extracted fields against reference data and flag discrepancies & allergen alerts."""
    if extracted.get("ocr_quality") == "low_confidence_retake":
        return {
            "overall_status": "LOW_CONFIDENCE_RETAKE",
            "critical_allergen_alert": False,
            "allergen_alerts": [],
            "allergen_warnings": [],
            "fields": {
                k: {"status": "LOW_CONFIDENCE_RETAKE", "ocr_value": None, "db_value": reference.get(k)}
                for k in ("sugar_per_100g", "net_content", "allergens", "mrp", "expiry_date")
            },
        }

    lm = extracted.get("legal_metrology", {})
    nut = extracted.get("nutrition_per_100g", {})
    alg = extracted.get("allergens", {})

    fields_report: dict[str, dict[str, Any]] = {}

    # 1. Sugar per 100g
    ocr_sugar = nut.get("sugars_g")
    db_sugar = reference.get("sugar_per_100g")
    if db_sugar is not None and db_sugar != "":
        db_sugar = float(db_sugar)
    else:
        db_sugar = None

    if ocr_sugar is None and db_sugar is None:
        sugar_status = "MISSING_IN_DB"
    elif ocr_sugar is None:
        sugar_status = "MISSING_ON_LABEL"
    elif db_sugar is None:
        sugar_status = "MISSING_IN_DB"
    elif abs(float(ocr_sugar) - db_sugar) <= SUGAR_TOLERANCE_G:
        sugar_status = "MATCH"
    else:
        sugar_status = "MISMATCH"
    fields_report["sugar_per_100g"] = {"status": sugar_status, "ocr_value": ocr_sugar, "db_value": db_sugar}

    # 2. Net content
    ocr_net = lm.get("net_content") or ""
    db_net = reference.get("net_content") or ""
    if not ocr_net and not db_net:
        net_status = "MISSING_IN_DB"
    elif not ocr_net:
        net_status = "MISSING_ON_LABEL"
    elif not db_net:
        net_status = "MISSING_IN_DB"
    else:
        n1, n2 = _norm_qty(ocr_net), _norm_qty(db_net)
        if n1 and n2 and n1[1] == n2[1] and abs(n1[0] - n2[0]) <= 1.0:
            net_status = "MATCH"
        else:
            net_status = "MISMATCH"
    fields_report["net_content"] = {"status": net_status, "ocr_value": ocr_net or None, "db_value": db_net or None}

    # 3. Allergens + CRITICAL ALLERGEN ALERT
    ocr_declared = set(alg.get("declared_allergens") or [])
    ocr_inferred = set(alg.get("inferred_from_ingredients") or [])
    ocr_all = ocr_declared | ocr_inferred
    db_allergens = set(reference.get("allergens") or [])

    allergen_alerts: list[str] = []
    ocr_traces = set(alg.get("trace_allergens") or [])
    allergen_warnings: list[str] = []
    trace_only = sorted((db_allergens & ocr_traces) - ocr_all)
    if trace_only:
        allergen_warnings.append(
            f"Reference DB lists {trace_only}, but the label mentions them only as 'may contain'."
        )
    can_compare = extracted.get("has_ingredients_section", True) or bool(ocr_declared)
    if not can_compare:
        allergen_warnings.append(
            "No ingredient list or allergen statement was readable, so allergens were not compared. "
            "Add a photo of that side of the pack."
        )

    if can_compare:
        missing_from_ocr_decl = sorted(db_allergens - ocr_all - ocr_traces)
        if missing_from_ocr_decl:
            allergen_alerts.append(
                f"CRITICAL ALLERGEN ALERT: Reference DB lists {missing_from_ocr_decl} not found in OCR label."
            )
        missing_from_declared_but_in_ing = sorted(ocr_inferred - ocr_declared)
        if missing_from_declared_but_in_ing:
            allergen_alerts.append(
                f"CRITICAL ALLERGEN ALERT: Ingredients indicate {missing_from_declared_but_in_ing} missing from OCR Contains declaration."
            )
        extra_in_ocr = sorted(ocr_declared - db_allergens) if db_allergens else []
        if extra_in_ocr:
            allergen_alerts.append(
                f"CRITICAL ALLERGEN ALERT: OCR declares {extra_in_ocr} missing from Reference DB."
            )

    if not can_compare:
        alg_status = "NOT_ON_THIS_IMAGE"
    elif trace_only:
        alg_status = "MISMATCH"
    elif not ocr_all and not db_allergens:
        alg_status = "MISSING_IN_DB"
    elif not ocr_all and db_allergens:
        alg_status = "MISSING_ON_LABEL"
    elif not db_allergens:
        alg_status = "MISSING_IN_DB"
    elif ocr_all == db_allergens:
        alg_status = "MATCH"
    else:
        alg_status = "MISMATCH"
    fields_report["allergens"] = {"status": alg_status, "ocr_value": sorted(ocr_all), "db_value": sorted(db_allergens)}

    # 4. MRP and 5. Expiry date are printed per batch, so no product database holds them.
    mrp = lm.get("mrp")
    fields_report["mrp"] = {
        "status": "NOT_FOUND" if mrp is None else "READ_FROM_LABEL",
        "ocr_value": mrp,
        "db_value": None,
    }
    expiry = lm.get("expiry_date") or None
    if expiry is None:
        expiry_status = "NOT_FOUND"
    elif _is_expired(expiry, lm.get("expiry_month_only", False), date.today()):
        expiry_status = "EXPIRED"
    else:
        expiry_status = "NOT_EXPIRED"
    fields_report["expiry_date"] = {"status": expiry_status, "ocr_value": expiry, "db_value": None}

    statuses = [v["status"] for v in fields_report.values()]
    if allergen_alerts or "MISMATCH" in statuses or "EXPIRED" in statuses:
        overall = "FAIL_OR_ALERT"
    elif "MATCH" in statuses and can_compare:
        overall = "PASS"
    else:
        overall = "INCOMPLETE"

    return {
        "overall_status": overall,
        "critical_allergen_alert": bool(allergen_alerts),
        "allergen_alerts": allergen_alerts,
        "allergen_warnings": allergen_warnings,
        "fields": fields_report,
    }
