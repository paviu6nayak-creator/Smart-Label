"""Rule-based OCR text extraction engine for Smart Label (Prompt 6 / 6A)."""

from __future__ import annotations

import re
from typing import Any

from rapidfuzz import fuzz

<<<<<<< HEAD
from backend.app.services.allergen_engine import extract_fssai_allergens
=======
from backend.app.services.allergen_engine import (
    extract_fssai_allergens,
    extract_ingredients_section,
)
>>>>>>> tejas-smart-label

LOW_CONFIDENCE_THRESHOLD = 0.55
MIN_READABLE_TOKENS = 5

NUTRITION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "sugars_g": ("total sugars", "sugars", "sugar", "of which sugar"),
    "carbohydrates_g": ("carbohydrates", "carbohydrate", "total carbohydrate", "carbs"),
    "fat_g": ("total fat", "fat"),
    "protein_g": ("proteins", "protein"),
    "energy_kcal": ("energy", "calories", "kcal"),
    "sodium_mg": ("sodium",),
}

MONTH_MAP = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}


def _count_readable_tokens(ocr_lines: list[dict[str, Any]]) -> int:
    tokens = 0
    for item in ocr_lines:
        txt = str(item.get("text") or "")
        tokens += len(re.findall(r"[A-Za-z0-9]{2,}", txt))
    return tokens


