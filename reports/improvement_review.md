# Smart Label improvement review

Date: 2026-12-28

## Changes made

- Combined barcode scanning/manual entry and label-photo analysis into one numbered **Scan & Analyze** frontend flow.
- Added a separate detected-barcode state. Product and verification results omit the barcode row when no scanner/OCR barcode is available; no `Not available` barcode placeholder is rendered.
- Kept the result table aligned as **parameter → extracted value → detection status**, and added structured-extractor fallbacks for dates, MRP, net quantity, ingredients, nutrition, and allergens.
- Fixed cross-line manufacturing-date capture. `Mfg Date: see bottom` followed by `Use By: 06/2027` no longer produces a manufacturing date. Blank date headings can still continue onto a date-only next line.
- Prevented consumer-care PIN codes from satisfying `manufacturer_details`, while allowing a separate importer address to supply the PIN. Manufacturer/importer display values no longer include unrelated later label fields.
- Improved OCR barcode extraction with row-local candidate detection, OCR space/hyphen handling, GTIN check-digit ranking, and protection against joining unrelated numeric rows.
- Made PDF barcode output conditional on an actual value.
- Tightened optional LLM fallback validation: strict field keys, plain numeric MRP, real ISO dates, and complete quantity/unit strings. Model calls were mocked in tests; no external LLM was called.
- Added regression tests, reproducible extraction evaluation, and updated documentation.

## Reproducible local accuracy

These harnesses use `data/compliance/labels.csv`, which contains computer-drawn synthetic labels and a known answer sheet.

| Measurement | Before | After | Scope |
| :--- | ---: | ---: | --- |
| Extraction fields | 379/400 (94.8%) | **400/400 (100.0%)** | `extract_fields()` with OCR isolated |
| Declaration/compliance checks | 2194/2200 (99.7%) | **2200/2200 (100.0%)** | Rules/checks with text input, OCR isolated |

Extraction after the changes:

| Field | Correct |
| :--- | ---: |
| `mrp` | 100/100 |
| `net_quantity` | 100/100 |
| `expiry_or_use_by_date` | 100/100 |
| `manufacture_date` | 100/100 |

Compliance after the changes: every labelled check is **100/100**, including `manufacturer_details`.

## Verification performed

- `python3 -m pytest -q`: **96 passed**.
- `npm run lint`: passed.
- `npm run build`: passed.
- `git diff --check` and Python compilation checks: passed.

## Important accuracy limitation

**These are not end-to-end real-package model accuracy figures.** The synthetic labels are computer-drawn, and these two harnesses isolate deterministic extraction/rules from OCR. The official blind test cannot be rerun in this workspace because `data/answer_key.csv`, the source `datasets/`, OCR caches, and the PaddleOCR runtime are not available. No real LLM API evaluation was performed.

The older `reports/final_test_report.md` is historical, not a score for this changed code. It reports, on small labelled subsets, sugar `73.3% (11/15)`, net content `0/16`, and allergens `0/11`; it must not be presented as a current end-to-end accuracy claim.

## Reproduce the local checks

```bash
python3 -m pytest -q
python3 src/eval/eval_compliance.py --engine text
python3 src/eval/eval_extraction_synthetic.py
cd frontend && npm run lint && npm run build
```

Reports: `reports/compliance_synthetic_text.md` and `reports/extraction_synthetic_text.md`.

## Push handoff

No commit or push was performed by the assistant. To push with **only the user's Git identity**, use the user's existing `user.name` and `user.email` configuration:

```bash
git add README.md backend frontend src/eval tests reports
git commit -m "Improve label extraction and unified scan flow"
git push origin main
```

Do not add a co-author trailer or change the committer identity.
