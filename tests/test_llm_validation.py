"""Validation tests for optional LLM fallback outputs."""

from backend.app.services.llm_fallback import validate_and_sanitize_model_output


def test_valid_model_fields_are_normalized():
    clean, rejected = validate_and_sanitize_model_output(
        {
            "mrp": "45.50",
            "expiry_date": "2027-08-15",
            "net_content": "250 ML",
            "sugar_per_100g": "9.8 g",
        }
    )
    assert clean == {
        "mrp": "45.5",
        "expiry_date": "2027-08-15",
        "net_content": "250 ml",
        "sugar_per_100g": "9.8",
    }
    assert rejected == {}


def test_impossible_dates_and_embedded_numbers_are_rejected():
    clean, rejected = validate_and_sanitize_model_output(
        {
            "mrp": "MRP 45 and sugar 12",
            "expiry_date": "2027-02-30",
            "net_content": "100 g per serving",
            "sugar_per_100g": "500",
        }
    )
    assert clean == {}
    assert set(rejected) == {"mrp", "expiry_date", "net_content", "sugar_per_100g"}


def test_extra_model_keys_are_not_silently_accepted():
    clean, rejected = validate_and_sanitize_model_output({"mrp": "45", "unexpected": "value"})
    assert clean == {}
    assert "_schema" in rejected
