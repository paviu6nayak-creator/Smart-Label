"""Evidence-based OCR extraction engine for Smart Label."""

from __future__ import annotations

import calendar
import re
from datetime import date, timedelta
from typing import Any

from rapidfuzz import fuzz

from backend.app.services.allergen_engine import extract_fssai_allergens


LOW_CONFIDENCE_THRESHOLD = 0.55
MIN_READABLE_TOKENS = 5

NUTRITION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "sugars_g": (
        "total sugars",
        "of which sugars",
        "of which sugar",
        "added sugars",
        "sugars",
        "sugar",
    ),
    "carbohydrates_g": (
        "total carbohydrates",
        "carbohydrates",
        "carbohydrate",
        "carbs",
    ),
    "fat_g": ("total fat", "fat"),
    "protein_g": ("proteins", "protein"),
    "energy_kcal": ("energy", "calories"),
    "sodium_mg": ("sodium",),
}

MONTH_MAP = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "sept": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}


def _count_readable_tokens(
    ocr_lines: list[dict[str, Any]],
) -> int:
    return sum(
        len(
            re.findall(
                r"[A-Za-z0-9]{2,}",
                str(item.get("text") or ""),
            )
        )
        for item in ocr_lines
    )


def _get_box(
    item: dict[str, Any],
) -> tuple[float, float, float, float] | None:
    """Return left, top, right, bottom for a valid OCR polygon."""

    box = item.get("box") or []

    try:
        if len(box) < 4:
            return None

        xs = [float(point[0]) for point in box]
        ys = [float(point[1]) for point in box]

        return min(xs), min(ys), max(xs), max(ys)

    except (TypeError, ValueError, IndexError):
        return None


