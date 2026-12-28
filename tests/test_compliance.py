"""Tests for FSSAI and Legal Metrology declaration checks."""

import cv2
import numpy as np
import pytest

from backend.app.services.compliance import check_compliance, detect_food_symbol
from backend.app.services.extractor import extract_fields
from backend.app.services.report_generator import build_verification_pdf

FULL_LABEL = [
    "Choco Biscuits",
    "Ingredients: Wheat flour (60%), sugar, milk solids, emulsifier (INS 322), natural vanilla flavouring",
    "Contains: Wheat, Milk, Soy",
    "Nutrition per 100 g",
    "Energy 480 kcal", "Protein 7 g", "Carbohydrates 68 g", "Total Sugars 22 g", "Added Sugars 18 g",
    "Total Fat 20 g", "Saturated Fat 9 g", "Trans Fat 0 g", "Sodium 310 mg",
    "FSSAI Lic. No. 10012345000123",
    "Manufactured by: ABC Foods, Plot 4, Peenya, Bengaluru 560058",
    "Mfg Date: 12/2026", "Use By: 06/2027", "Batch No: B1234",
    "Store in a cool dry place",
    "MRP Rs. 40.00 (inclusive of all taxes)", "Unit Sale Price Rs. 0.40 per g", "Net Weight: 100 g",
    "Consumer care: ABC Foods, Bengaluru 560058, 1800 123 4567 care@abcfoods.in",
]


def _check(texts, reference=None):
    lines = [
        {"text": t, "confidence": 0.95, "box": [[0, i * 40], [900, i * 40], [900, i * 40 + 20], [0, i * 40 + 20]]}
        for i, t in enumerate(texts)
    ]
    return check_compliance(lines, extract_fields(lines), reference)


def test_complete_label_passes_every_required_text_check():
    result = _check(FULL_LABEL, {"product_name": "Choco Biscuits"})
    failed = [
        name
        for section in ("fssai", "legal_metrology")
        for name, check in result[section].items()
        if check["applicable"] is True and not check["present"] and name != "veg_nonveg_symbol"
    ]
    assert failed == []


def test_bare_label_reports_false():
    result = _check(["Some tasty snack", "Enjoy every single bite today"])
    assert not any(c["present"] for s in ("fssai", "legal_metrology") for c in result[s].values())


@pytest.mark.parametrize(
    "text,section,name",
    [
        ("Best before 6 months", "fssai", "expiry_or_use_by_date"),
        ("Mfd by: ABC Foods", "fssai", "manufacture_date"),
        ("May contain milk", "fssai", "allergen_contains_statement"),
        ("Consumer care: 1800 123 4567", "legal_metrology", "consumer_care_details"),
        ("Energy per 100 g 480 kcal", "legal_metrology", "unit_sale_price"),
        ("Emulsifier INS 322 added", "fssai", "additive_and_flavour_declaration"),
    ],
)
def test_incomplete_declarations_are_false(text, section, name):
    assert _check([text, "Some other label words here"])[section][name]["present"] is False


@pytest.mark.parametrize("kind,color", [("vegetarian", (0, 140, 0)), ("non_vegetarian", (30, 60, 130))])
def test_food_symbol_detection(tmp_path, kind, color):
    image = np.full((200, 200, 3), 255, np.uint8)
    cv2.rectangle(image, (50, 50), (150, 150), color, 8)
    cv2.circle(image, (100, 100), 28, color, -1)
    path = str(tmp_path / "symbol.png")
    cv2.imwrite(path, image)
    assert detect_food_symbol(path) == kind


def test_plain_green_block_is_not_a_symbol(tmp_path):
    image = np.full((200, 200, 3), 255, np.uint8)
    cv2.rectangle(image, (50, 50), (150, 150), (0, 140, 0), -1)
    path = str(tmp_path / "block.png")
    cv2.imwrite(path, image)
    assert detect_food_symbol(path) is None


