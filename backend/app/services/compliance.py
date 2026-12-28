"""FSSAI Labelling (2020) and Legal Metrology (2011) declaration checks.

Each check reports whether a declaration was found in ONE label photo. ``present: False``
means "not found in this photo", not necessarily "missing from the package".
Font size, placement, contrast and the factual accuracy of a declaration are not checked.
"""

from __future__ import annotations

import re
from typing import Any

import cv2
import numpy as np
from rapidfuzz import fuzz

from backend.app.services.allergen_engine import map_text_to_fssai
from backend.app.services.extractor import extract_ingredient_list, group_ocr_into_rows

_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*"
_DATE = (
    rf"(?:\d{{1,2}}\s*[./-]\s*\d{{1,2}}\s*[./-]\s*\d{{2,4}}|(?:\d{{1,2}}\s*[-./ ]?\s*)?{_MONTH}\.?\s*[-./' ]?\s*\d{{2,4}}"
    r"|(?:0?[1-9]|1[0-2])\s*[./-]\s*(?:20)?\d{2})"
)
# Short text allowed between a date heading and its date, e.g. "Mfg. Date:" or "PKD ON -"
_GAP = r"\s*\.?\s*(?:date|dt\.?|on)?\s*(?:of\s*(?:mfg|manufacture|packing|packaging))?\s*[:\-.]?\s*"

_NUTRIENTS = {
    "energy_kcal": r"energy|kcal|calories",
    "protein": r"\bprotein",
    "carbohydrates": r"\bcarbohydrate|\bcarbs\b",
    "total_sugars": r"\btotal\s*sugars?\b",
    "added_sugars": r"\badded\s*sugars?\b",
    "total_fat": r"\btotal\s*fat\b|^\W*fat\b",
    "saturated_fat": r"\bsaturated\b",
    "trans_fat": r"\btrans\b",
    "sodium": r"\bsodium\b",
}

_ADDITIVE_CLASS = (
    r"(?:preservative|emulsifier|stabili[sz]er|antioxidant|acidity\s*regulator|raising\s*agent|thickener|colou?r"
    r"|flavou?r\s*enhancer|sweetener|humectant|anti[\s-]*caking\s*agent|flour\s*treatment\s*agent|gelling\s*agent)s?"
)
_ADDITIVE_MENTION = rf"\bins\s*\d{{3}}|\be[\s-]?\d{{3}}\b|\b{_ADDITIVE_CLASS}\b|\bflavou?r(?:ing)?s?\b"
_SWEETENER_OR_MSG = (
    r"aspartame|sucralose|acesulfame|saccharin|neotame|steviol|monosodium\s*glutamate"
    r"|\bins\s*[\(\[]?\s*(?:621|950|951|954|955|960|961)\b"
)


def _is_garbled_name(text: str) -> bool:
    """Reject random alphanumeric OCR noise like '30SNLHOWS80W1SW' or vowel-less gibberish."""
    s = (text or "").strip()
    if not s:
        return True
    tokens = re.findall(r"[A-Za-z0-9]+", s)
    if not tokens:
        return True
    # Any long token mixing digits and letters (e.g. 30SNLHOWS80W1SW) is likely OCR noise
    for tok in tokens:
        if len(tok) >= 8 and re.search(r"[A-Za-z]", tok) and re.search(r"\d", tok):
            return True
    letters = re.findall(r"[A-Za-z]", s)
    if len(letters) < 3:
        return True
    digits = re.findall(r"\d", s)
    if len(digits) / max(len(letters) + len(digits), 1) > 0.35:
        return True
    # Must contain at least one real word (>=3 letters with a vowel)
    has_real_word = any(
        len(t) >= 3 and re.search(r"[aeiouyAEIOUY]", t)
        for t in re.findall(r"[A-Za-z]+", s)
    )
    return not has_real_word


def _item(present: bool, applicable: bool | None = True, note: str = "", value: str = "") -> dict[str, Any]:
    """One check. applicable=None means the label alone cannot tell whether the rule applies.

    ``value`` is the text read from the package for this declaration, if any.
    """
    return {"present": bool(present), "applicable": applicable, "note": note, "value": value}


