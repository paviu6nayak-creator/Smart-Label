
"""FSSAI allergen and ingredients extraction engine for Smart Label."""

from __future__ import annotations

import re
from typing import Any


FSSAI_ALLERGEN_MAP: dict[str, tuple[str, ...]] = {
    "gluten": (
        "gluten", "wheat", "maida", "atta", "barley", "rye",
        "oats", "oat", "semolina", "suji", "sooji", "malt",
    ),
    "milk": (
        "milk", "mik", "whey", "casein", "butter", "ghee",
        "cheese", "lactose", "curd", "paneer", "dairy",
        "milk solids", "skimmed milk",
    ),
    "egg": ("egg", "eggs", "albumen", "egg powder"),
    "peanuts_tree_nuts": (
        "peanut", "peanuts", "groundnut", "almond", "almonds",
        "cashew", "cashews", "walnut", "walnuts", "pistachio",
        "hazelnut", "pecan", "nuts", "tree nuts",
    ),
    "soy": (
        "soy", "soya", "soybean", "soybeans",
        "soy lecithin", "soya lecithin",
    ),
    "fish": (
        "fish", "anchovy", "tuna", "fish oil", "salmon", "sardine",
    ),
    "crustaceans": (
        "crustacean", "shrimp", "prawn", "crab", "lobster",
    ),
    "sulphites": (
        "sulphite", "sulphites", "sulfite", "sulfites",
        "metabisulphite", "metabisulfite", "sulphur dioxide",
        "sulfur dioxide",
    ),
}


def map_text_to_fssai(text: str) -> list[str]:
    """Find FSSAI allergen categories in text."""
    if not text:
        return []

    text = text.lower()
    found = []

    for category, keywords in FSSAI_ALLERGEN_MAP.items():
        for keyword in keywords:
            pattern = rf"(?<![a-z0-9]){re.escape(keyword)}(?![a-z0-9])"
            if re.search(pattern, text):
                found.append(category)
                break

    return found


def map_tags_to_fssai(tags: list[str] | str | None) -> list[str]:
    """Convert database allergen tags into FSSAI categories."""
    if not tags:
        return []

    parts = (
        re.split(r"[,;|]+", tags)
        if isinstance(tags, str)
        else tags
    )

    found = []

    for part in parts:
        cleaned = re.sub(r"^[a-z]{2,3}:", "", str(part).lower())
        for category in map_text_to_fssai(cleaned.replace("-", " ")):
            if category not in found:
                found.append(category)

    return found




def extract_ingredients_section(rows_text: list[str]) -> str:
    """Extract ingredient text even when OCR misses the Ingredients heading."""

    lines = [str(line).strip() for line in rows_text if str(line).strip()]

    # First: look for an explicit Ingredients heading.
    for index, line in enumerate(lines):
        match = re.search(
            r"\bingredients?\b\s*[:\-]?",
            line,
            re.IGNORECASE,
        )

        if match:
            collected = []

            first_part = line[match.end():].strip()
            if first_part:
                collected.append(first_part)

            for next_line in lines[index + 1:]:
                if re.search(
                    r"\b(nutrition facts|nutritional information|"
                    r"allergen advice|may contain|customer care|"
                    r"manufacturer details)\b",
                    next_line,
                    re.IGNORECASE,
                ):
                    break

                collected.append(next_line)

            return " ".join(collected).strip()

    # Second: OCR may have completely missed the Ingredients heading.
    ingredient_keywords = (
        "flour", "wheat", "maida", "sugar", "syrup",
        "salt", "oil", "starch", "raising", "vegetable",
        "milk", "butter", "atta",
    )

    collected = []
    started = False

    for line in lines:
        low = line.lower()

        # Skip product and package information before ingredients.
        if not started:
            if any(word in low for word in ingredient_keywords):
                started = True
            else:
                continue

        # Stop when we reach clearly unrelated package information.
        elif re.search(
            r"\b(consumer care|customer care|manufacturer|"
            r"website|email|phone|address)\b",
            low,
        ):
            break

        collected.append(line)

    return " ".join(collected).strip()



def extract_fssai_allergens(
    ocr_lines: list[dict[str, Any]],
    ingredients_text: str = "",
) -> dict[str, list[str]]:
    """Extract declared, trace and ingredient-inferred allergens."""

    full_text = " ".join(
        str(item.get("text") or "") for item in ocr_lines
    )

    declared = []
    traces = []

    for match in re.finditer(
        r"(?:contains|allergen advice)\s*:?\s*([^.;]+)",
        full_text,
        re.IGNORECASE,
    ):
        for category in map_text_to_fssai(match.group(1)):
            if category not in declared:
                declared.append(category)

    for match in re.finditer(
        r"(?:may contain|maycontain|traces of)\s*:?\s*([^.;]+)",
        full_text,
        re.IGNORECASE,
    ):
        for category in map_text_to_fssai(match.group(1)):
            if category not in traces:
                traces.append(category)

    inferred = map_text_to_fssai(ingredients_text)

    return {
        "declared_allergens": declared,
        "trace_allergens": traces,
        "inferred_from_ingredients": inferred,
    }
