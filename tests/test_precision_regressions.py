"""Regression tests for cross-field OCR precision bugs."""

from backend.app.services.compliance import check_compliance
from backend.app.services.extractor import extract_barcode_from_ocr, extract_fields


def _lines(texts):
    return [
        {
            "text": text,
            "confidence": 0.99,
            "box": [[0, i * 40], [900, i * 40], [900, i * 40 + 20], [0, i * 40 + 20]],
        }
        for i, text in enumerate(texts)
    ]


def _legal(texts):
    return extract_fields(_lines(texts))["legal_metrology"]


def test_manufacture_date_does_not_read_next_lines_expiry():
    legal = _legal(["Mfg Date: see bottom", "Use By: 06/2027"])
    assert legal["mfg_date"] == ""
    assert legal["expiry_date"] == "2027-06-01"


def test_same_row_fields_do_not_share_dates():
    legal = _legal(["Mfg Date: see bottom Use By: 06/2027"])
    assert legal["mfg_date"] == ""
    assert legal["expiry_date"] == "2027-06-01"


def test_manufacture_date_supports_same_line_and_blank_continuation():
    assert _legal(["Mfg Date: 12/2026", "Use By: 06/2027"])["mfg_date"] == "2026-12-01"
    assert _legal(["Mfg Date:", "12/2026", "Use By: 06/2027"])["mfg_date"] == "2026-12-01"


def test_manufacture_date_placeholders_do_not_borrow_a_date():
    assert _legal(["Mfg Date: N.A.", "06/2027"])["mfg_date"] == ""
    assert _legal(["Mfg Date: see bottom", "12/2026"])["mfg_date"] == ""


def test_barcode_is_not_formed_by_joining_unrelated_rows():
    assert extract_barcode_from_ocr(["12345", "67890"]) is None
    assert extract_barcode_from_ocr(["Lic. No. 10012345000123"]) is None


def test_barcode_supports_ocr_spaces_and_prefers_labelled_valid_code():
    assert extract_barcode_from_ocr(["Barcode: 890 123 456 7890"]) == "8901234567890"
    assert extract_barcode_from_ocr(["Other: 12345678", "Barcode: 8901234567890"]) == "8901234567890"


def test_consumer_care_pin_does_not_count_as_manufacturer_pin():
    texts = [
        "Choco Biscuits",
        "Ingredients: Wheat flour, sugar, milk solids",
        "Nutrition per 100 g",
        "Energy 480 kcal",
        "Manufactured by: ABC Foods, Mumbai",
        "Mfg Date: 12/2026",
        "Consumer care: ABC Foods, Mumbai 400069",
    ]
    result = check_compliance(_lines(texts), extract_fields(_lines(texts)))
    assert result["fssai"]["manufacturer_details"]["present"] is False


def test_pin_in_another_label_field_does_not_count_as_manufacturer_pin():
    texts = [
        "Choco Biscuits",
        "Ingredients: Wheat flour, sugar, milk solids",
        "Nutrition per 100 g",
        "Energy 480 kcal",
        "Manufactured by: ABC Foods, Mumbai",
        "MRP Rs. 400069",
    ]
    result = check_compliance(_lines(texts), extract_fields(_lines(texts)))
    assert result["fssai"]["manufacturer_details"]["present"] is False


def test_importer_pin_can_count_even_after_consumer_care_text():
    texts = [
        "Choco Biscuits",
        "Ingredients: Wheat flour, sugar, milk solids",
        "Nutrition per 100 g",
        "Energy 480 kcal",
        "Manufactured by: ABC Foods, Mumbai",
        "Consumer care: ABC Foods, Mumbai 400069",
        "Imported by: XYZ Traders, Mumbai 400069",
    ]
    result = check_compliance(_lines(texts), extract_fields(_lines(texts)))
    assert result["fssai"]["manufacturer_details"]["present"] is True
