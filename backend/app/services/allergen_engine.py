
"""FSSAI 8-category mandatory allergen engine for Smart Label."""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any


FSSAI_ALLERGEN_MAP: dict[str, tuple[str, ...]] = {
    "gluten": (
        "gluten", "wheat", "maida", "atta", "barley", "rye",
        "oats", "oat", "semolina", "suji", "sooji", "malt",
    ),
    "milk": (
        "milk", "mik", "milk solids", "skimmed milk", "whey",
        "casein", "butter", "ghee", "cheese", "milk cream",
        "dairy cream", "fresh cream", "cream powder", "lactose",
        "curd", "paneer", "dairy",
    ),
    "egg": ("egg", "eggs", "albumen", "egg powder"),
    "peanuts_tree_nuts": (
        "peanut", "peanuts", "groundnut", "groundnuts",
        "almond", "almonds", "cashew", "cashews", "walnut",
        "walnuts", "pistachio", "pistachios", "hazelnut",
        "hazelnuts", "pecan", "pecans", "tree nut", "tree nuts",
        "nuts",
    ),
    "soy": (
        "soy", "soya", "soybean", "soybeans",
        "soy lecithin", "soya lecithin", "e322", "e-322",
    ),
    "fish": (
        "fish", "anchovy", "anchovies", "tuna",
        "fish oil", "salmon", "sardine", "sardines",
    ),
    "crustaceans": (
        "crustacean", "crustaceans", "shrimp",
        "prawn", "prawns", "crab", "lobster",
    ),
    "sulphites": (
        "sulphite", "sulphites", "sulfite", "sulfites",
        "metabisulphite", "metabisulfite",
        "sulphur dioxide", "sulfur dioxide",
        "e220", "e221", "e222", "e223", "e224",
        "e225", "e226", "e227", "e228",
    ),
}


def map_text_to_fssai(text: str) -> list[str]:
    """Map text to India's 8 mandatory FSSAI allergen categories."""
    if not text:
        return []

    low = text.lower()
    found: list[str] = []

    for category, keywords in FSSAI_ALLERGEN_MAP.items():
        for keyword in keywords:
            pattern = rf"(?<![a-z0-9]){re.escape(keyword)}(?![a-z0-9])"

            if re.search(pattern, low):
                if category not in found:
                    found.append(category)
                break

    # Fuzzy fallback for OCR-typoed allergen words (e.g. WHEAI -> wheat, SULPHITTE -> sulphites)
    words = [w for w in re.findall(r"[a-z]+", low) if len(w) >= 5]
    if words:
        for category, keywords in FSSAI_ALLERGEN_MAP.items():
            if category in found:
                continue
            single_words = [kw for kw in keywords if " " not in kw and len(kw) >= 5]
            if any(
                w[0] == kw[0] and abs(len(w) - len(kw)) <= 2 and SequenceMatcher(None, w, kw).ratio() >= 0.80
                for w in words
                for kw in single_words
            ):
                found.append(category)

    return found


def map_tags_to_fssai(tags: list[str] | str | None) -> list[str]:
    """Normalize allergen tags to FSSAI categories."""
    if not tags:
        return []

    if isinstance(tags, str):
        parts = [
            part.strip()
            for part in re.split(r"[,;|]+", tags)
            if part.strip()
        ]
    else:
        parts = [
            str(tag).strip()
            for tag in tags
            if str(tag).strip()
        ]

    found: list[str] = []

    for part in parts:
        cleaned = (
            re.sub(r"^[a-z]{2,3}:", "", part.lower())
            .replace("-", " ")
            .strip()
        )

        for category in map_text_to_fssai(cleaned):
            if category not in found:
                found.append(category)

    return found


def _split_merged_words(text: str) -> str:
    """Separate common merged words in OCR output."""
    result = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    result = re.sub(
        r"(?<=[a-z])(?:and|or)(?=[A-Z])",
        " and ",
        result,
    )
    return result


def _remove_negated_allergen_claims(text: str) -> str:
    """Remove allergen names used in explicit negative claims."""

    patterns = (
        r"\bfree\s+from\b[^.;\n]*",
        r"\bcontains\s+no\b[^.;\n]*",
        r"\bno\s+added\b[^.;\n]*",
        (
            r"\b(?:gluten|dairy|milk|egg|nut|nuts|soy|soya|"
            r"wheat|fish|shellfish|sulphite|sulfite)"
            r"\s*-\s*free\b"
        ),
        (
            r"\b(?:gluten|dairy|milk|egg|nut|nuts|soy|soya|"
            r"wheat|fish|shellfish|sulphite|sulfite)"
            r"\s+free\b"
        ),
    )

    cleaned = text

    for pattern in patterns:
        cleaned = re.sub(
            pattern,
            " ",
            cleaned,
            flags=re.IGNORECASE,
        )

    return cleaned


def extract_fssai_allergens(
    ocr_lines: list[dict[str, Any]],
) -> dict[str, list[str]]:
    """
    Extract declared, trace, and ingredient-inferred allergens.

    Negative claims are excluded. An ingredient allergen remains
    ingredient-inferred even when it also appears in a trace warning.
    """

    declared: list[str] = []
    traces: list[str] = []
    inferred: list[str] = []

    raw_lines: list[str] = []

    for item in ocr_lines:
        if isinstance(item, dict):
            raw_lines.append(str(item.get("text") or ""))
        elif isinstance(item, str):
            raw_lines.append(item)

    full_text = _split_merged_words(" ".join(raw_lines))

    positive_lines = [
        _remove_negated_allergen_claims(
            _split_merged_words(line)
        )
        for line in raw_lines
    ]

    positive_text = " ".join(positive_lines)

    # Detect allergens explicitly listed in "May contain" statements.
    for match in re.finditer(
        r"(?:ma[yi/]\s*cont[aei]{1,2}ns?"
        r"(?:\s+traces\s+of)?|traces\s+of)"
        r"\s*:?\s*([^.;\n]+)",
        positive_text,
        flags=re.IGNORECASE,
    ):
        for category in map_text_to_fssai(match.group(1)):
            if category not in traces:
                traces.append(category)

    # Detect allergens explicitly declared on the packaging.
    for match in re.finditer(
        r"(?<!may\s)(?<!ma/\s)"
        r"(?:allergen\s+advice|allergens?|"
        r"(?:co)?nt[aei]{1,2}ns)"
        r"\s*:?\s*([^.;\n]+)",
        positive_text,
        flags=re.IGNORECASE,
    ):
        for category in map_text_to_fssai(match.group(1)):
            if category not in declared:
                declared.append(category)

    # Identify allergens specifically mentioned in ingredient sections.
    ingredient_text = " ".join(
        line
        for line in positive_lines
        if re.search(r"\b(?:i?ngred[iea]{1,2}nts?|hgvdents?)\b", line, re.IGNORECASE)
    )

    ingredient_categories = map_text_to_fssai(ingredient_text)
    all_positive_categories = map_text_to_fssai(positive_text)

    # Preserve ingredient evidence even if the same allergen is also
    # mentioned in a "May contain" warning.
    for category in all_positive_categories:
        if (
            category not in declared
            and category not in traces
            and category not in inferred
        ):
            inferred.append(category)

    for category in ingredient_categories:
        if category not in declared and category not in inferred:
            inferred.append(category)

    return {
        "declared_allergens": declared,
        "trace_allergens": traces,
        "inferred_from_ingredients": inferred,
    }