def test_pdf_includes_compliance_and_handles_retake():
    plain = build_verification_pdf({})
    full = build_verification_pdf({"compliance": _check(FULL_LABEL)})
    assert full.startswith(b"%PDF") and len(full) > len(plain) + 1000
    retake = check_compliance([], extract_fields([]))
    assert retake["assessed"] is False
    assert build_verification_pdf({"compliance": retake}).startswith(b"%PDF")


@pytest.mark.parametrize(
    "text,section,name,present",
    [
        ("MRP: see crimp 40", "legal_metrology", "mrp", False),
        ("MRPRs.40.00", "legal_metrology", "mrp", True),
        ("Storeinacooldryplace", "fssai", "storage_or_usage_instructions", True),
        ("INS 322, sweetener (INS 955)", "fssai", "additive_and_flavour_declaration", False),
    ],
)
def test_ocr_spacing_and_bare_numbers(text, section, name, present):
    assert _check([text, "Some other label words here"])[section][name]["present"] is present


@pytest.mark.parametrize(
    "texts,section,name",
    [
        (["Ingredients: wheat flour, milk solids", "Contains: Wheat"], "fssai", "allergen_contains_statement"),
        (["Unit Sale Price Rs. 0.4 per g"], "legal_metrology", "unit_sale_price"),
    ],
)
def test_partial_statements_are_false(texts, section, name):
    assert _check(texts + ["Some other label words here"])[section][name]["present"] is False


def test_ingredient_value_lists_every_row():
    texts = ["Ingredients: wheat flour, sugar,"] + [f"spice {i}," for i in range(10)]
    texts += ["CONTAINS PERMITTED NATURAL COLOUR, salt, packed in edible oil.", "Contains: Wheat", "Net Weight: 100 g"]
    lines = [
        {"text": text, "confidence": 0.99, "box": [[0, i * 40], [400, i * 40], [400, i * 40 + 20], [0, i * 40 + 20]]}
        for i, text in enumerate(texts)
    ]
    value = check_compliance(lines, extract_fields(lines))["fssai"]["ingredient_list"]["value"]
    assert "spice 9" in value and "salt" in value
    assert "Contains: Wheat" not in value and "Net Weight" not in value


def test_country_storage_and_ingredients_show_only_their_own_text():
    texts = [
        "INGREDENTS: rice, salt",
        "Store in a cool and dry place. Customer care 1800 123 456",
        "Country of Origin: India Net Weight: 100 g",
    ]
    lines = [
        {"text": text, "confidence": 0.99, "box": [[0, i * 40], [400, i * 40], [400, i * 40 + 20], [0, i * 40 + 20]]}
        for i, text in enumerate(texts)
    ]
    fssai = check_compliance(lines, extract_fields(lines))["fssai"]
    assert fssai["ingredient_list"]["value"].startswith("rice, salt")
    assert fssai["storage_or_usage_instructions"]["value"] == "Store in a cool and dry place"
    assert fssai["country_of_origin"]["value"] == "India"


def test_compliance_mrp_falls_back_to_extracted_and_ignores_usp():
    lines = [
        {"text": "M.R.P. ? 65/-", "confidence": 0.95, "box": [[0, 0], [300, 0], [300, 20], [0, 20]]},
        {"text": "Rs.0.65 Per g", "confidence": 0.95, "box": [[0, 60], [300, 60], [300, 80], [0, 80]]},
        {"text": "Net Wt: 100 g", "confidence": 0.95, "box": [[0, 90], [300, 90], [300, 110], [0, 110]]},
    ]
    ext = extract_fields(lines)
    assert ext["legal_metrology"]["mrp"] == 65.0
    legal = check_compliance(lines, ext)["legal_metrology"]
    assert legal["mrp"]["present"] is True
    assert legal["mrp"]["value"] == "65.0"


