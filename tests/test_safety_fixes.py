"""Regression tests for allergen, sugar and upload handling."""

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services.allergen_engine import extract_fssai_allergens
from backend.app.services.extractor import extract_fields
from backend.app.services.validator import validate_extracted


def _lines(*texts):
    return [
        {"text": t, "confidence": 0.95, "box": [[0, i * 40], [300, i * 40], [300, i * 40 + 20], [0, i * 40 + 20]]}
        for i, t in enumerate(texts)
    ]


def _found(*texts):
    result = extract_fssai_allergens(_lines(*texts))
    return set().union(*result.values())


@pytest.mark.parametrize(
    "text",
    ["Gluten free and dairy free", "Contains no nuts", "Free from milk, soy and wheat", "Egg-free", "No added milk"],
)
def test_negated_claims_are_not_allergens(text):
    assert _found(text) == set()


@pytest.mark.parametrize(
    "texts,expected",
    [
        (("Gluten free. Contains: Milk",), {"milk"}),
        (("Gluten free wheat starch",), {"gluten"}),
        (("Free range egg",), {"egg"}),
        (("Contains milk", "Free gift inside"), {"milk"}),
    ],
)
def test_real_allergens_survive_negation_handling(texts, expected):
    assert _found(*texts) == expected


def test_may_contain_is_a_warning_not_a_critical_alert():
    result = validate_extracted(extract_fields(_lines("May contain milk", "Ingredients: rice, salt")), {"allergens": ["milk"]})
    assert result["critical_allergen_alert"] is False
    assert result["allergen_warnings"]
    assert result["fields"]["allergens"]["status"] == "MISMATCH"


def test_ingredient_is_kept_when_also_in_may_contain():
    result = extract_fssai_allergens(_lines("Ingredients: milk solids", "May contain milk"))
    assert result["inferred_from_ingredients"] == ["milk"]
    assert result["trace_allergens"] == ["milk"]


@pytest.mark.parametrize(
    "texts",
    [
        ("Added Sugars 0 g", "Total Sugars 22 g"),
        ("Total Sugars 22 g", "Added Sugars 0 g"),
        ("Added Sugars 0 g Total Sugars 22 g",),
        ("Total Sugars 22 g Added Sugars 0 g",),
    ],
)
def test_total_sugars_not_replaced_by_added_sugars(texts):
    assert extract_fields(_lines(*texts))["nutrition_per_100g"]["sugars_g"] == 22.0


def test_non_image_upload_returns_400():
    response = TestClient(app).post("/verify", files={"file": ("a.jpg", b"not an image")})
    assert response.status_code == 400
