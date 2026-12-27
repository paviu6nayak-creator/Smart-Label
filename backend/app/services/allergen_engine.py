"""FSSAI 8-category mandatory allergen engine for Smart Label."""

from __future__ import annotations

import re
from typing import Any

# India's 8 mandatory FSSAI allergen categories and their matching keywords.
# Note: bare "cream" is excluded from general inference to avoid false alarms on
# cosmetics ("CC Cream"), colors ("cream accents"), and serving suggestions ("ice cream").
FSSAI_ALLERGEN_MAP: dict[str, tuple[str, ...]] = {
    "gluten": (
        "gluten",
        "wheat",
        "maida",
        "atta",
        "barley",
        "rye",
        "oats",
        "oat",
        "semolina",
        "suji",
        "sooji",
        "malt",
    ),
    "milk": (
        "milk",
        "mik",  # common OCR typo for milk
        "milk solids",
        "skimmed milk",
        "whey",
        "casein",
        "butter",
        "ghee",
        "cheese",
        "milk cream",
        "dairy cream",
        "fresh cream",
        "cream powder",
        "lactose",
        "curd",
        "paneer",
        "dairy",
    ),
    "egg": (
        "egg",
        "eggs",
        "albumen",
        "egg powder",
    ),
    "peanuts_tree_nuts": (
        "peanut",
        "peanuts",
        "groundnut",
        "groundnuts",
        "almond",
        "almonds",
        "cashew",
        "cashews",
        "walnut",
        "walnuts",
        "pistachio",
        "pistachios",
        "hazelnut",
        "hazelnuts",
        "pecan",
        "pecans",
        "tree nut",
        "tree nuts",
        "nuts",
    ),
    "soy": (
        "soy",
        "soya",
        "soybean",
        "soybeans",
        "soy lecithin",
        "soya lecithin",
        "e322",
        "e-322",
    ),
    "fish": (
        "fish",
        "anchovy",
        "anchovies",
        "tuna",
        "fish oil",
        "salmon",
        "sardine",
        "sardines",
    ),
    "crustaceans": (
        "crustacean",
        "crustaceans",
        "shrimp",
        "prawn",
        "prawns",
        "crab",
        "lobster",
    ),
    "sulphites": (
        "sulphite",
        "sulphites",
        "sulfite",
        "sulfites",
        "metabisulphite",
        "metabisulfite",
        "sulphur dioxide",
        "sulfur dioxide",
        "e220",
        "e221",
        "e222",
        "e223",
        "e224",
        "e225",
        "e226",
        "e227",
        "e228",
    ),
}


def map_text_to_fssai(text: str) -> list[str]:
    """Map free text or ingredient string to India's 8 mandatory FSSAI allergen categories."""
    if not text:
        return []
    low = text.lower()
    found: list[str] = []
    for category, keywords in FSSAI_ALLERGEN_MAP.items():
        for kw in keywords:
            if re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", low):
                if category not in found:
                    found.append(category)
                break
    return found


def map_tags_to_fssai(tags: list[str] | str | None) -> list[str]:
    """Normalize a list or comma-separated string of allergen tags to the 8 FSSAI categories."""
    if not tags:
        return []
    if isinstance(tags, str):
        parts = [p.strip() for p in re.split(r"[,;|]+", tags) if p.strip()]
    else:
        parts = [str(t).strip() for t in tags if str(t).strip()]

    found: list[str] = []
    for part in parts:
        cleaned = re.sub(r"^[a-z]{2,3}:", "", part.lower()).replace("-", " ").strip()
        for cat in map_text_to_fssai(cleaned):
            if cat not in found:
                found.append(cat)
    return found


def _split_merged_words(text: str) -> str:
    """Insert spaces around common merged allergen words (e.g. 'MaycontainWheat,MiMustard')."""
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    s = re.sub(r"(?<=[a-z])(?:and|or)(?=[A-Z])", " and ", s)
    return s