def group_ocr_into_rows(ocr_lines: list[dict[str, Any]]) -> list[str]:
    """Group OCR boxes sharing a similar vertical y-center into visual rows, sorted left-to-right."""
    items_with_geom: list[tuple[float, float, float, str]] = []
    heights: list[float] = []

    for item in ocr_lines:
        txt = str(item.get("text") or "").strip()
        if not txt:
            continue
        box = item.get("box") or []
        if box and len(box[0]) >= 2:
            ys = [float(pt[1]) for pt in box if len(pt) >= 2]
            xs = [float(pt[0]) for pt in box if len(pt) >= 2]
            y_min, y_max = min(ys), max(ys)
            y_center = 0.5 * (y_min + y_max)
            x_min = min(xs)
            h = max(1.0, y_max - y_min)
            heights.append(h)
            items_with_geom.append((y_center, x_min, h, txt))
        else:
            items_with_geom.append((float(len(items_with_geom) * 30), 0.0, 20.0, txt))

    if not items_with_geom:
        return []

    items_with_geom.sort(key=lambda t: (t[0], t[1]))
    heights_sorted = sorted(heights)
    median_h = heights_sorted[len(heights_sorted) // 2] if heights_sorted else 20.0
    # Tight vertical tolerance (0.45 * median_h, min 5px) prevents adjacent table rows from merging
    y_tol = max(5.0, 0.45 * median_h)

    rows: list[list[tuple[float, float, str]]] = []
    current_row: list[tuple[float, float, str]] = []
    current_y = items_with_geom[0][0]

    for y_c, x_m, _h, txt in items_with_geom:
        if not current_row or abs(y_c - current_y) <= y_tol:
            current_row.append((y_c, x_m, txt))
            current_y = sum(r[0] for r in current_row) / len(current_row)
        else:
            current_row.sort(key=lambda r: r[1])
            rows.append(current_row)
            current_row = [(y_c, x_m, txt)]
            current_y = y_c

    if current_row:
        current_row.sort(key=lambda r: r[1])
        rows.append(current_row)

    return [" ".join(r[2] for r in row) for row in rows]


def _normalize_date_str(raw: str) -> str:
    s = raw.strip()
    m = re.search(r"\b(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{2,4})\b", s)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2000
        if 1 <= mo <= 12 and 1 <= d <= 31 and 2015 <= y <= 2040:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    m_dmy_txt = re.search(r"\b(\d{1,2})\s*[-/ ]?\s*([A-Za-z]{3,4})\s*[-/ ]?\s*(\d{2,4})\b", s)
    if m_dmy_txt and m_dmy_txt.group(2).lower() in MONTH_MAP:
        d = int(m_dmy_txt.group(1))
        mo = MONTH_MAP[m_dmy_txt.group(2).lower()]
        y = int(m_dmy_txt.group(3))
        if y < 100:
            y += 2000
        if 1 <= d <= 31 and 2015 <= y <= 2040:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    m_txt = re.search(r"\b([A-Za-z]{3,4})\s*[-/ ]?\s*(\d{2,4})\b", s)
    if m_txt and m_txt.group(1).lower() in MONTH_MAP:
        mo = MONTH_MAP[m_txt.group(1).lower()]
        y = int(m_txt.group(2))
        if y < 100:
            y += 2000
        if 2015 <= y <= 2040:
            return f"{y:04d}-{mo:02d}-01"
    m_my = re.search(r"\b(\d{1,2})\s*[/-]\s*(\d{2,4})\b", s)
    if m_my:
        mo, y = int(m_my.group(1)), int(m_my.group(2))
        if y < 100:
            y += 2000
        if 1 <= mo <= 12 and 2015 <= y <= 2040:
            return f"{y:04d}-{mo:02d}-01"
    return ""


def _extract_mrp(rows_text: list[str]) -> float | None:
    joined = " | ".join(rows_text)
    patterns = [
        r"\b(?:M\.?R\.?P\.?|MRP)\s*(?:\([^)]*\))?\s*(?:in\s*[₹Rs.]*)?\s*[:₹Rs.x\-\s]*([0-9]+(?:\.[0-9]{1,2})?)",
        r"(?:Incl\.?\s*of\s*all\s*taxes)\s*[:₹Rs.\-\s]*([0-9]+(?:\.[0-9]{1,2})?)",
        # Require non-letter before Rs./₹ so "SUGARS 9.89" never matches as "Rs 9.89"
        r"(?:^|[^a-zA-Z])(?:₹|Rs\.?)\s*([0-9]+(?:\.[0-9]{1,2})?)(?!\s*/)",
    ]
    for pat in patterns:
        for m in re.finditer(pat, joined, flags=re.IGNORECASE):
            val = float(m.group(1))
            if 1.0 <= val <= 50000.0:
                return val
    return None


def _extract_net_content(rows_text: list[str]) -> str:
    joined = " | ".join(rows_text)
    m_ctx = re.search(
        r"(?:net\s*(?:wt\.?|weight|quantity|qty\.?|content|vol\.?))\s*[:\-]?\s*([0-9]+(?:\.[0-9]+)?)\s*(kg|gm|g|ml|ltr|l)\b",
        joined,
        flags=re.IGNORECASE,
    )
    if m_ctx:
        val, unit = m_ctx.group(1), m_ctx.group(2).lower()
        unit = {"gm": "g", "ltr": "l"}.get(unit, unit)
        return f"{val} {unit}"
    return ""


def _extract_dates(rows_text: list[str]) -> tuple[str, str]:
    mfg_date = ""
    expiry_date = ""
    for i, line in enumerate(rows_text):
        window = line + (" " + rows_text[i + 1] if i + 1 < len(rows_text) else "")
        if not mfg_date and re.search(
            r"\b(?:MFD|MFG|PKD|PACKED|DATE\s+OF\s+PKG|MANUFACTURING)\b", line, re.IGNORECASE
        ):
            mfg_date = _normalize_date_str(window)
        if not expiry_date and re.search(
            r"\b(?:EXP|EXPIRY|USE\s*BY|BEST\s*BEFORE)\b", line, re.IGNORECASE
        ):
            expiry_date = _normalize_date_str(window)
    return mfg_date, expiry_date


<<<<<<< HEAD
def extract_barcode_from_ocr(rows_text: list[str]) -> str | None:
    """Detect an 8- or 13-digit EAN/UPC barcode from OCR text (preferring Indian 890... codes)."""
    joined = " ".join(rows_text)
    candidates = re.findall(r"\b(890\d{5}|\d{13})\b", joined)
    for c in candidates:
        if c.startswith("890"):
            return c
    return candidates[0] if candidates else None


def _match_nutrition_key(line: str) -> tuple[str, int] | None:
    """Fuzzy-match an OCR row against nutrition field keywords; return (key, match_end_idx)."""
    # Do not match nutrition keys inside an Ingredients list line (e.g. "INGREDIENTS: ... SUGAR ...")
    if re.search(r"\bingredients?\b|^\s*ngredients\s*:", line, flags=re.IGNORECASE):
        return None
    cleaned = re.sub(r"[^a-zA-Z\s]", " ", line).lower().strip()
    if len(cleaned) < 3:
        return None
    tokens = [t for t in cleaned.split() if len(t) >= 3]
    if not tokens:
        return None
    best_key: str | None = None
    best_kw = ""
    best_score = 0.0
    for key, keywords in NUTRITION_KEYWORDS.items():
        for kw in keywords:
            kw_last = kw.split()[-1]
            # Require at least one actual word token in the line to resemble the nutrient word
            tok_score = max(fuzz.ratio(kw_last, tok) for tok in tokens)
            if tok_score < 68.0:
                continue
            score = max(fuzz.partial_ratio(kw, cleaned), fuzz.ratio(kw, cleaned), tok_score)
            min_thresh = 80.0 if len(kw) <= 4 else 72.0
            if score >= min_thresh and score > best_score:
                best_score = score
                best_key = key
                best_kw = kw
    if not best_key:
        return None

    end_idx = 0
    for tok_m in re.finditer(r"[A-Za-z]{3,}", line):
        if fuzz.ratio(best_kw.split()[-1], tok_m.group(0).lower()) >= 65.0:
            end_idx = tok_m.end()
            break
    return best_key, end_idx
=======

def extract_barcode_from_ocr(rows_text: list[str]) -> str | None:
    """Detect valid EAN-8, UPC-A and EAN-13 barcodes from OCR text."""

    joined = " ".join(rows_text)

    # Find possible 8, 12 or 13 digit barcode candidates.
    candidates = re.findall(
        r"(?<!\d)(\d{8}|\d{12}|\d{13})(?!\d)",
        joined,
    )

    def is_valid_gtin(code: str) -> bool:
        """Validate barcode using the GS1 check-digit algorithm."""

        digits = [int(digit) for digit in code]

        check_digit = digits[-1]
        data_digits = digits[:-1]

        total = 0

        # Apply alternating weights from right to left.
        for position, digit in enumerate(reversed(data_digits)):
            weight = 3 if position % 2 == 0 else 1
            total += digit * weight

        calculated_check_digit = (10 - (total % 10)) % 10

        return calculated_check_digit == check_digit

    valid_candidates = []

    for code in candidates:
        if is_valid_gtin(code) and code not in valid_candidates:
            valid_candidates.append(code)

    # Prefer Indian GS1 codes beginning with 890.
    for code in valid_candidates:
        if code.startswith("890"):
            return code

    return valid_candidates[0] if valid_candidates else None




def _match_nutrition_key(line: str) -> tuple[str, int] | None:
    """Fuzzy-match nutrition labels while ignoring subcategories."""

    cleaned = line.lower().strip()

    # Ignore added sugars.
    if re.search(r"\badded\b", cleaned) and re.search(r"sug|sog", cleaned):
        return None

    # Ignore saturated and trans fat.
    if re.search(r"\b(saturated|trans)\b", cleaned):
        return None

    # Ignore ingredients.
    if re.search(r"\bingredients?\b", cleaned):
        return None

    cleaned_words = re.sub(r"[^a-z\s]", " ", cleaned).split()

    if not cleaned_words:
        return None

    patterns = [
        ("sugars_g", ("sugars", "sugar")),
        ("carbohydrates_g", ("carbohydrates", "carbohydrate", "carbs")),
        ("fat_g", ("total fat", "fat")),
        ("protein_g", ("protein", "proteins")),
        ("energy_kcal", ("energy", "calories", "kcal")),
        ("sodium_mg", ("sodium",)),
    ]

    for key, keywords in patterns:
        for keyword in keywords:
            keyword_words = keyword.split()

            if len(keyword_words) == 1:
                score = max(
                    fuzz.ratio(keyword, word)
                    for word in cleaned_words
                )
            else:
                score = fuzz.partial_ratio(keyword, cleaned)

            if score >= 78:
                match = re.search(re.escape(keyword.split()[-1]), cleaned)
                if match:
                    return key, match.end()

    return None

>>>>>>> tejas-smart-label


def _parse_nutrition_number(token_text: str, field_key: str) -> dict[str, Any] | None:
    """Parse numeric value with OCR 'g'->'9' unit repair and physiological sanity checks."""
    cleaned_text = re.sub(
        r"\b(?:per|rda\s+per)\s*\d+(?:\.\d+)?\s*(?:g|gm|ml)?\b",
        " ",
        token_text,
        flags=re.IGNORECASE,
    )
    for m in re.finditer(r"([0-9]+(?:\.[0-9]+)?)\s*(kcal|mg|gm|g|%)?", cleaned_text, flags=re.IGNORECASE):
        raw_num = m.group(1)
        unit = (m.group(2) or "").lower()
        if unit == "%":
            continue
        val = float(raw_num)

        if field_key in {"sugars_g", "carbohydrates_g", "fat_g", "protein_g"}:
            if val > 100.0:
                return {"value": None, "raw": raw_num, "status": "uncertain"}

            if not unit and raw_num.endswith("9"):
                if re.fullmatch(r"\d+\.\d9", raw_num):
                    return {"value": float(raw_num[:-1]), "raw": raw_num, "status": "unit_repaired"}
                if re.fullmatch(r"09", raw_num):
                    return {"value": 0.0, "raw": raw_num, "status": "unit_repaired"}

            return {"value": val, "raw": raw_num, "status": "ok"}

        if field_key == "energy_kcal":
            if 0.0 <= val <= 950.0:
                return {"value": val, "raw": raw_num, "status": "ok"}
            return {"value": None, "raw": raw_num, "status": "uncertain"}

        if field_key == "sodium_mg":
            if 0.0 <= val <= 40000.0:
                return {"value": val, "raw": raw_num, "status": "ok"}
            return {"value": None, "raw": raw_num, "status": "uncertain"}

    return None


_ADDED_SUGAR = re.compile(r"(?:of\s+which\s+)?\badded\s*sugars?\b.*?(?=\btotal\b|$)", re.IGNORECASE)


<<<<<<< HEAD
def _extract_nutrition(rows_text: list[str]) -> tuple[dict[str, float | None], dict[str, dict[str, Any]]]:
    nutrition: dict[str, float | None] = {
        "sugars_g": None,
        "carbohydrates_g": None,
        "fat_g": None,
        "protein_g": None,
        "energy_kcal": None,
        "sodium_mg": None,
    }
    diagnostics: dict[str, dict[str, Any]] = {}

    # Drop "added sugars" entries (label and value) so they are never read as total sugars.
    rows_text = [_ADDED_SUGAR.sub(" ", row).strip() for row in rows_text]

    for i, line in enumerate(rows_text):
        matched = _match_nutrition_key(line)
        if not matched:
            continue
        key, kw_end = matched
        if key in diagnostics:
            continue
        candidates = [line[kw_end:] if kw_end < len(line) else line]
        if i + 1 < len(rows_text):
            candidates.append(rows_text[i + 1])
        if i - 1 >= 0:
            candidates.append(rows_text[i - 1])

        for cand in candidates:
            parsed = _parse_nutrition_number(cand, key)
            if parsed is not None:
                nutrition[key] = parsed["value"]
                diagnostics[key] = parsed
                break

    return nutrition, diagnostics


def extract_fields(ocr_lines: list[dict[str, Any]]) -> dict[str, Any]:
    """Extract Legal Metrology, Nutrition, Barcode, and FSSAI Allergens from OCR lines."""
    confs = [float(item.get("confidence", 0.0)) for item in ocr_lines]
=======


def _extract_nutrition(
    rows_text: list[str],
) -> tuple[dict[str, float | None], dict[str, dict[str, Any]]]:

    fields = [
        "sugars_g",
        "carbohydrates_g",
        "fat_g",
        "protein_g",
        "energy_kcal",
        "sodium_mg",
    ]

    per_serving = {key: None for key in fields}
    per_container = {key: None for key in fields}
    diagnostics: dict[str, dict[str, Any]] = {}

    joined = " ".join(rows_text)

    # Detect serving size, for example: Serving size 1/2 cup (130g)
    serving_match = re.search(
        r"serving\s+size.*?\(\s*(\d+(?:\.\d+)?)\s*g\s*\)",
        joined,
        re.IGNORECASE,
    )

    serving_size_g = (
        float(serving_match.group(1)) if serving_match else None
    )

    # Determine whether the label explicitly identifies two columns.
    has_two_columns = bool(
        re.search(r"per\s+serving.*?per\s+container", joined, re.IGNORECASE)
    )

    # Identify each nutrition row.
    patterns = {
        "energy_kcal": r"\b(?:calories|energy)\b",
        "fat_g": r"\btotal\s+fat\b",
        "carbohydrates_g": r"\btotal\s+carbohydrate\b|\bcarbohydrates?\b",
        "sugars_g": r"\btotal\s+sugars?\b",
        "protein_g": r"\bprotein\b",
        "sodium_mg": r"\bsodium\b",
    }

    for line in rows_text:

        # Ignore added sugar, saturated fat and trans fat rows.
        if re.search(
            r"added\s+sugars?|saturated\s+fat|trans\s+fat",
            line,
            re.IGNORECASE,
        ):
            continue

        for key, pattern in patterns.items():

            match = re.search(pattern, line, re.IGNORECASE)

            if not match:
                continue

            remainder = line[match.end():]

            # Extract numbers with units, ignoring percentages.
            values = []

            
            number_pattern = (
                r"(\d+(?:\.\d+)?)\s*"
                r"(kcal|mg|gm|g|mcg)?\s*(%)?"
            )

            for number_match in re.finditer(
                number_pattern,
                remainder,
                re.IGNORECASE,
            ):
                value = float(number_match.group(1))
                unit = (number_match.group(2) or "").lower()
                is_percentage = bool(number_match.group(3))

                # Ignore % Daily Value numbers.
                if is_percentage:
                    continue

                if key == "energy_kcal" and value > 950:
                    continue

                if key == "sodium_mg" and value > 40000:
                    continue

                if key not in {"energy_kcal", "sodium_mg"} and value > 100:
                    continue

                values.append(value)


            if not values:
                continue

            # First number is per serving; second is per container.
            per_serving[key] = values[0]
            diagnostics[key] = {
                "value": values[0],
                "raw": remainder.strip(),
                "status": "ok",
                "basis": "per_serving",
            }

            if has_two_columns and len(values) >= 2:
                per_container[key] = values[1]

    # Calculate per 100g only when serving size and column basis are known.
    per_100g = {key: None for key in fields}

    if serving_size_g and serving_size_g > 0 and has_two_columns:
        for key, value in per_serving.items():
            if value is not None:
                per_100g[key] = round(
                    value * 100 / serving_size_g, 2
                )

    return {
        "serving_size_g": serving_size_g,
        "per_serving": per_serving,
        "per_container": per_container,
        "per_100g": per_100g,
        "has_two_columns": has_two_columns,
    }, diagnostics




def extract_fields(ocr_lines: list[dict[str, Any]]) -> dict[str, Any]:
    confs = [
        float(item.get("confidence", 0.0))
        for item in ocr_lines
    ]

>>>>>>> tejas-smart-label
    mean_conf = sum(confs) / len(confs) if confs else 0.0
    token_count = _count_readable_tokens(ocr_lines)

    ocr_quality = (
        "low_confidence_retake"
<<<<<<< HEAD
        if (mean_conf < LOW_CONFIDENCE_THRESHOLD or token_count < MIN_READABLE_TOKENS)
=======
        if (
            mean_conf < LOW_CONFIDENCE_THRESHOLD
            or token_count < MIN_READABLE_TOKENS
        )
>>>>>>> tejas-smart-label
        else "ok"
    )

    rows_text = group_ocr_into_rows(ocr_lines)
<<<<<<< HEAD
=======

>>>>>>> tejas-smart-label
    mrp = _extract_mrp(rows_text)
    mfg_date, expiry_date = _extract_dates(rows_text)
    net_content = _extract_net_content(rows_text)
    barcode = extract_barcode_from_ocr(rows_text)
<<<<<<< HEAD
    nutrition, nutrition_diagnostics = _extract_nutrition(rows_text)
    allergens = extract_fssai_allergens(ocr_lines)

    return {
        "ocr_quality": ocr_quality,
        "mean_confidence": round(mean_conf, 4),
        "readable_tokens": token_count,
        "barcode": barcode,
=======

    nutrition_data, nutrition_diagnostics = _extract_nutrition(rows_text)

    ingredients_text = extract_ingredients_section(rows_text)

    allergens = extract_fssai_allergens(
        ocr_lines,
        ingredients_text,
    )
    return {
    "ingredients_text": ingredients_text,
    "ocr_quality": ocr_quality,
        "mean_confidence": round(mean_conf, 4),
        "readable_tokens": token_count,
        "barcode": barcode,

>>>>>>> tejas-smart-label
        "legal_metrology": {
            "mrp": mrp,
            "mfg_date": mfg_date,
            "expiry_date": expiry_date,
            "net_content": net_content,
        },
<<<<<<< HEAD
        "nutrition_per_100g": nutrition,
        "nutrition_diagnostics": nutrition_diagnostics,
=======

        # Keep this key for compatibility with router.py and validator.py.
        "nutrition_per_100g": nutrition_data["per_100g"],

        # New nutrition information.
        "nutrition_per_serving": nutrition_data["per_serving"],
        "nutrition_per_container": nutrition_data["per_container"],
        "serving_size_g": nutrition_data["serving_size_g"],

        "nutrition_diagnostics": nutrition_diagnostics,
        "ocr_rows": rows_text,
>>>>>>> tejas-smart-label
        "allergens": allergens,
    }