def detect_food_symbol(image_path: str) -> str | None:
    """Find the veg / non-veg mark: a coloured square outline with a filled circle or triangle inside."""
    image = cv2.imread(image_path)
    if image is None:
        return None
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    masks = {
        "vegetarian": cv2.inRange(hsv, (40, 80, 50), (90, 255, 255)),
        "non_vegetarian": cv2.inRange(hsv, (0, 80, 40), (20, 255, 190))
        | cv2.inRange(hsv, (170, 80, 40), (180, 255, 190)),
    }
    for kind, mask in masks.items():
        contours, hierarchy = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
        if hierarchy is None:
            continue
        tree = hierarchy[0]  # [next, previous, first_child, parent]
        for index, inner in enumerate(contours):
            hole = tree[index][3]
            outer = tree[hole][3] if hole >= 0 else -1
            if outer < 0:
                continue
            square = contours[outer]
            x, y, w, h = cv2.boundingRect(square)
            if w < 10 or not 0.8 <= w / h <= 1.25:
                continue
            if len(cv2.approxPolyDP(square, 0.04 * cv2.arcLength(square, True), True)) != 4:
                continue
            if not 0.08 <= cv2.contourArea(inner) / (w * h) <= 0.6:
                continue
            ix, iy, iw, ih = cv2.boundingRect(inner)
            if abs((ix + iw / 2) - (x + w / 2)) > 0.15 * w or abs((iy + ih / 2) - (y + h / 2)) > 0.2 * h:
                continue
            corners = len(cv2.approxPolyDP(inner, 0.04 * cv2.arcLength(inner, True), True))
            circularity = 4 * np.pi * cv2.contourArea(inner) / max(cv2.arcLength(inner, True), 1.0) ** 2
            is_circle = corners > 4 and circularity > 0.75
            if is_circle or (kind == "non_vegetarian" and corners == 3):
                return kind
    return None