def test_compliance_crimped_seal_dates_and_standalone_batch():
    lines = [
        {"text": "03/2025-02/2028", "confidence": 0.95, "box": [[0, 0], [300, 0], [300, 20], [0, 20]]},
        {"text": "BN12345", "confidence": 0.95, "box": [[0, 30], [300, 30], [300, 50], [0, 50]]},
        {"text": "MRP Rs. 20.00", "confidence": 0.95, "box": [[0, 60], [300, 60], [300, 80], [0, 80]]},
    ]
    ext = extract_fields(lines)
    fssai = check_compliance(lines, ext)["fssai"]
    assert fssai["manufacture_date"]["present"] is True
    assert fssai["manufacture_date"]["value"] == "2025-03-01"
    assert fssai["expiry_or_use_by_date"]["present"] is True
    assert fssai["expiry_or_use_by_date"]["value"] == "2028-02-01"
    assert fssai["batch_or_lot_number"]["present"] is True
    assert fssai["batch_or_lot_number"]["value"] == "BN12345"


def test_seven_bottom_compliance_fields_and_fuzzy_allergens():
    lines = [
        {"text": "Britannia Good Day", "confidence": 0.98, "box": [[0, 0], [400, 0], [400, 30], [0, 30]]},
        {"text": "Ingredients: Refined Wheat Flour (Maida) (65%), Sugar, Edible Vegetable Oil, Butter (10%), Raising Agents (INS 500(ii)), Emulsifier (INS 322), Artificial Flavouring Substances (Vanilla)", "confidence": 0.95, "box": [[0, 40], [400, 40], [400, 60], [0, 60]]},
        {"text": "CONTAIIS WHEAI, MILK PRODUCTS AND SULPHITTE.", "confidence": 0.90, "box": [[0, 70], [400, 70], [400, 90], [0, 90]]},
        {"text": "Store in a cool, dry and hygienic place away from sunlight in an airtight container.", "confidence": 0.95, "box": [[0, 100], [400, 100], [400, 120], [0, 120]]},
        {"text": "Manufactured by: Britannia Industries Ltd., Prestige Shantiniketan, Bengaluru 560048", "confidence": 0.95, "box": [[0, 130], [400, 130], [400, 150], [0, 150]]},
        {"text": "Country of Origin: India", "confidence": 0.96, "box": [[0, 160], [400, 160], [400, 180], [0, 180]]},
        {"text": "Consumer Care: Britannia Industries Ltd., Bengaluru 560048, Toll Free 1800-425-4449, www.britannia.co.in", "confidence": 0.95, "box": [[0, 190], [400, 190], [400, 210], [0, 210]]},
        {"text": "WARNING: Not recommended for children or pregnant or lactating women.", "confidence": 0.95, "box": [[0, 220], [400, 220], [400, 240], [0, 240]]},
    ]
    res = check_compliance(lines, extract_fields(lines))
    fssai = res["fssai"]
    legal = res["legal_metrology"]

    assert fssai["quid_percentage"]["present"] is True
    assert fssai["storage_or_usage_instructions"]["present"] is True
    assert fssai["additive_and_flavour_declaration"]["present"] is True
    assert fssai["manufacturer_details"]["present"] is True
    assert fssai["country_of_origin"]["present"] is True
    assert fssai["country_of_origin"]["value"] == "India"
    assert fssai["statutory_warning"]["present"] is True
    assert fssai["allergen_contains_statement"]["present"] is True
    assert legal["consumer_care_details"]["present"] is True


def test_compliance_computes_relative_expiry_when_mfg_present():
    lines = [
        {"text": "Mfg Date: 15/01/2026", "confidence": 0.95, "box": [[0, 0], [300, 0], [300, 20], [0, 20]]},
        {"text": "Best before 6 months", "confidence": 0.95, "box": [[0, 30], [300, 30], [300, 50], [0, 50]]},
        {"text": "PKD/B.No: B992500355", "confidence": 0.95, "box": [[0, 60], [300, 60], [300, 80], [0, 80]]},
    ]
    ext = extract_fields(lines)
    fssai = check_compliance(lines, ext)["fssai"]
    assert fssai["manufacture_date"]["present"] is True
    assert fssai["expiry_or_use_by_date"]["present"] is True
    assert fssai["expiry_or_use_by_date"]["value"] == "2026-07-15"
    assert fssai["batch_or_lot_number"]["present"] is True
    assert fssai["batch_or_lot_number"]["value"] == "B992500355"


