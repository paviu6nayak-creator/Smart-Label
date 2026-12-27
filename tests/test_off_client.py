from backend.app.services.off_client import parse_off_product


def test_parse_off_product_normalizes_product_details_and_images():
    product = {
        "code": "8901234567890",
        "product_name": "Test Biscuit",
        "brands": "Test Brand",
        "quantity": "100 g",
        "ingredients_text": "Wheat flour, sugar and milk",
        "allergens_tags": ["en:gluten", "en:milk"],
        "traces_tags": ["en:soybeans"],
        "nutriments": {
            "sugars_100g": "12.5",
            "carbohydrates_100g": "65",
            "fat_100g": "10",
            "proteins_100g": "7",
            "sodium_100g": "0.4",
            "energy-kcal_100g": "450",
        },
        "image_front_url": "https://example.com/front.jpg",
        "image_ingredients_url": "https://example.com/ingredients.jpg",
        "image_nutrition_url": "https://example.com/nutrition.jpg",
    }

    result = parse_off_product(product, "0000000000000")

    assert result["status"] == "found"
    assert result["code"] == "8901234567890"
    assert result["product_name"] == "Test Biscuit"
    assert result["quantity"] == "100 g"
    assert result["nutrition_per_100g"]["sugars_g"] == 12.5
    assert result["allergens"] == ["gluten", "milk"]
    assert result["allergen_traces"] == ["soybeans"]
    assert result["image_urls"]["front"] == "https://example.com/front.jpg"
    assert result["image_urls"]["ingredients"] == "https://example.com/ingredients.jpg"
    assert result["image_urls"]["nutrition"] == "https://example.com/nutrition.jpg"


def test_parse_off_product_handles_missing_image_urls_and_nutrition():
    result = parse_off_product({}, "1234567890123")

    assert result["image_urls"] == {
        "front": "",
        "ingredients": "",
        "nutrition": "",
    }
    assert result["nutrition_per_100g"]["sugars_g"] is None
    assert "product_name" in result["missing_fields"]
    assert "nutrition_per_100g.sugars_g" in result["missing_fields"]