def check_compliance(
    ocr_lines: list[dict[str, Any]],
    extracted: dict[str, Any],
    reference: dict[str, Any] | None = None,
    image_path: str | None = None,
) -> dict[str, Any]:
    """Return present/applicable results for every FSSAI and Legal Metrology declaration."""
    if extracted.get("ocr_quality") == "low_confidence_retake":
        return {"assessed": False, "note": "Photo too unclear to check. Please retake it.", "fssai": {}, "legal_metrology": {}}

    rows = group_ocr_into_rows(ocr_lines)
    printed = re.sub(r"\s+", " ", " ".join(rows))
    text = printed.lower()
    if len(text) != len(printed):  # keep match positions valid for both strings
        printed = text

    def has(pattern: str) -> bool:
        return re.search(pattern, text, re.IGNORECASE) is not None

    def read(pattern: str, after: int = 0) -> str:
        """The package text matching ``pattern``, plus up to ``after`` characters that follow it."""
        found = re.search(pattern, text, re.IGNORECASE)
        return printed[found.start() : found.end() + after].strip() if found else ""

    def pick(found: str, pattern: str) -> str:
        """The part of ``found`` matching ``pattern`` (its first group if it has one)."""
        match_ = re.search(pattern, found, re.IGNORECASE)
        return (match_.group(match_.lastindex or 0) if match_ else found).strip()

    def pick_unit(pattern: str, unit: str) -> str:
        """The "/ g" style unit printed right after a unit sale price, unless the match already has it."""
        found = re.search(pattern, text, re.IGNORECASE)
        if not found or re.search(rf"{unit}$", found.group(0), re.IGNORECASE):
            return ""
        after = re.match(rf"\s*(?:/|per\s+){unit}\b", printed[found.end() :], re.IGNORECASE)
        return after.group(0).rstrip() if after else ""

    # --- Country of origin and storage: show only the answer, not the text around it ---
    def country_name() -> str:
        found = re.search(
            r"(?:country\s*of\s*origin(?:\s*is)?|\bmade\s*in|\bproduct\s*of)\b\s*[:\-]?\s*(?:the\s+)?", text
        )
        if not found:
            return ""
        rest = printed[found.end() :]
        name = re.match(
            r"(?:united\s+states(?:\s+of\s+america)?|united\s+kingdom|united\s+arab\s+emirates|sri\s+lanka"
            r"|new\s+zealand|south\s+(?:africa|korea)|saudi\s+arabia|u\.?s\.?a\.?|u\.?k\.?|[a-z]{3,})",
            rest,
            re.IGNORECASE,
        )
        return name.group(0) if name else ""

    def storage_text(pattern: str) -> str:
        """The storage and usage sentences only."""
        stop = r"\b(?:ingredients?|nutrition|mrp|m\.r\.p|net\s*(?:wt|weight|qty|quantity)|manufactured|marketed|mfg|mfd|packed\s*(?:by|on)|batch|fssai|best\s*before|expiry|use\s*by|customer|consumer|country\s*of|made\s*in|contains)\b"
        sentences: list[str] = []
        for i, row in enumerate(rows):
            found = re.search(pattern, row, re.IGNORECASE)
            if not found or any(row[found.start() :] in sentence for sentence in sentences):
                continue
            sentence = re.split(stop, row[found.start() :], flags=re.IGNORECASE)[0].strip()
            # A sentence that runs on to the next line or two
            for following in rows[i + 1 : i + 3]:
                if "." in sentence or re.search(stop, following, re.IGNORECASE):
                    break
                sentence = f"{sentence} {following.strip()}"
            sentences.append(re.split(r"\.(?:\s|$)", sentence)[0].strip(" :-,"))
        return ". ".join(dict.fromkeys(sentences))

    # --- Name, ingredients, nutrition ---
    name = str((reference or {}).get("product_name") or "").strip().lower()
    name_found = len(name) >= 4 and fuzz.partial_ratio(name, text) >= 85 and len(text) >= len(name)

    has_ingredients, ingredients = extract_ingredient_list(ocr_lines)
    quid = has_ingredients and re.search(r"\d+(?:\.\d+)?\s*%", ingredients[:600]) is not None

    nutrients: dict[str, bool] = {}
    for key, pattern in _NUTRIENTS.items():
        nutrients[key] = any(
            re.search(pattern, row, re.IGNORECASE)
            and not re.search(r"\b(?:i?ngred[iea]{1,2}nts?|hgvdents?)\b", row, re.IGNORECASE)
            and re.search(r"\d", row + " " + (rows[i + 1] if i + 1 < len(rows) else ""))
            for i, row in enumerate(rows)
        )
    missing_nutrients = [k for k, found in nutrients.items() if not found]
    nutrition_rows = "\n".join(
        row
        for row in rows
        if any(re.search(p, row, re.IGNORECASE) for p in _NUTRIENTS.values())
        and not re.search(r"\b(?:i?ngred[iea]{1,2}nts?|hgvdents?)\b", row, re.IGNORECASE)
    )

    # --- Symbol, licence, identity ---
    symbol = detect_food_symbol(image_path) if image_path else None
    licence_pattern = r"(?:fssai|lic)[^0-9]{0,40}(?<!\d)[12](?:[\s-]?\d){13}(?!\d)"
    licence = has(licence_pattern)

    identity = r"(?:manufactured|mfd\.?|mfg\.?|marketed|mktd\.?|packed|imported)\s*(?:&|and)?\s*(?:packed|marketed)?\s*(?:by|for)\b"
    # An identity address ends at the next label field. In particular, a PIN-like
    # number in MRP, a barcode, a date, or consumer care is not an address PIN.
    identity_field_stop = re.compile(
        r"\b(?:mfg|mfd|pkd|date|exp|expiry|expires?|use\s*by|best\s*before|batch|lot|code"
        r"|bar\s*code|barcode|gtin|ean|upc|mrp|m\.r\.p|unit\s*sale\s*price"
        r"|net\s*(?:wt|weight|qty|quantity)|ingredients?|nutrition|contains|fssai|lic"
        r"|consumer|customer|country\s+of\s+origin|store|storage|manufactured|marketed|packed|imported)\b",
        re.IGNORECASE,
    )
    identity_matches = list(re.finditer(identity, text))
    # Try every identity (manufacturer and importer can appear on separate lines),
    # but never let a later field supply the PIN for this one.
    pin_pattern = r"(?<!\d)[1-9]\d{2}\s?\d{3}(?!\d)"
    has_pin = False
    for match in identity_matches:
        seg = identity_field_stop.split(text[match.end() :], maxsplit=1)[0]
        if re.search(pin_pattern, seg):
            has_pin = True
            break

    # --- Dates ---
    mfg_pattern = (rf"\b(?:mfd|mfg|manufactured|manufacturing|pkd|packed|packaging|date\s*of\s*(?:mfg|manufacture|packing)){_GAP}{_DATE}")
    period = r"(?:within\s*)?\d+\s*(?:days?|weeks?|months?|years?)\s*(?:from|of|after)\s*(?:the\s*)?(?:date\s*of\s*)?(?:mfg|mfd|manufactur\w*|packaging|packing|packed)"
    expiry_pattern = rf"\b(?:exp|expiry|expires?|use\s*by){_GAP}(?:{_DATE}|{period})"
    mfg = has(mfg_pattern)
    expiry = has(expiry_pattern)

    # --- Allergens ---
    detected = map_text_to_fssai(text)
    allergen_data = extracted.get("allergens", {})
    any_allergen = any(allergen_data.get(k) for k in ("declared_allergens", "inferred_from_ingredients")) or bool(
        (reference or {}).get("allergens")
    )
    stated: set[str] = set()
    for m in re.finditer(r"(?<!may )(?<!not )\bcontains\b\s*:?\s*([^.;]{1,100})", text):
        stated.update(map_text_to_fssai(m.group(1)))
    # The statement must name every allergen found among the ingredients
    needed = set(allergen_data.get("inferred_from_ingredients") or [])
    contains = bool(stated) and needed <= stated

    batch_pattern = (r"(?:\bbatch|\blot|\bb\.\s*no|\bcode)\s*(?:no\.?|number|code)?\s*[:\-.#]?\s*(?=[a-z/-]*\d)[a-z0-9/-]{2,}")
    batch = has(batch_pattern)

    imported = has(r"\bimported\s*(?:&\s*\w+\s*)?by\b|\bimporter\b")
    origin_pattern = r"country\s*of\s*origin|\bmade\s*in\s+[a-z]{3,}|\bproduct\s*of\s+[a-z]{3,}"
    origin = has(origin_pattern)

    # OCR often drops spaces ("Storeinacooldryplace"), so these patterns do not require them
    storage_pattern = (r"\bstore\s*(?:in|at|below|away)|\bstore\b.{0,30}\b(?:in|at|below|away)\b|cool\s*(?:and|&|,)?\s*dry\s*place|keep\s*(?:refrigerated|frozen|in\s*a)|\bstorage\b|directions?\s*for\s*use|how\s*to\s*(?:use|prepare|cook)|refrigerate")
    storage = has(storage_pattern)

    uses_additives = has(_ADDITIVE_MENTION)
    additive_ok = True
    if uses_additives:
        numbered = has(r"\bins\s*\d{3}|\be[\s-]?\d{3}\b")
        opening = rf"{_ADDITIVE_CLASS}\s*[\(\[:]"
        # Every INS / E number needs its own functional class in front of it
        all_classed = all(
            re.search(rf"{opening}[^\)\]\.;]*$", text[: m.start()])
            for m in re.finditer(r"\bins\s*\d{3}|\be[\s-]?\d{3}\b", text)
        )
        classed = has(opening)
        flavoured = has(r"\bflavou?r(?:ing)?s?\b(?!\s*enhancer)")
        flavour_ok = has(r"(?:natural|nature[\s-]*identical|artificial)[\w\s,&-]{0,40}flavou?r")
        additive_ok = (not numbered or all_classed) and (not flavoured or flavour_ok) and (classed or flavour_ok)

    needs_warning = has(_SWEETENER_OR_MSG)
    warning_pattern = (r"contains\s*(?:an?\s*)?(?:artificial|non[\s-]*caloric)?\s*sweetener|not\s*recommended\s*for|phenylketonur|not\s*for\s*(?:children|infants)")
    warning = has(warning_pattern)

    next_heading = r"nutrition|allerg|contains|manufactured|marketed|packed|mrp|m\.r\.p|net\s*(?:wt|weight|qty|quantity)|best\s*before|fssai|batch|store|energy|total\s*sugar"

    # Name: from the barcode, otherwise the largest text on the pack
    sizes = []
    for line in ocr_lines:
        box = line.get("box") or []
        words = str(line.get("text") or "").strip()
        if box and words:
            sizes.append((max(p[1] for p in box) - min(p[1] for p in box), words))
    printed_name = str((reference or {}).get("product_name") or "") if name_found else ""
    name_note = "Matched against the barcode's product name; front-of-pack placement not checked."
    if not printed_name and sizes:
        typical = sorted(size for size, _ in sizes)[len(sizes) // 2]
        large = [
            (size, words) for size, words in sizes
            if size >= 1.5 * typical and len(re.findall(r"[A-Za-z]", words)) >= 3
            and not _is_garbled_name(words)
            and not re.search(next_heading + r"|ingredient|net\b", words, re.IGNORECASE)
        ]
        if large:
            tallest = max(size for size, _ in large)
            candidate_name = " ".join(words for size, words in large if size >= 0.6 * tallest)
            if not _is_garbled_name(candidate_name):
                printed_name = candidate_name
                name_note = "Taken from the largest text on the pack. Please check it."

    def manufacturer_value() -> str:
        """Return only the manufacturer/importer address, not later label fields."""
        field_stop = identity_field_stop
        candidates: list[str] = []
        for index, row in enumerate(rows):
            for match in re.finditer(identity, row, re.IGNORECASE):
                value = re.split(field_stop, row[match.end() :], maxsplit=1)[0].strip(" :-,")
                # If the PIN is on an address continuation line, include that
                # continuation; otherwise do not pull unrelated later text in.
                if not re.search(pin_pattern, value):
                    continuation: list[str] = []
                    for following in rows[index + 1 :]:
                        if field_stop.search(following) or re.search(identity, following, re.IGNORECASE):
                            break
                        continuation.append(following.strip())
                        if re.search(pin_pattern, following):
                            break
                    if continuation and re.search(pin_pattern, " ".join(continuation)):
                        value = f"{value} {' '.join(continuation)}".strip()
                candidates.append(value)
        if not candidates:
            return ""
        return next((value for value in candidates if re.search(pin_pattern, value)), candidates[0])

    maker = manufacturer_value()
    symbol_text = {"vegetarian": "Vegetarian (green mark)", "non_vegetarian": "Non-vegetarian (red mark)"}.get(symbol or "", "")

    fssai = {
        "food_name": _item(bool(printed_name), note=name_note, value=printed_name),
        "ingredient_list": _item(has_ingredients, value=ingredients),
        "quid_percentage": _item(bool(quid), None, "Required only for key or emphasised ingredients.", value=read(r"(?:[a-z][a-z ]{2,30})?\(?\s*\d+(?:\.\d+)?\s*%\)?") if quid else ""),
        "nutrition_panel": _item(not missing_nutrients, note=f"Missing: {', '.join(missing_nutrients)}" if missing_nutrients else "", value=nutrition_rows),
        "veg_nonveg_symbol": _item(symbol is not None, note=symbol.replace("_", "-") if symbol else "Symbol not detected in the image.", value=symbol_text),
        "fssai_logo": _item(has(r"\bfssai\b"), note="Detected from the logo text only.", value=read(r"\bfssai\b")),
        "fssai_licence_number": _item(licence, note="14 digits near 'FSSAI' or 'Lic'.", value=pick(read(licence_pattern), r"[12](?:[\s-]?\d){13}$")),
        "manufacturer_details": _item(has_pin, note="Needs 'Manufactured/Marketed/Packed/Imported by' and a PIN code.", value=maker),
        "manufacture_date": _item(mfg, note="May be omitted for foods with a shelf life of 7 days or less.", value=pick(read(mfg_pattern), _DATE)),
        "expiry_or_use_by_date": _item(expiry, note="'Best before' alone does not count.", value=pick(read(expiry_pattern), rf"(?:{period}|{_DATE})")),
        "allergen_contains_statement": _item(contains, bool(any_allergen or detected), "Must name every detected allergen. Sulphite level (10 mg/kg) cannot be measured from a label.", value=re.split(rf"\s+(?={next_heading})", read(r"(?<!may )(?<!not )\bcontains\b\s*:?\s*[^.;]{1,100}")[8:], flags=re.IGNORECASE)[0].strip(" :")),
        "batch_or_lot_number": _item(batch, value=pick(read(batch_pattern), r"[a-z0-9/-]*\d[a-z0-9/-]*$")),
        "country_of_origin": _item(origin, imported, "Required on imported food.", value=country_name()),
        "storage_or_usage_instructions": _item(storage, None, "Required where necessary.", value=storage_text(storage_pattern)),
        "additive_and_flavour_declaration": _item(uses_additives and additive_ok, uses_additives, "Needs functional class with INS number/name, and flavour category.", value=read(_ADDITIVE_MENTION, 30)),
        "statutory_warning": _item(warning, needs_warning, "The rectangular box is not checked.", value=read(warning_pattern, 60)),
    }

    care = re.search(r"(?:consumer|customer)\s*(?:care|service|support|complaint|feedback)|for\s*(?:complaints|feedback|queries)", text)
    care_address = bool(care and re.search(r"(?<!\d)[1-9]\d{2}\s?\d{3}(?!\d)", text[care.end() : care.end() + 300]))

    unit = r"(?:g|gm|kg|ml|l|litre|liter|n|no|piece|unit)"
    mrp_pattern = (
        r"(?:\bm\.?\s*r\.?\s*p\.?|maximum\s*retail\s*price)\s*(?:\([^)]*\)\s*)?"
        r"(?:incl(?:\.|usive)?\s*(?:of\s*)?all\s*taxes\s*)?[:\-.]?\s*(?:₹|rs\.?|inr)?\s*[:\-.]?\s*\d+(?:\.\d+)?"
    )
    tax_pattern = r"incl(?:\.|usive)?\s*(?:of\s*)?all\s*tax(?:es)?"
    usp_pattern = rf"(?:unit\s*sale\s*price|\busp\b)[^0-9]{{0,20}}\d+\.\d{{2}}(?!\d)|(?:₹|\brs\.?)\s*\d+\.\d{{2}}\s*(?:/|per\s+){unit}\b"
    net_pattern = rf"\bnet\s*(?:wt|weight|quantity|qty|content|vol(?:ume)?)\b\.?\s*[:\-]?\s*\d+(?:\.\d+)?\s*(?:{unit}s?|pcs)\b"

    legal = {
        "mrp": _item(has(mrp_pattern), value=pick(read(mrp_pattern), r"\d+(?:\.\d+)?$")),
        "inclusive_of_all_taxes": _item(has(tax_pattern), value=read(tax_pattern)),
        "unit_sale_price": _item(
            has(usp_pattern),
            note="Needs two decimal places; placement next to the MRP is not checked.",
            value=pick(read(usp_pattern), r"(?:(?:₹|rs\.?)\s*)?\d+\.\d{2}.*$") + pick_unit(usp_pattern, unit),
        ),
        "month_year_of_manufacture": _item(mfg, value=pick(read(mfg_pattern), _DATE)),
        "net_quantity": _item(has(net_pattern), value=pick(read(net_pattern), rf"\d+(?:\.\d+)?\s*(?:{unit}s?|pcs)$")),
        "consumer_care_details": _item(
            care_address
            and has(r"(?<!\d)(?:1800[\s-]?\d{2,4}[\s-]?\d{3,4}|(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}|0\d{2,4}[\s-]\d{6,8})(?!\d)")
            and has(r"[a-z0-9._%+-]+\s?@\s?[a-z0-9-]+\s?\.\s?[a-z]{2,}"),
            note="Needs a care heading followed by an address with PIN code, plus telephone and email.",
            value=printed[care.start() : care.end() + 200].strip() if care else "",
        ),
    }

    return {"assessed": True, "note": "", "fssai": fssai, "legal_metrology": legal}


def combine_panels(panels: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Join OCR lines from several photos of one product, keeping each photo's rows apart."""
    return [
        {**line, "box": [[x, y + i * 100_000] for x, y in line.get("box") or []]}
        for i, lines in enumerate(panels)
        for line in lines
    ]


def check_compliance_panels(
    ocr_lines: list[dict[str, Any]],
    extracted: dict[str, Any],
    reference: dict[str, Any] | None,
    image_paths: list[str],
) -> dict[str, Any]:
    """Run the checks over all photos; the veg / non-veg symbol may be on any one of them."""
    merged = check_compliance(ocr_lines, extracted, reference, image_path=image_paths[0])
    for path in image_paths[1:]:
        result = check_compliance(ocr_lines, extracted, reference, image_path=path)
        for group in ("fssai", "legal_metrology"):
            for name, check in result[group].items():
                if check["present"]:
                    merged[group][name] = check
    return merged
