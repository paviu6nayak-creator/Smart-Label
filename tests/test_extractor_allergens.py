"""Unit tests for OCR extractor, FSSAI allergen engine, and cross-verification validator."""

import pytest

from backend.app.services.allergen_engine import extract_fssai_allergens, map_tags_to_fssai
from backend.app.services.extractor import extract_fields
from backend.app.services.validator import validate_extracted


def test_noisy_ocr_nutrition_and_unit_repair():
    ocr_lines = [
        {"text": "Nutriatal Iilorma6en* Per 100g", "box": [], "confidence": 0.85},
        {"text": "Energ", "box": [], "confidence": 0.90},
        {"text": "465 Kcal", "box": [], "confidence": 0.92},
        {"text": "Prot", "box": [], "confidence": 0.88},
        {"text": "21.8g", "box": [], "confidence": 0.91},
        {"text": "Catotydratns", "box": [], "confidence": 0.80},
        {"text": "55.19", "box": [], "confidence": 0.86},
        {"text": "of wtich Suga", "box": [], "confidence": 0.82},
        {"text": "539", "box": [], "confidence": 0.84},
        {"text": "Fat", "box": [], "confidence": 0.93},
        {"text": "1749", "box": [], "confidence": 0.85},
    ]
    res = extract_fields(ocr_lines)
    assert res["ocr_quality"] == "ok"
    nut = res["nutrition_per_100g"]
    diag = res["nutrition_diagnostics"]

    assert nut["energy_kcal"] == 465.0
    assert nut["protein_g"] == 21.8
    # 55.19 with no 'g' unit repaired to 55.1
    assert nut["carbohydrates_g"] == 55.1
    assert diag["carbohydrates_g"]["status"] == "unit_repaired"
    # Impossible >100g values (539, 1749) marked uncertain (None) instead of bogus numbers
    assert nut["sugars_g"] is None
    assert diag["sugars_g"]["status"] == "uncertain"
    assert nut["fat_g"] is None
    assert diag["fat_g"]["status"] == "uncertain"


def test_all_8_fssai_allergens_and_separation():
    ocr_lines = [
        {
            "text": "Ingredients: Refined wheat flour (maida), skimmed milk powder, egg albumen, soy lecithin, fish oil, prawn extract, sodium metabisulphite (E223).",
            "box": [],
            "confidence": 0.95,
        },
        {"text": "Contains: Wheat, Milk, Soy.", "box": [], "confidence": 0.94},
        {"text": "May contain: Peanut, Almond.", "box": [], "confidence": 0.92},
    ]
    alg = extract_fssai_allergens(ocr_lines)
    assert set(alg["declared_allergens"]) == {"gluten", "milk", "soy"}
    assert alg["trace_allergens"] == ["peanuts_tree_nuts"]
    assert set(alg["inferred_from_ingredients"]) == {"egg", "fish", "crustaceans", "sulphites"}

    all_found = set(alg["declared_allergens"]) | set(alg["trace_allergens"]) | set(alg["inferred_from_ingredients"])
    assert all_found == {
        "gluten",
        "milk",
        "egg",
        "peanuts_tree_nuts",
        "soy",
        "fish",
        "crustaceans",
        "sulphites",
    }


def test_non_fssai_allergens_filtered_out():
    tags = ["en:acesulfame-potassium", "en:gluten", "en:milk", "citric acid"]
    mapped = map_tags_to_fssai(tags)
    assert mapped == ["gluten", "milk"]


def test_low_confidence_retake_gate():
    ocr_lines = [
        {"text": "NUTAITIOKAL", "box": [], "confidence": 0.42},
        {"text": "121491", "box": [], "confidence": 0.48},
        {"text": "AR.M5", "box": [], "confidence": 0.44},
    ]
    extracted = extract_fields(ocr_lines)
    assert extracted["ocr_quality"] == "low_confidence_retake"

    val = validate_extracted(extracted, {"sugar_per_100g": 25.5, "allergens": ["gluten", "milk"]})
    assert val["overall_status"] == "LOW_CONFIDENCE_RETAKE"
    assert val["fields"]["sugar_per_100g"]["status"] == "LOW_CONFIDENCE_RETAKE"


def test_validator_critical_allergen_alert():
    ocr_lines = [
        {"text": "Nutrition Per 100g Energy 448 kcal Total Sugars 25.0g", "box": [], "confidence": 0.95},
        {"text": "Net Wt: 45gm MRP Rs. 5.00", "box": [], "confidence": 0.95},
        {"text": "Ingredients: Wheat flour, sugar, palm oil.", "box": [], "confidence": 0.95},
    ]
    extracted = extract_fields(ocr_lines)
    ref = {"sugar_per_100g": 25.5, "net_content": "45 g", "allergens": ["gluten", "milk"]}
    val = validate_extracted(extracted, ref)
    assert val["fields"]["sugar_per_100g"]["status"] == "MATCH"
    assert val["fields"]["net_content"]["status"] == "MATCH"
    assert val["critical_allergen_alert"] is True
    assert any("milk" in a for a in val["allergen_alerts"])