def test_compliance_fallback_and_ocr_typos():
    # Test OCR typos on country & processed by
    lines = [
        {"text": "Processed by: Tasty Snacks Pvt. Ltd., Pune 411001", "confidence": 0.95, "box": [[0, 0], [300, 0], [300, 20], [0, 20]]},
        {"text": "Country of Orgin: Indla", "confidence": 0.95, "box": [[0, 30], [300, 30], [300, 50], [0, 50]]},
    ]
    res = check_compliance(lines, extract_fields(lines))
    assert res["fssai"]["manufacturer_details"]["present"] is True
    assert res["fssai"]["country_of_origin"]["present"] is True
    assert res["fssai"]["country_of_origin"]["value"] == "India"

    # Test LLM compliance_fallback wiring when regexes miss
    bare = [{"text": "Garbled label text", "confidence": 0.90, "box": [[0, 0], [300, 0], [300, 20], [0, 20]]}]
    ext_fb = extract_fields(bare)
    ext_fb["compliance_fallback"] = {
        "manufacturer_details": "ABC Foods Pvt. Ltd., Bengaluru 560058",
        "country_of_origin": "India",
        "consumer_care_details": "1800-123-4567 care@abcfoods.in",
        "statutory_warning": "High Caffeine: Not recommended for children",
    }
    res_fb = check_compliance(bare, ext_fb)
    assert res_fb["fssai"]["manufacturer_details"]["present"] is True
    assert res_fb["fssai"]["country_of_origin"]["present"] is True
    assert res_fb["fssai"]["statutory_warning"]["present"] is True
    assert res_fb["legal_metrology"]["consumer_care_details"]["present"] is True


def test_widened_veg_nonveg_symbol_and_vision_fallback(tmp_path, monkeypatch):
    # Brown/red-brown non-veg symbol with legacy circle
    img = np.full((120, 120, 3), 255, dtype=np.uint8)
    brown = (30, 60, 130)  # BGR brown
    cv2.rectangle(img, (30, 30), (90, 90), brown, 4)
    cv2.circle(img, (60, 60), 14, brown, -1)
    p1 = tmp_path / "brown_nonveg.png"
    cv2.imwrite(str(p1), img)
    assert detect_food_symbol(str(p1)) == "non_vegetarian"

    # Blank image -> OpenCV returns None, falls back to Gemini vision when configured
    blank = np.full((80, 80, 3), 255, dtype=np.uint8)
    p2 = tmp_path / "blank.png"
    cv2.imwrite(str(p2), blank)

    from backend.app import config
    from backend.app.services import llm_fallback

    monkeypatch.setattr(config, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr(
        llm_fallback,
        "_call_single_provider",
        lambda *args, **kwargs: {"status": "ok", "raw_fields": {"symbol": "veg"}},
    )
    assert detect_food_symbol(str(p2)) == "vegetarian"


def test_no_false_batch_and_no_expired_without_date():
    from backend.app.services.validator import validate_extracted

    lines = [
        {"text": "Best before 6 months", "confidence": 0.95, "box": [[0, 0], [300, 0], [300, 20], [0, 20]]},
        {"text": "MRP Rs. 20.00 15-50p", "confidence": 0.95, "box": [[0, 30], [300, 30], [300, 50], [0, 50]]},
        {"text": "Net Wt: 100 g", "confidence": 0.95, "box": [[0, 60], [300, 60], [300, 80], [0, 80]]},
    ]
    ext = extract_fields(lines)
    fssai = check_compliance(lines, ext)["fssai"]
    val = validate_extracted(ext, {})
    assert fssai["batch_or_lot_number"]["present"] is False
    assert fssai["expiry_or_use_by_date"]["present"] is False
    assert val["fields"]["expiry_date"]["status"] == "NOT_FOUND"

    # Concrete Best Before <date> IS detected without "'Best before' alone does not count."
    bb_lines = [
        {"text": "Best before 15/10/2027", "confidence": 0.95, "box": [[0, 0], [300, 0], [300, 20], [0, 20]]},
    ]
    bb_exp = check_compliance(bb_lines, extract_fields(bb_lines))["fssai"]["expiry_or_use_by_date"]
    assert bb_exp["present"] is True
    assert bb_exp["note"] == ""
