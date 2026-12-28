"""Auto-router deciding per scan between retake, rules-only, and LLM fallback."""

from __future__ import annotations

import copy
from typing import Any

from backend.app.services.extractor import extract_fields
from backend.app.services.llm_fallback import TARGET_FIELDS, call_llm_fallback


def is_mostly_non_english(ocr_lines: list[dict[str, Any]]) -> bool:
    """Return True if alphabetic OCR characters are predominantly non-ASCII or heavy gibberish."""
    alpha_chars = [ch for item in ocr_lines for ch in str(item.get("text") or "") if ch.isalpha()]
    if len(alpha_chars) < 10:
        return False
    ascii_alpha = sum(1 for ch in alpha_chars if ord(ch) < 128)
    if (ascii_alpha / len(alpha_chars)) < 0.75:
        return True
    words = [w for item in ocr_lines for w in str(item.get("text") or "").split() if len(w) >= 3]
    if len(words) >= 6:
        gibberish = sum(1 for w in words if not any(c in "aeiouAEIOU" for c in w) and any(c.isalpha() for c in w))
        if (gibberish / len(words)) > 0.45:
            return True
    return False


def route_and_extract(
    ocr_lines: list[dict[str, Any]],
    image_path: str | None = None,
    provider: str | None = None,
    api_key: str | None = None,
    fallback_provider: str | None = "gemini",
) -> dict[str, Any]:
    """Route a scan to 'retake', 'rules', or 'rules+model' and record per-field provenance."""
    extracted = extract_fields(ocr_lines)

    # 1. Quality gate: low confidence -> retake (no guessing, no model call)
    if extracted.get("ocr_quality") == "low_confidence_retake":
        return {
            "route": "retake",
            "extracted": extracted,
            "field_sources": {f: "retake" for f in TARGET_FIELDS},
            "fallback_status": "skipped_retake",
        }

    lm = extracted["legal_metrology"]
    nut = extracted["nutrition_per_100g"]
    diag = extracted.get("nutrition_diagnostics", {})

    missing_or_ambiguous: list[str] = []
    if lm["mrp"] is None:
        missing_or_ambiguous.append("mrp")
    if not lm["expiry_date"]:
        missing_or_ambiguous.append("expiry_date")
    if not lm["net_content"]:
        missing_or_ambiguous.append("net_content")
    if nut["sugars_g"] is None or diag.get("sugars_g", {}).get("status") == "uncertain":
        missing_or_ambiguous.append("sugar_per_100g")

    non_english = is_mostly_non_english(ocr_lines)

    # 2. All required fields present & English -> rules only
    if not missing_or_ambiguous and not non_english:
        return {
            "route": "rules",
            "extracted": extracted,
            "field_sources": {f: "rules" for f in TARGET_FIELDS},
            "fallback_status": "not_needed",
        }

    # 3. Missing/ambiguous fields or non-English -> call fallback for those fields only
    target_req = list(TARGET_FIELDS) if non_english else missing_or_ambiguous
    fb = call_llm_fallback(
        ocr_lines=ocr_lines,
        missing_fields=target_req,
        image_path=image_path,
        provider=provider,
        api_key=api_key,
        fallback_provider=fallback_provider,
    )

    merged = copy.deepcopy(extracted)
    field_sources = {f: ("rules" if f not in missing_or_ambiguous else "rules") for f in TARGET_FIELDS}
    model_fields = fb.get("fields") or {}

    used_model = False
    for f in target_req:
        val = model_fields.get(f)
        if not val:
            continue
        if f == "mrp" and merged["legal_metrology"]["mrp"] is None:
            merged["legal_metrology"]["mrp"] = float(val)
            field_sources["mrp"] = "model"
            used_model = True
        elif f == "expiry_date" and not merged["legal_metrology"]["expiry_date"]:
            merged["legal_metrology"]["expiry_date"] = val
            field_sources["expiry_date"] = "model"
            used_model = True
        elif f == "net_content" and not merged["legal_metrology"]["net_content"]:
            merged["legal_metrology"]["net_content"] = val
            field_sources["net_content"] = "model"
            used_model = True
        elif f == "sugar_per_100g" and merged["nutrition_per_100g"]["sugars_g"] is None:
            merged["nutrition_per_100g"]["sugars_g"] = float(val)
            merged["nutrition_diagnostics"]["sugars_g"] = {
                "value": float(val),
                "raw": val,
                "status": "model_fallback",
            }
            field_sources["sugar_per_100g"] = "model"
            used_model = True

    return {
        "route": "rules+model" if used_model else "rules",
        "extracted": merged,
        "field_sources": field_sources,
        "fallback_status": fb.get("status", "unknown"),
        "fallback_cached": bool(fb.get("cached", False)),
        "provider_used": fb.get("provider_used", "none"),
        "rejected_fields": fb.get("rejected", {}),
        "latency_sec": fb.get("latency_sec", 0.0),
    }