def test_row_aware_two_column_nutrition_table():
    # Right-column value appears slightly higher (y=211) than left-column label (y=212)
    ocr_lines = [
        {"text": "NUTRITION INFORMATION", "box": [[60, 136], [250, 136], [250, 151], [60, 151]], "confidence": 0.94},
        {"text": "PER 100ml", "box": [[143, 173], [187, 173], [187, 188], [143, 188]], "confidence": 0.99},
        {"text": "9.89", "box": [[142, 211], [167, 211], [167, 227], [142, 227]], "confidence": 0.89},
        {"text": "-TOTAL SUGARS", "box": [[65, 212], [123, 212], [123, 225], [65, 225]], "confidence": 0.94},
        {"text": "40kcal", "box": [[143, 187], [174, 187], [174, 201], [143, 201]], "confidence": 0.97},
        {"text": "EHERGY", "box": [[65, 189], [94, 189], [94, 201], [65, 201]], "confidence": 0.94},
    ]
    res = extract_fields(ocr_lines)
    assert res["nutrition_per_100g"]["sugars_g"] == 9.8
    assert res["nutrition_diagnostics"]["sugars_g"]["status"] == "unit_repaired"
    assert res["nutrition_per_100g"]["energy_kcal"] == 40.0


def test_mrp_does_not_match_sugars_rs():
    ocr_lines = [
        {"text": "-TOTAL SUGARS 9.89", "box": [], "confidence": 0.95},
        {"text": "M.R.P (in ₹): 22.00", "box": [], "confidence": 0.95},
    ]
    res = extract_fields(ocr_lines)
    assert res["legal_metrology"]["mrp"] == 22.0


def test_net_content_ignores_serving_size():
    ocr_lines = [
        {"text": "SERVIIG =200ml:13SERVINGS INTHIS PACK", "box": [], "confidence": 0.90},
        {"text": "NetQuantity:70ml", "box": [], "confidence": 0.95},
    ]
    res = extract_fields(ocr_lines)
    assert res["legal_metrology"]["net_content"] == "70 ml"


def test_tight_row_grouping_and_fuzzy_energy():
    # Two adjacent rows (y=206 vs y=218) must NOT merge into one row
    ocr_lines = [
        {"text": "EHERGY", "box": [[65, 189], [94, 189], [94, 201], [65, 201]], "confidence": 0.94},
        {"text": "40kcal", "box": [[143, 187], [174, 187], [174, 201], [143, 201]], "confidence": 0.97},
        {"text": "CARBOHYDRATE", "box": [[65, 200], [126, 200], [126, 213], [65, 213]], "confidence": 0.99},
        {"text": "10g", "box": [[143, 199], [163, 199], [163, 214], [143, 214]], "confidence": 0.88},
        {"text": "-TOTAL SUGARS", "box": [[65, 212], [123, 212], [123, 225], [65, 225]], "confidence": 0.94},
        {"text": "9.89", "box": [[142, 211], [167, 211], [167, 227], [142, 227]], "confidence": 0.89},
    ]
    res = extract_fields(ocr_lines)
    nut = res["nutrition_per_100g"]
    assert nut["energy_kcal"] == 40.0
    assert nut["carbohydrates_g"] == 10.0
    assert nut["sugars_g"] == 9.8


def test_allergen_false_alarm_fixes():
    cosmetic_lines = [
        {"text": "LAKME CC CREAM SKINCARE OR MAKEUP?", "box": [], "confidence": 0.95},
        {"text": "Serving suggestion: enjoy with ice cream.", "box": [], "confidence": 0.95},
    ]
    alg_cosmetic = extract_fssai_allergens(cosmetic_lines)
    assert alg_cosmetic["inferred_from_ingredients"] == []

    trace_lines = [
        {"text": "Note:MaycontainWheat,MiMustard and Soy.", "box": [], "confidence": 0.90},
        {"text": "Ma/ Contain Sulphite", "box": [], "confidence": 0.90},
    ]
    alg_trace = extract_fssai_allergens(trace_lines)
    assert set(alg_trace["trace_allergens"]) == {"gluten", "soy", "sulphites"}
    assert alg_trace["inferred_from_ingredients"] == []