def group_ocr_into_rows(
    ocr_lines: list[dict[str, Any]],
) -> list[str]:
    """Group OCR boxes by vertical position and sort left to right."""

    items = []
    heights = []

    for index, item in enumerate(ocr_lines):
        text = str(item.get("text") or "").strip()

        if not text:
            continue

        bounds = _get_box(item)

        if bounds:
            left, top, right, bottom = bounds

            y = (top + bottom) / 2
            height = max(1.0, bottom - top)
            x = left

            heights.append(height)

        else:
            y = float(index * 30)
            height = 20.0
            x = 0.0

        items.append((y, x, height, text))

    if not items:
        return []

    items.sort(key=lambda item: (item[0], item[1]))

    median_height = (
        sorted(heights)[len(heights) // 2]
        if heights
        else 20.0
    )

    tolerance = max(5.0, 0.45 * median_height)

    rows: list[list[tuple[float, float, str]]] = []
    current: list[tuple[float, float, str]] = []

    current_y = items[0][0]

    for y, x, _, text in items:

        if not current or abs(y - current_y) <= tolerance:
            current.append((y, x, text))

            current_y = (
                sum(entry[0] for entry in current)
                / len(current)
            )

        else:
            current.sort(key=lambda entry: entry[1])
            rows.append(current)

            current = [(y, x, text)]
            current_y = y

    if current:
        current.sort(key=lambda entry: entry[1])
        rows.append(current)

    return [
        " ".join(entry[2] for entry in row)
        for row in rows
    ]


def _valid_date(
    year: int,
    month: int,
    day: int,
) -> str:

    try:
        parsed = date(year, month, day)

        if 2015 <= parsed.year <= 2040:
            return parsed.isoformat()

    except ValueError:
        pass

    return ""


def _normalize_date_str(raw: str) -> str:

    text = raw.strip()

    match = re.search(
        r"\b(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{2,4})\b",
        text,
    )

    if match:
        day, month, year = map(int, match.groups())

        if year < 100:
            year += 2000

        return _valid_date(year, month, day)

    match = re.search(
        r"\b(\d{1,2})\s*[-/ ]?\s*([A-Za-z]{3,4})\s*[-/ ]?\s*(\d{2,4})\b",
        text,
    )

    if match and match.group(2).lower() in MONTH_MAP:
        day = int(match.group(1))
        month = MONTH_MAP[match.group(2).lower()]
        year = int(match.group(3))

        if year < 100:
            year += 2000

        return _valid_date(year, month, day)

    match = re.search(
        r"\b([A-Za-z]{3,4})\s*[-/ ]?\s*(\d{2,4})\b",
        text,
    )

    if match and match.group(1).lower() in MONTH_MAP:
        month = MONTH_MAP[match.group(1).lower()]
        year = int(match.group(2))

        if year < 100:
            year += 2000

        return _valid_date(year, month, 1)

    match = re.search(
        r"\b(\d{1,2})\s*[/-]\s*(\d{2,4})\b",
        text,
    )

    if match:
        month, year = map(int, match.groups())

        if year < 100:
            year += 2000

        return _valid_date(year, month, 1)

    return ""


def _extract_mrp(
    rows_text: list[str],
) -> float | None:
    """Extract Indian MRP while handling multi-line splits, OCR-garbled ₹, and ignoring USP (/g, /ml)."""
    _USP_TAIL = r"(?!\d|\.)(?:\s*/-)?(?!\s*/(?!-)\s*(?:g|gm|kg|ml|l|litre|liter|unit|pc|pcs|n)\b|\s*per\b)"
    _HEADING = r"(?:\bM\.?\s*R\.?\s*P\.?(?![A-Za-z])|\bMax(?:imum)?\s*Retail\s*Price(?![A-Za-z]))"
    _INCL_TAX = r"(?:\(?\s*(?:in[cd]l(?:usive)?\.?\s*(?:of\s*)?all\s*tax(?:es)?|in\s*[₹Rs.INR]*)\s*\)?)?"
    _CURRENCY = r"(?:₹|Rs\.?|INR|[?FRZ¥~])?"

    same_line_patterns = [
        # e.g. MRP Rs. 45.00, M.R.P. (Incl. of all taxes) ₹ 45/-, Max Retail Price ? 45.50
        rf"{_HEADING}\s*{_INCL_TAX}\s*[:\-.x\s]*{_CURRENCY}\s*[:\-.x\s]*([0-9]+(?:\.[0-9]{{1,2}})?){_USP_TAIL}",
        # e.g. 99.00 (incl. of all taxes)
        rf"(?<!\d)([0-9]+(?:\.[0-9]{{1,2}})?){_USP_TAIL}\s*\(?\s*in[cd]l(?:usive)?\.?\s*(?:of\s*)?all\s*tax(?:es)?\b",
        # e.g. Incl. of all taxes: Rs 45/-
        rf"\bIn[cd]l(?:usive)?\.?\s*(?:of\s*)?all\s*tax(?:es)?\s*\)?\s*[:\-.]*\s*{_CURRENCY}\s*([0-9]+(?:\.[0-9]{{1,2}})?){_USP_TAIL}",
        # Standalone currency: ₹ 45.00, Rs 45/-, INR 45 (not preceded by USP / Unit Sale Price)
        rf"(?:^|[^a-zA-Z])(?:₹|Rs\.?|INR)\s*([0-9]+(?:\.[0-9]{{1,2}})?){_USP_TAIL}",
    ]

    def _valid_mrp(match: re.Match[str], line: str) -> float | None:
        prefix = line[: match.start()].lower()
        if re.search(r"(?:\busp\b|unit\s*sal[ei]ng?\s*price|unit\s*selling\s*price)\s*[:.\-]*\s*$", prefix):
            return None
        val = float(match.group(1))
        return val if 1.0 <= val <= 50000.0 else None

    # Pass 1: same-line matches (preferred so adjacent USP lines aren't grabbed first).
    for pattern in same_line_patterns:
        for row in rows_text:
            for match in re.finditer(pattern, row, flags=re.IGNORECASE):
                val = _valid_mrp(match, row)
                if val is not None:
                    return val

    # Pass 2: multi-line split (heading on row i, price on row i+1).
    for i in range(len(rows_text) - 1):
        head, nxt = rows_text[i], rows_text[i + 1]
        if re.search(rf"{_HEADING}|\bin[cd]l(?:usive)?\.?\s*(?:of\s*)?all\s*tax", head, flags=re.IGNORECASE):
            if re.search(r"\b(?:usp|unit\s*sal|per\s*(?:g|gm|kg|ml|l)\b)", nxt, flags=re.IGNORECASE):
                continue
            combined = f"{head} {nxt}"
            for pattern in same_line_patterns[:3]:
                for match in re.finditer(pattern, combined, flags=re.IGNORECASE):
                    val = _valid_mrp(match, combined)
                    if val is not None:
                        return val

    return None


def _extract_net_content(
    rows_text: list[str],
) -> str:
    """Only accept quantities explicitly associated with net-content labels."""

    joined = " | ".join(rows_text)

    patterns = [
        r"\bnet\s*(?:wt\.?|weight|quantity|qty\.?|content|vol\.?)"
        r"\s*[:,\-]?\s*([0-9]+(?:\.[0-9]+)?)\s*"
        r"(kg|gm|g|ml|ltr|l)\b",

        r"\bnet\s*(?:wt\.?|weight|quantity|qty\.?|content|vol\.?)"
        r"\s*[:,\-]?\s*(kg|gm|g|ml|ltr|l)\s*"
        r"([0-9]+(?:\.[0-9]+)?)\b",
    ]

    for pattern in patterns:

        match = re.search(
            pattern,
            joined,
            flags=re.IGNORECASE,
        )

        if not match:
            continue

        first, second = match.groups()

        if first.lower() in {
            "kg",
            "gm",
            "g",
            "ml",
            "ltr",
            "l",
        }:
            unit = first.lower()
            value = second

        else:
            value = first
            unit = second.lower()

        unit = {
            "gm": "g",
            "ltr": "l",
        }.get(unit, unit)

        return f"{value} {unit}"

    return ""


_MFG_DATE_HEADING = re.compile(
    r"\b(?:mfg|mfd|pkd|date\s+of\s+(?:manufacture|manufacturing|packing|packaging|pkg)"
    r"|manufacturing(?!\s+by)|manufactured(?!\s+by)|packed\s+on|packing\s+date"
    r"|packed(?!\s+by)|packaged(?!\s+by))\b",
    flags=re.IGNORECASE,
)
_EXPIRY_DATE_HEADING = re.compile(
    r"\b(?:exp|expiry|expires?|use\s*by|use\s*before|best\s*before)\b",
    flags=re.IGNORECASE,
)
_DATE_PLACEHOLDER = re.compile(
    r"\b(?:see\s+(?:bottom|below|back)|n\.?\s*a\.?|not\s+(?:available|applicable)|nil)\b",
    flags=re.IGNORECASE,
)
# A date on the following line is accepted only for a blank date heading. This
# prevents a following field (especially Use By) from supplying the wrong date.
_NEXT_DATE_FIELD = re.compile(
    r"\b(?:mfg|mfd|pkd|exp|expiry|expires?|use\s*by|use\s*before|best\s*before"
    r"|batch|lot|mrp|m\.r\.p|net\s*(?:wt|weight|qty|quantity)|ingredients?|nutrition"
    r"|contains|manufactured\s+by|marketed\s+by|packed\s+by|imported\s+by"
    r"|consumer|customer|fssai|lic|country\s+of\s+origin|store|storage)\b",
    flags=re.IGNORECASE,
)


def _date_from_heading(rows_text: list[str], index: int, heading: re.Match[str]) -> str:
    """Read a date after a heading without crossing into another label field."""
    line = rows_text[index]
    remainder = line[heading.end() :]
    next_field = _NEXT_DATE_FIELD.search(remainder)
    if next_field:
        remainder = remainder[: next_field.start()]
    value = _normalize_date_str(remainder)
    if value:
        return value
    # Another field on this same row owns the following text; never borrow its
    # date (or scan beyond it looking for this field).
    if next_field:
        return ""

    # Explicit placeholders mean that the pack refers the reader elsewhere; do
    # not turn a nearby date into a value for this field.
    if _DATE_PLACEHOLDER.search(remainder):
        return ""

    # A blank heading may continue onto a date-only next line. If the heading
    # has other text, or the next line starts another field, stop here.
    if remainder.strip() and not re.search(r"[:\-]\s*$", remainder):
        return ""
    if index + 1 >= len(rows_text):
        return ""
    following = rows_text[index + 1]
    if _NEXT_DATE_FIELD.search(following):
        return ""
    return _normalize_date_str(following)


def _extract_paired_date_range(line: str) -> tuple[str, str] | None:
    """Detect unlabelled crimped-seal date ranges like '03/2025-02/2028' or '15/03/25 - 14/03/26'."""
    single = r"(?:\d{1,2}\s*[./-]\s*\d{1,2}\s*[./-]\s*\d{2,4}|(?:0?[1-9]|1[0-2])\s*[./-]\s*(?:20)?\d{2}|[A-Za-z]{3,4}\s*[-/ ]?\s*(?:20)?\d{2})"
    pattern = rf"(?<!\d)({single})\s*(?:-|to|–|—)\s*({single})(?!\d)"
    for match in re.finditer(pattern, line, flags=re.IGNORECASE):
        raw_first, raw_second = match.group(1), match.group(2)
        norm_first = _normalize_date_str(raw_first)
        norm_second = _normalize_date_str(raw_second)
        if norm_first and norm_second and norm_second > norm_first:
            return norm_first, norm_second
    return None


def _compute_relative_expiry(mfg_date: str, rows_text: list[str]) -> str:
    """Compute YYYY-MM-DD expiry when only relative duration (e.g. 'Best before 6 months') and mfg_date exist."""
    if not mfg_date or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", mfg_date):
        return ""
    joined = " ".join(rows_text)
    m = re.search(
        r"\b(?:best\s*before|use\s*(?:by|within)|shelf\s*life|valid\s*for)\b[^.\n]{0,40}?\b(\d{1,3})\s*(days?|weeks?|months?|years?)\b",
        joined,
        flags=re.IGNORECASE,
    )
    if not m:
        return ""
    amount = int(m.group(1))
    unit = m.group(2).lower()
    if amount <= 0:
        return ""
    y, mo, d = map(int, mfg_date.split("-"))
    base = date(y, mo, d)
    if unit.startswith("day"):
        return (base + timedelta(days=amount)).isoformat()
    if unit.startswith("week"):
        return (base + timedelta(weeks=amount)).isoformat()
    months = amount * 12 if unit.startswith("year") else amount
    total_months = (mo - 1) + months
    ny = y + total_months // 12
    nm = (total_months % 12) + 1
    nd = min(d, calendar.monthrange(ny, nm)[1])
    return date(ny, nm, nd).isoformat()


def _extract_dates(
    rows_text: list[str],
) -> tuple[str, str]:

    mfg_date = ""
    expiry_date = ""

    for index, line in enumerate(rows_text):
        if not mfg_date:
            heading = _MFG_DATE_HEADING.search(line)
            if heading:
                mfg_date = _date_from_heading(rows_text, index, heading)

        if not expiry_date:
            heading = _EXPIRY_DATE_HEADING.search(line)
            if heading:
                expiry_date = _date_from_heading(rows_text, index, heading)

    if not mfg_date or not expiry_date:
        for line in rows_text:
            paired = _extract_paired_date_range(line)
            if paired:
                if not mfg_date:
                    mfg_date = paired[0]
                if not expiry_date:
                    expiry_date = paired[1]
                break

    if mfg_date and not expiry_date:
        expiry_date = _compute_relative_expiry(mfg_date, rows_text)

    return mfg_date, expiry_date


def _is_false_batch_token(token: str) -> bool:
    """Reject short hyphenated ranges, units, or times like '15-50p', '15-50g', '10-20%', '15:50'."""
    t = (token or "").strip()
    if not t:
        return True
    if re.fullmatch(r"\d{1,3}[-:]\d{1,3}(?:[a-zA-Z%]{1,3})?", t):
        return True
    if re.search(r"^(?:\d+[-:])?\d+(?:p|g|gm|kg|ml|l|%|rs)$", t, re.IGNORECASE):
        return True
    return False


def _extract_batch_number(rows_text: list[str]) -> str:
    """Extract explicit batch/lot code, or standalone crimped-seal batch code near MRP/dates."""
    explicit_pat = re.compile(
        r"(?:\bbatch|\blot|\bb\.?\s*no|\bl\.?\s*no|\bpkd\s*/\s*b\.?\s*no|\bcode\s*(?:no\.?|number))\s*(?:no\.?|number|code)?\s*[:\-.#]?\s*([A-Za-z0-9/-]*\d[A-Za-z0-9/-]{1,})",
        re.IGNORECASE,
    )
    for row in rows_text:
        m = explicit_pat.search(row)
        if m:
            val = m.group(1).strip()
            if not _is_false_batch_token(val):
                return val

    anchor_pat = re.compile(
        r"\b(?:m\.?\s*r\.?\s*p|max(?:imum)?\s*retail\s*price|mfg|mfd|exp|pkd|use\s*by|best\s*before)\b"
        r"|(?:\d{1,2}\s*[./-]\s*\d{1,2}\s*[./-]\s*\d{2,4}|(?:0?[1-9]|1[0-2])\s*[./-]\s*(?:20)?\d{2})",
        re.IGNORECASE,
    )
    anchor_rows = {i for i, row in enumerate(rows_text) if anchor_pat.search(row)}
    if not anchor_rows:
        return ""

    standalone_pat = re.compile(r"\b([A-Z]{1,3}[0-9][A-Z0-9]{4,})\b")
    excluded_prefixes = ("mrp", "rs", "inr", "ins", "exp", "mfg", "mfd", "pkd", "fssai", "lic", "ean", "gtin", "usp")
    for i, row in enumerate(rows_text):
        if not any(abs(i - a) <= 2 for a in anchor_rows):
            continue
        for m in standalone_pat.finditer(row):
            token = m.group(1)
            if token.lower().startswith(excluded_prefixes) or _is_false_batch_token(token):
                continue
            return token
    return ""


def _gtin_valid(code: str) -> bool:
    """Return True when an EAN-8, UPC-A or EAN-13 code has a valid check digit."""
    if len(code) not in (8, 12, 13) or not code.isdigit():
        return False
    # The rightmost data digit has weight 3; weights alternate towards the left.
    total = sum(
        int(digit) * (3 if (len(code) - 2 - index) % 2 == 0 else 1)
        for index, digit in enumerate(code[:-1])
    )
    return (10 - total % 10) % 10 == int(code[-1])


def _ean13_valid(code: str) -> bool:
    """Backward-compatible name for the EAN-13 check-digit helper."""
    return len(code) == 13 and _gtin_valid(code)


def extract_barcode_from_ocr(
    rows_text: list[str],
) -> str | None:
    """Find a GTIN / EAN / UPC barcode without joining unrelated OCR rows.

    Accepts 8, 12 or 13 digits, including OCR spaces or hyphens between digits.
    Explicit barcode labels and valid check digits are preferred; Indian GS1
    codes (890…) are preferred over unrelated numeric text. A single unlabelled
    candidate is still returned so a slightly damaged OCR code is not discarded.
    """
    candidates: list[tuple[str, bool]] = []
    # The boundaries reject a prefix of a longer number, including one split by
    # spaces. Each row is searched independently to prevent cross-line values
    # such as a telephone number and a batch number forming a fake barcode.
    pattern = re.compile(
        r"(?<!\d)(?<!\d[ \t-])(?:\d[ \t-]?){8,13}(?![ \t-]*\d)"
    )
    for row in rows_text:
        labelled = bool(
            re.search(r"\b(?:bar\s*code|barcode|gtin|ean|upc|product\s*code)\b", row, re.IGNORECASE)
        )
        for match in pattern.finditer(row):
            code = re.sub(r"[ \t-]", "", match.group(0))
            if len(code) in (8, 12, 13):
                candidates.append((code, labelled))

    # Preserve order while removing duplicates, retaining whether any occurrence
    # had an explicit barcode label.
    unique: dict[str, bool] = {}
    for code, labelled in candidates:
        unique[code] = unique.get(code, False) or labelled
    if not unique:
        return None

    for code, labelled in unique.items():
        if labelled and _gtin_valid(code):
            return code
    for code in unique:
        if code.startswith("890"):
            return code
    for code in unique:
        if _gtin_valid(code):
            return code

    # With one candidate there is no competing numeric value to confuse it with.
    return next(iter(unique)) if len(unique) == 1 else None


def _match_nutrition_key(
    line: str,
) -> tuple[str, int] | None:
    """Identify nutrient labels, including common OCR abbreviations."""

    if not line:
        return None

    if re.search(
        r"\bingredients?\b",
        line,
        flags=re.IGNORECASE,
    ):
        return None

    aliases = {
        "protein_g": (
            r"\bprot(?:ein)?s?\b",
        ),

        "carbohydrates_g": (
            r"\bcarbs?\b",
            r"\bcarbohyd(?:rate)?s?\b",
            r"\bcatotydratns?\b",
        ),

        "energy_kcal": (
            r"\benerg(?:y)?\b",
            r"\behergy\b",
        ),

        "sugars_g": (
            r"\bsuga(?:r|rs)?\b",
        ),

        "fat_g": (
            r"\bfat\b",
        ),

        "sodium_mg": (
            r"\bsodium\b",
        ),
    }

    exact_matches: list[tuple[str, int, int, int]] = []

    for key, keywords in NUTRITION_KEYWORDS.items():
        for keyword in keywords:
            pattern = (
                r"\b"
                + r"\s+".join(
                    re.escape(word)
                    for word in keyword.split()
                )
                + r"\b"
            )

            match = re.search(
                pattern,
                line,
                flags=re.IGNORECASE,
            )

            if match:
                priority = 1

                if key == "sugars_g":
                    if keyword in {
                        "total sugars",
                        "of which sugars",
                        "of which sugar",
                    }:
                        priority = 0
                    elif keyword == "added sugars":
                        priority = 2

                exact_matches.append(
                    (key, match.end(), len(keyword), priority)
                )

    for key, patterns in aliases.items():
        for pattern in patterns:
            match = re.search(
                pattern,
                line,
                flags=re.IGNORECASE,
            )

            if match:
                exact_matches.append(
                    (key, match.end(), len(match.group()), 1)
                )

    if exact_matches:
        exact_matches.sort(
            key=lambda item: (item[3], -item[2], -item[1])
        )

        return exact_matches[0][0], exact_matches[0][1]

    tokens = list(
        re.finditer(
            r"[A-Za-z]{3,}",
            line,
        )
    )

    if not tokens:
        return None

    best: tuple[str, int, float] | None = None

    for key, keywords in NUTRITION_KEYWORDS.items():

        for keyword in keywords:

            target = keyword.split()[-1].lower()

            for token in tokens:

                observed = token.group().lower()

                score = float(
                    fuzz.ratio(target, observed)
                )

                if key == "energy_kcal":
                    threshold = 78

                elif key == "carbohydrates_g":
                    threshold = 78

                else:
                    threshold = 84

                if score < threshold:
                    continue

                candidate = (
                    key,
                    token.end(),
                    score,
                )

                if best is None or candidate[2] > best[2]:
                    best = candidate

    if best is None:
        return None

    return best[0], best[1]


def _parse_nutrition_number(
    token_text: str,
    field_key: str,
) -> dict[str, Any] | None:
    """Parse nutrition values and conservatively repair missing gram units."""

    cleaned = re.sub(
        r"\b(?:per|rda\s+per)\s*\d+(?:\.\d+)?\s*(?:g|gm|ml)?\b",
        " ",
        token_text,
        flags=re.IGNORECASE,
    )

    matches = list(
        re.finditer(
            r"(?<![A-Za-z])([0-9]+(?:\.[0-9]+)?)\s*(kcal|mg|gm|g|%)?",
            cleaned,
            flags=re.IGNORECASE,
        )
    )

    gram_fields = {
        "sugars_g",
        "carbohydrates_g",
        "fat_g",
        "protein_g",
    }

    for match in matches:

        raw = match.group(1)
        unit = (match.group(2) or "").lower()

        if unit == "%":
            continue

        value = float(raw)

        if field_key in gram_fields:

            if value > 100:
                return {
                    "value": None,
                    "raw": raw,
                    "status": "uncertain",
                    "unit": unit or None,
                }

            if unit in {"mg", "kcal"}:
                return {
                    "value": None,
                    "raw": raw,
                    "status": "uncertain",
                    "unit": unit,
                }

            if not unit:
                repaired_value = round(
                    int(value * 10) / 10,
                    1,
                )

                return {
                    "value": repaired_value,
                    "raw": raw,
                    "status": "unit_repaired",
                    "unit": "g",
                }

            return {
                "value": value,
                "raw": raw,
                "status": "ok",
                "unit": unit,
            }

        if field_key == "energy_kcal":
            if 0 <= value <= 950:
                return {
                    "value": value,
                    "raw": raw,
                    "status": "ok",
                    "unit": unit or None,
                }

            return {
                "value": None,
                "raw": raw,
                "status": "uncertain",
                "unit": unit or None,
            }

        if field_key == "sodium_mg":
            if 0 <= value <= 40000:
                return {
                    "value": value,
                    "raw": raw,
                    "status": "ok",
                    "unit": unit or None,
                }

            return {
                "value": None,
                "raw": raw,
                "status": "uncertain",
                "unit": unit or None,
            }

        return {
            "value": None,
            "raw": raw,
            "status": "uncertain",
            "unit": unit or None,
        }

    return None


def _detect_nutrition_basis(
    rows_text: list[str],
) -> str | None:

    text = " ".join(rows_text).lower()

    has_100g = bool(
        re.search(r"\bper\s*100\s*g(?:m)?\b", text)
    )

    has_100ml = bool(
        re.search(r"\bper\s*100\s*ml\b", text)
    )

    if has_100g and not has_100ml:
        return "per_100g"

    if has_100ml and not has_100g:
        return "per_100ml"

    if has_100g and has_100ml:
        return "multiple_bases"

    return None


def _text_without_next_nutrient_label(
    text: str,
    start: int,
) -> str:
    """Avoid taking a later nutrient's number as the current value."""

    candidate = text[start:]

    next_label_positions = []

    for match in re.finditer(
        r"\b(?:total\s+sugars|added\s+sugars|sugars|sugar|"
        r"carbohydrates|carbohydrate|carbs|total\s+fat|fat|"
        r"proteins|protein|prot|energy|energ|calories|sodium)\b",
        candidate,
        flags=re.IGNORECASE,
    ):
        next_label_positions.append(match.start())

    if next_label_positions:

        candidate = candidate[
            :min(next_label_positions)
        ]

    return candidate.strip(" :.-|")


def _extract_nutrition(
    ocr_lines: list[dict[str, Any]],
) -> tuple[
    dict[str, float | None],
    dict[str, dict[str, Any]],
]:
    """
    Extract nutrition values using:
    1. Inline label/value text.
    2. Nearby right-column OCR boxes.
    3. Conservative adjacent OCR detections without boxes.
    """

    nutrition: dict[str, float | None] = {
        "sugars_g": None,
        "carbohydrates_g": None,
        "fat_g": None,
        "protein_g": None,
        "energy_kcal": None,
        "sodium_mg": None,
    }

    diagnostics: dict[str, dict[str, Any]] = {}

    records = []

    for index, item in enumerate(ocr_lines):

        text = str(item.get("text") or "").strip()

        if not text:
            continue

        try:
            confidence = float(
                item.get("confidence", 0.0)
            )

        except (TypeError, ValueError):
            confidence = 0.0

        records.append({
            "index": index,
            "text": text,
            "box": _get_box(item),
            "confidence": confidence,
        })

    labels = []

    for record in records:

        matched = _match_nutrition_key(
            record["text"]
        )

        if not matched:
            continue

        key, label_end = matched

        labels.append({
            **record,
            "key": key,
            "label_end": label_end,
        })

    def sugar_label_priority(label):
        if label["key"] != "sugars_g":
            return 1

        text = label["text"]

        if re.search(
            r"\b(?:total\s+sugars?|of\s+which\s+sugars?)\b",
            text,
            flags=re.IGNORECASE,
        ):
            return 0

        if re.search(
            r"\badded\s+sugars?\b",
            text,
            flags=re.IGNORECASE,
        ):
            return 2

        return 1

    labels.sort(key=sugar_label_priority)

    # First pass: values in the same OCR detection as the label.

    for label in labels:

        key = label["key"]

        if key in diagnostics:
            continue

        candidate = _text_without_next_nutrient_label(
            label["text"],
            label["label_end"],
        )

        parsed = _parse_nutrition_number(
            candidate,
            key,
        )

        if parsed is not None:

            nutrition[key] = parsed["value"]

            diagnostics[key] = {
                **parsed,
                "source": "same_detection",
                "confidence": label["confidence"],
            }

    # Second pass: match labels to numeric boxes on their right.

    boxed_labels = [
        label
        for label in labels
        if label["box"] is not None
    ]

    boxed_values = []

    for record in records:

        if record["box"] is None:
            continue

        if not re.search(r"\d", record["text"]):
            continue

        if _match_nutrition_key(record["text"]):
            continue

        boxed_values.append(record)

    for label in boxed_labels:

        key = label["key"]

        if key in diagnostics:
            continue

        left, top, right, bottom = label["box"]

        label_center_y = (top + bottom) / 2
        label_height = max(1.0, bottom - top)

        possible = []

        for value_record in boxed_values:

            (
                value_left,
                value_top,
                value_right,
                value_bottom,
            ) = value_record["box"]

            value_center_y = (
                value_top + value_bottom
            ) / 2

            value_height = max(
                1.0,
                value_bottom - value_top,
            )

            if value_left < right - 5:
                continue

            vertical_distance = abs(
                value_center_y - label_center_y
            )

            allowed_distance = max(
                12.0,
                0.9 * max(label_height, value_height),
            )

            if vertical_distance > allowed_distance:
                continue

            parsed = _parse_nutrition_number(
                value_record["text"],
                key,
            )

            if parsed is None:
                continue

            horizontal_gap = max(
                0.0,
                value_left - right,
            )

            score = (
                vertical_distance
                + 0.015 * horizontal_gap
            )

            possible.append(
                (score, parsed, value_record)
            )

        if not possible:
            continue

        possible.sort(
            key=lambda entry: entry[0]
        )

        best_score, parsed, value_record = possible[0]

        if (
            len(possible) > 1
            and abs(
                possible[1][0] - best_score
            ) < 1.5
        ):

            diagnostics[key] = {
                "value": None,
                "raw": value_record["text"],
                "status": "uncertain",
                "source": "ambiguous_box_match",
            }

            continue

        nutrition[key] = parsed["value"]

        diagnostics[key] = {
            **parsed,
            "source": "geometry_match",
            "confidence": min(
                label["confidence"],
                value_record["confidence"],
            ),
        }

    # Third pass: adjacent OCR detections without coordinates.

    for label in labels:

        key = label["key"]

        if key in diagnostics or label["box"] is not None:
            continue

        candidate = _text_without_next_nutrient_label(
            label["text"],
            label["label_end"],
        )

        parsed = _parse_nutrition_number(
            candidate,
            key,
        )

        if parsed is not None:

            nutrition[key] = parsed["value"]

            diagnostics[key] = {
                **parsed,
                "source": "same_detection",
                "confidence": label["confidence"],
            }

            continue

        label_position = next(
            (
                i
                for i, record in enumerate(records)
                if record["index"] == label["index"]
            ),
            None,
        )

        if (
            label_position is None
            or label_position + 1 >= len(records)
        ):
            continue

        next_record = records[label_position + 1]

        if next_record["box"] is not None:
            continue

        if _match_nutrition_key(
            next_record["text"]
        ):
            continue

        parsed = _parse_nutrition_number(
            next_record["text"],
            key,
        )

        if parsed is None:
            continue

        nutrition[key] = parsed["value"]

        diagnostics[key] = {
            **parsed,
            "source": "adjacent_detection",
            "confidence": min(
                label["confidence"],
                next_record["confidence"],
            ),
        }

    return nutrition, diagnostics


_ING_HEADING_COLON_RE = re.compile(
    r"(?:^|[\s|;:])(?:i?ngred[iea]{1,2}nts?|ingr[aei]d[iea]?nts?|incredients?|hgvdents?)\s*[:\-]\s*(.*)$",
    re.IGNORECASE,
)
_ING_HEADING_START_RE = re.compile(
    r"^\W*(?:i?ngred[iea]{1,2}nts?|ingr[aei]d[iea]?nts?|incredients?)\b\s*[:\-]?\s*(.*)$",
    re.IGNORECASE,
)
_ING_END_RE = re.compile(
    r"^\W*(?:nutrition|allerg|contains\s*:|contains\s+(?:wheat|gluten|milk|soy|nuts?|peanut|egg|fish|sulphite)"
    r"|may\s+contain|manufactured|mfd|mfg|marketed|packed\s+(?:by|on)|net\b|best\s*before|use\s*by|exp\b|expiry"
    r"|batch|lot\s*no|store\b|storage|energy|total\s*sugar|country\s*of|customer|consumer|proprietary\s*food)"
    r"|\bm\.?r\.?p\b|\bfssai\b",
    re.IGNORECASE,
)
_NUTRITION_LINE_NOISE_RE = re.compile(
    r"^\W*(?:energy|protein|carbohydrate|total\s*sugars?|added\s*sugars?|total\s*fat|saturated\s*fat|trans\s*fat|cholesterol|sodium)\b",
    re.IGNORECASE,
)


def _is_fuzzy_nutrition_heading(row: str) -> bool:
    """Detect OCR-corrupted nutrition headers like 'HUTRITION INFORMATION' or 'WUTRITIGKAL INFORMATION'."""
    tokens = re.findall(r"[A-Za-z]{5,}", row.lower())
    for idx, tok in enumerate(tokens):
        if fuzz.ratio(tok, "nutrition") >= 74 or fuzz.ratio(tok, "nutritional") >= 72:
            return True
        if tok in {"information", "facts"} and idx > 0 and fuzz.ratio(tokens[idx - 1], "nutrition") >= 65:
            return True
    return False


def extract_ingredient_list(ocr_lines: list[dict[str, Any]]) -> tuple[bool, str]:
    """Extract full ingredient list across rows/photos, handling OCR heading typos and stopping cleanly."""
    rows_text = group_ocr_into_rows(ocr_lines)
    for i, row in enumerate(rows_text):
        m = _ING_HEADING_COLON_RE.search(row) or _ING_HEADING_START_RE.search(row)
        if not m:
            continue
        # Reject recipe sentences like "Mix the remaining ingredients except..." when there is no colon/dash
        if not re.search(r"[:\-]", row[: m.start(1) if m.lastindex else len(row)]):
            prefix = row[: m.start()].strip()
            if prefix and len(prefix.split()) >= 2:
                continue

        first_part = (m.group(1) or "").strip()
        block: list[str] = []
        if first_part and not _is_fuzzy_nutrition_heading(first_part):
            block.append(first_part)

        for following in rows_text[i + 1 : i + 35]:
            if _ING_END_RE.search(following) or _is_fuzzy_nutrition_heading(following):
                break
            if _NUTRITION_LINE_NOISE_RE.search(following):
                continue
            block.append(following.strip())

        joined = re.sub(r"\s+", " ", " ".join(p for p in block if p)).strip()
        return True, joined

    return False, ""


def extract_fields(
    ocr_lines: list[dict[str, Any]],
) -> dict[str, Any]:
    """Extract label fields while retaining uncertainty and evidence."""

    confidences = []

    for item in ocr_lines:

        try:
            confidences.append(
                float(item.get("confidence", 0.0))
            )

        except (TypeError, ValueError):
            confidences.append(0.0)

    mean_confidence = (
        sum(confidences) / len(confidences)
        if confidences
        else 0.0
    )

    token_count = _count_readable_tokens(
        ocr_lines
    )

    alpha_words = sum(
        1
        for item in ocr_lines
        for tok in re.findall(r"[A-Za-z]{3,}", str(item.get("text") or ""))
        if re.search(r"[aeiouyAEIOUY]", tok)
    )
    alpha_ratio = alpha_words / max(token_count, 1)

    # Screenshot-friendly gate: allow clean small crops (>=3 tokens at >=0.75 conf) or
    # dense readable screenshots (>=8 tokens, >=70% real words, >=0.48 conf)
    if token_count < 3 or mean_confidence < 0.48:
        ocr_quality = "low_confidence_retake"
    elif mean_confidence < LOW_CONFIDENCE_THRESHOLD and not (token_count >= 8 and alpha_ratio >= 0.70):
        ocr_quality = "low_confidence_retake"
    elif token_count < MIN_READABLE_TOKENS and mean_confidence < 0.75:
        ocr_quality = "low_confidence_retake"
    else:
        ocr_quality = "ok"

    rows_text = group_ocr_into_rows(
        ocr_lines
    )

    mrp = _extract_mrp(rows_text)

    mfg_date, expiry_date = _extract_dates(
        rows_text
    )

    batch_number = _extract_batch_number(rows_text)

    net_content = _extract_net_content(
        rows_text
    )

    barcode = extract_barcode_from_ocr(
        rows_text
    )

    # Important: nutrition extraction needs original OCR dictionaries.
    nutrition, nutrition_diagnostics = _extract_nutrition(
        ocr_lines
    )

    nutrition_basis = _detect_nutrition_basis(
        rows_text
    )

    has_ingredients, ingredients_text = extract_ingredient_list(
        ocr_lines
    )

    # Detect expiry values that contain only a month and year.
    month_only = bool(
        expiry_date
        and expiry_date.endswith("-01")
        and not any(
            re.search(
                r"\b\d{1,2}\s*[./-]\s*\d{1,2}\s*[./-]\s*\d{2,4}\b",
                row,
            )
            or re.search(
                r"\b\d{1,2}\s*[-/ ]?\s*[A-Za-z]{3,4}\s*[-/ ]?\s*\d{2,4}\b",
                row,
                flags=re.IGNORECASE,
            )
            for row in rows_text
        )
    )

    allergens = extract_fssai_allergens(
        ocr_lines
    )

    return {
        "ocr_quality": ocr_quality,

        "mean_confidence": round(
            mean_confidence,
            4,
        ),

        "readable_tokens": token_count,

        "barcode": barcode,

        "has_ingredients_section": has_ingredients,

        "ingredients_text": ingredients_text,

        "legal_metrology": {
            "mrp": mrp,
            "mfg_date": mfg_date,
            "expiry_date": expiry_date,
            "expiry_month_only": month_only,
            "net_content": net_content,
            "batch_number": batch_number,
        },

        # Retained for compatibility with existing frontend code.
        # Check nutrition_basis before interpreting these values.
        "nutrition_per_100g": nutrition,

        "nutrition_basis": nutrition_basis,

        "nutrition_diagnostics": nutrition_diagnostics,

        "allergens": allergens,
    }