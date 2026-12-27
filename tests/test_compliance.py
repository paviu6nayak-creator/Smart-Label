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