def test_barcode_lookup_normalization(monkeypatch):
    # The PackSense CSV is intentionally excluded from Git, so keep this unit
    # test independent of a developer's local dataset checkout.
    from backend.app.services import validator

    expected = {"code": "8900017562619", "product_name": "Bun Maska"}
    monkeypatch.setattr(
        validator,
        "_load_packsense_index",
        lambda: {"8900017562619": expected},
    )

    row = validator.lookup_packsense(" 890-001-7562619 ")
    assert row == expected


def test_ingredient_heading_typos_and_fuzzy_nutrition_stop():
    from backend.app.services.compliance import check_compliance

    ocr_lines = [
        {"text": "NGREDIENTS: CARBONATED WATER, SUGAR, ACIDITY", "box": [], "confidence": 0.90},
        {"text": "REGULATORS (330, 331), PRESERVATIVE (211).", "box": [], "confidence": 0.88},
        {"text": "HUTRITION INFORMATION (APPROXIMATE VALUES)", "box": [], "confidence": 0.92},
        {"text": "Energy 40 kcal", "box": [], "confidence": 0.95},
    ]
    ext = extract_fields(ocr_lines)
    assert ext["has_ingredients_section"] is True
    assert "CARBONATED WATER, SUGAR, ACIDITY REGULATORS (330, 331), PRESERVATIVE (211)." == ext["ingredients_text"]

    comp = check_compliance(ocr_lines, ext)
    assert comp["fssai"]["ingredient_list"]["present"] is True
    assert "HUTRITION" not in comp["fssai"]["ingredient_list"]["value"]


def test_recipe_sentence_not_mistaken_for_ingredients_heading():
    ocr_lines = [
        {"text": "Method: Cut chicken into 8-10 pcs.", "box": [], "confidence": 0.92},
        {"text": "Mix the remaining ingredients except Corn Starch.", "box": [], "confidence": 0.90},
        {"text": "STORE IN A COOL DRY PLACE.", "box": [], "confidence": 0.93},
    ]
    ext = extract_fields(ocr_lines)
    assert ext["has_ingredients_section"] is False
    assert ext["ingredients_text"] == ""


def test_multi_photo_ingredient_extraction():
    from backend.app.services.compliance import combine_panels, check_compliance

    photo1 = [
        {"text": "NUTRITION INFORMATION PER 100g", "box": [[10, 10], [200, 10], [200, 30], [10, 30]], "confidence": 0.95},
        {"text": "Total Sugars 12 g", "box": [[10, 40], [150, 40], [150, 60], [10, 60]], "confidence": 0.94},
    ]
    photo2 = [
        {"text": "INGREDIENTS: Refined Wheat Flour (60%),", "box": [[10, 10], [250, 10], [250, 30], [10, 30]], "confidence": 0.93},
        {"text": "Sugar, Edible Vegetable Oil, Milk Solids.", "box": [[10, 40], [250, 40], [250, 60], [10, 60]], "confidence": 0.92},
        {"text": "Net Wt: 100 g", "box": [[10, 80], [120, 80], [120, 100], [10, 100]], "confidence": 0.95},
    ]
    combined = combine_panels([photo1, photo2])
    ext = extract_fields(combined)
    comp = check_compliance(combined, ext)
    assert ext["has_ingredients_section"] is True
    assert ext["ingredients_text"] == "Refined Wheat Flour (60%), Sugar, Edible Vegetable Oil, Milk Solids."
    assert comp["fssai"]["ingredient_list"]["present"] is True
    assert comp["fssai"]["quid_percentage"]["present"] is True
    assert ext["legal_metrology"]["net_content"] == "100 g"


def test_garbled_food_name_rejected_as_not_detected():
    from backend.app.services.compliance import check_compliance

    ocr_lines = [
        {"text": "30SNLHOWS80W1SW", "box": [[10, 10], [300, 10], [300, 80], [10, 80]], "confidence": 0.90},
        {"text": "Net Wt: 100 g", "box": [[10, 100], [120, 100], [120, 120], [10, 120]], "confidence": 0.92},
        {"text": "MRP Rs. 20.00", "box": [[10, 130], [120, 130], [120, 150], [10, 150]], "confidence": 0.91},
        {"text": "Ingredients: Wheat flour, sugar.", "box": [[10, 160], [220, 160], [220, 180], [10, 180]], "confidence": 0.93},
    ]
    ext = extract_fields(ocr_lines)
    comp = check_compliance(ocr_lines, ext)
    assert comp["fssai"]["food_name"]["present"] is False
    assert comp["fssai"]["food_name"]["value"] == ""