_TERMS = sorted({kw for kws in FSSAI_ALLERGEN_MAP.values() for kw in kws} | {"nut", "tree nut"}, key=len, reverse=True)
_TERM = r"(?:" + "|".join(re.escape(t) for t in _TERMS) + r")(?![a-z0-9])"
_SEP = r"(?:\s*(?:,|&|/)\s*(?:(?:and|or|nor)\s+)?|\s+(?:and|or|nor)\s+)"
_LIST = rf"{_TERM}(?:{_SEP}{_TERM})*"

# "gluten free", "milk & egg free" (but not "free range" or "free fatty acids")
_FREE_SUFFIX = re.compile(rf"(?<![a-z0-9]){_LIST}[\s-]*free\b(?![\s-]*(?:range|fatty))", re.IGNORECASE)
# "contains no nuts", "free from milk and soy", "no added milk"
_NEGATED_PREFIX = re.compile(
    rf"(?:\b(?:contains?\s+no|free\s+(?:from|of)|does\s+not\s+contain|without|no\s+added)|^\s*no)\s+{_LIST}",
    re.IGNORECASE,
)
# The allergen list of a "may contain" statement, including common non-FSSAI items in between
_TRACE_ITEM = rf"(?:{_TERM}|mustard|sesame|celery)"
_TRACE_PHRASE = re.compile(
    rf"(?:ma[yi/]\s*cont[aei]{{1,2}}ns?(?:\s+traces\s+of)?|traces\s+of)\s*:?\s*{_TRACE_ITEM}(?:{_SEP}(?:(?!in\b|is\b)[a-z]{{1,2}}\s+)?{_TRACE_ITEM})*",
    re.IGNORECASE,
)


def _strip_negations(line: str) -> str:
    """Remove "X free" / "contains no X" claims from one OCR line.

    Works line by line so that an unrelated "Free ..." on the next line never hides an allergen.
    """
    return _NEGATED_PREFIX.sub(" . ", _FREE_SUFFIX.sub(" . ", line))


def extract_fssai_allergens(ocr_lines: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Extract declared, trace, and ingredient-inferred FSSAI allergens from OCR lines."""
    declared: list[str] = []
    traces: list[str] = []
    inferred: list[str] = []

    full_text = " ".join(
        _strip_negations(_split_merged_words(str(item.get("text") or ""))) for item in ocr_lines
    )

    # 1. Explicit "May contain" / "Traces" statements (tolerating missing space & OCR typos like Ma/ Contain)
    for m in re.finditer(
        r"(?:ma[yi/]\s*cont[aei]{1,2}ns?(?:\s+traces\s+of)?|traces\s+of)\s*:?\s*([^.;\n]+)",
        full_text,
        flags=re.IGNORECASE,
    ):
        for cat in map_text_to_fssai(m.group(1)):
            if cat not in traces:
                traces.append(cat)

    # 2. Explicit "Contains:" / "Allergen advice:" statements (tolerating OCR typos like Contans, ntains)
    for m in re.finditer(
        r"(?<!may\s)(?<!ma/\s)(?:allergen\s+advice|allergens?|(?:co)?nt[aei]{1,2}ns)\s*:?\s*([^.;\n]+)",
        full_text,
        flags=re.IGNORECASE,
    ):
        clause = m.group(1)
        for cat in map_text_to_fssai(clause):
            if cat not in declared:
                declared.append(cat)

    # 3. Ingredient-inferred allergens across all OCR text
    # "May contain" lists are removed first, so a real ingredient is still reported
    # even when the same allergen also appears in a trace statement.
    for cat in map_text_to_fssai(_TRACE_PHRASE.sub(" . ", full_text)):
        if cat not in declared and cat not in inferred:
            inferred.append(cat)

    return {
        "declared_allergens": declared,
        "trace_allergens": traces,
        "inferred_from_ingredients": inferred,
    }