def test_screenshot_friendly_quality_gate_allows_clean_crop():
    clean_crop = [
        {"text": "MRP Rs. 25.00", "box": [], "confidence": 0.92},
        {"text": "Net Wt: 50 g", "box": [], "confidence": 0.90},
    ]
    # 4 readable tokens at >=0.75 confidence should NOT be rejected as retake
    res = extract_fields(clean_crop)
    assert res["ocr_quality"] == "ok"


@pytest.mark.parametrize(
    "lines,expected_mrp",
    [
        (["MRP Rs. 45.00", "Net Wt: 100 g"], 45.0),
        (["M.R.P. (Incl. of all taxes) ₹ 45/-", "Net Wt: 100 g"], 45.0),
        (["Max Retail Price Rs 120.50", "Net Wt: 200 g"], 120.5),
        (["MRP30.00", "Net Wt: 50 g"], 30.0),
        (["M.R.P. (Incl. of all taxes)", "₹ 65.00", "Net Wt: 100 g"], 65.0),
        (["MRP ? 55.00", "Net Wt: 100 g"], 55.0),
        (["MRP F 80/-", "Net Wt: 100 g"], 80.0),
        (["99.00(incl. of all taxes)", "Net Wt: 100 g"], 99.0),
        (["USP Rs. 0.44/g", "MRP Rs 44.00", "Net Wt: 100 g"], 44.0),
        (["Unit Sale Price Rs. 1.50 per ml", "Net Wt: 100 ml"], None),
    ],
)
def test_indian_mrp_formats_and_usp_exclusion(lines, expected_mrp):
    ocr_lines = [{"text": t, "box": [], "confidence": 0.95} for t in lines]
    res = extract_fields(ocr_lines)
    assert res["legal_metrology"]["mrp"] == expected_mrp


def test_crimped_seal_paired_dates_and_standalone_batch_codes():
    ocr_lines = [
        {"text": "03/2025-02/2028", "box": [], "confidence": 0.95},
        {"text": "B992500355", "box": [], "confidence": 0.95},
        {"text": "MRP30.00", "box": [], "confidence": 0.95},
        {"text": "FSSAI 10012345000123", "box": [], "confidence": 0.95},
    ]
    res = extract_fields(ocr_lines)
    lm = res["legal_metrology"]
    assert lm["mfg_date"] == "2025-03-01"
    assert lm["expiry_date"] == "2028-02-01"
    assert lm["batch_number"] == "B992500355"
    assert lm["mrp"] == 30.0

    # Reversed date range (second <= first) must NOT be accepted
    reversed_lines = [
        {"text": "02/2028-03/2025", "box": [], "confidence": 0.95},
        {"text": "Net Wt: 100 g", "box": [], "confidence": 0.95},
    ]
    rev_res = extract_fields(reversed_lines)
    assert rev_res["legal_metrology"]["mfg_date"] == ""
    assert rev_res["legal_metrology"]["expiry_date"] == ""

    # Short batch formats BN12345 / L2503A near DD/MM/YY - DD/MM/YY
    for code in ("BN12345", "L2503A"):
        pair = [
            {"text": "15/03/25 - 14/03/26", "box": [], "confidence": 0.95},
            {"text": code, "box": [], "confidence": 0.95},
        ]
        p_res = extract_fields(pair)
        assert p_res["legal_metrology"]["mfg_date"] == "2025-03-15"
        assert p_res["legal_metrology"]["expiry_date"] == "2026-03-14"
        assert p_res["legal_metrology"]["batch_number"] == code


def test_relative_expiry_computed_from_mfg_date_and_lno_batch():
    ocr_lines = [
        {"text": "Mfg Date: 15/01/2026", "box": [], "confidence": 0.95},
        {"text": "Best before 6 months from manufacture", "box": [], "confidence": 0.95},
        {"text": "L.No: L2503B", "box": [], "confidence": 0.95},
    ]
    res = extract_fields(ocr_lines)
    assert res["legal_metrology"]["mfg_date"] == "2026-01-15"
    assert res["legal_metrology"]["expiry_date"] == "2026-07-15"
    assert res["legal_metrology"]["batch_number"] == "L2503B"


def test_false_positive_batch_tokens_rejected():
    for bad in ("15-50p", "15-50g", "10-20%", "15:50"):
        ocr_lines = [
            {"text": f"MRP Rs. 20.00 {bad}", "box": [], "confidence": 0.95},
            {"text": f"Code: {bad}", "box": [], "confidence": 0.95},
            {"text": "Net Wt: 100 g", "box": [], "confidence": 0.95},
        ]
        res = extract_fields(ocr_lines)
        assert res["legal_metrology"]["batch_number"] == ""
