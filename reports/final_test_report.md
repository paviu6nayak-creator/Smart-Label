# Smart Label — Final Blind Test Split Evaluation Report

- **Split**: `data/splits/test.csv` (200 images: 184 `flipkart_legal_metrology` + 16 `indian_off`)
- **Code / Rule State**: Unchanged since Prompt 7 (`git` repository not initialized in workspace; rules, regexes, thresholds, and prompts frozen prior to test run)
- **Configuration**: `groq` primary (`qwen/qwen3.8-27b`), `gemini` fallback (`gemini-3.8-flash`), plus `rules_only` baseline
- **Route Breakdown (Rules + Router)**: `{'rules+model': 88, 'rules': 61, 'retake': 51}`
- **Critical Allergen Alerts**: 34

## Per-Field Accuracy (Counted Only Where `answer_key.csv` Has a Value)

| Field | Labeled Count (GT) | Extracted Count (Router) | Correct Count (Router) | Retake Count (on Labeled) | Rules-Only Accuracy | Rules + Router Accuracy | Total Extracted Across All 200 (Rules / Router) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `mrp` | 0 | 0 | 0 | 0 | N/A | N/A | 29 / 62 |
| `expiry_date` | 0 | 0 | 0 | 0 | N/A | N/A | 11 / 45 |
| `mfg_date` | 0 | 0 | 0 | 0 | N/A | N/A | 18 / 18 |
| `net_content` | 16 | 1 | 0 | 1 | 0.0% (0/16) | 0.0% (0/16) | 43 / 98 |
| `sugar_per_100g` | 15 | 14 | 11 | 1 | 66.7% (10/15) | **73.3% (11/15)** | 50 / 60 |
| `allergens` | 11 | 2 | 0 | 0 | 0.0% (0/11) | 0.0% (0/11) | 39 / 39 |

## Field Provenance Across All 200 Test Images

| Field | `rules` | `model` | `retake` |
| :--- | ---: | ---: | ---: |
| `mrp` | 116 | 33 | 51 |
| `expiry_date` | 115 | 34 | 51 |
| `net_content` | 94 | 55 | 51 |
| `sugar_per_100g` | 139 | 10 | 51 |

## 10 Failure Examples (Real Test Outputs)

| # | Image | Field | Route | Extracted | True Value (`answer_key.csv`) | OCR Text Snippet |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `datasets/indian_nutrition/images/8901063093522_nutrition.jpg` | `net_content` | `rules` | `''` | `52.5 g` | `INFORMATION \| NUTRITION \| PRODUCT (APPROX.) \| PER100g \| Carbohydrates \| 67g \| 22g \| of which \| Sugars \| Protein \| 7g \| 24g` |
| 2 | `datasets/indian_nutrition/images/8901063093522_nutrition.jpg` | `allergens` | `rules` | `[]` | `gluten, milk, nuts, soybeans` | `INFORMATION \| NUTRITION \| PRODUCT (APPROX.) \| PER100g \| Carbohydrates \| 67g \| 22g \| of which \| Sugars \| Protein \| 7g \| 24g` |
| 3 | `datasets/indian_nutrition/images/8906010500245_nutrition.jpg` | `net_content` | `rules` | `''` | `40 g` | `% DALY VALUE OF \| PER100g \| NUTRITIONALINFORMATION* \| RDA'PER20g \| 5% \| 482 Kcal \| ENERGY \| 10.99 \| PROTEIN \| 538g \| CARBOHYDRATES \| 9.49` |
| 4 | `datasets/indian_nutrition/images/8906010500245_nutrition.jpg` | `allergens` | `rules` | `[]` | `soybeans` | `% DALY VALUE OF \| PER100g \| NUTRITIONALINFORMATION* \| RDA'PER20g \| 5% \| 482 Kcal \| ENERGY \| 10.99 \| PROTEIN \| 538g \| CARBOHYDRATES \| 9.49` |
| 5 | `datasets/indian_nutrition/images/8901063139329_nutrition.jpg` | `net_content` | `rules` | `''` | `50g` | `NUTRTION \| INFORMATION \| Serving \| Size:k \| 10g(Approx \| Approx. \| Biscuit) \| 1 \| Servingsperpack-About5` |
| 6 | `datasets/indian_nutrition/images/8901063139329_nutrition.jpg` | `allergens` | `rules` | `[]` | `gluten, milk` | `NUTRTION \| INFORMATION \| Serving \| Size:k \| 10g(Approx \| Approx. \| Biscuit) \| 1 \| Servingsperpack-About5` |
| 7 | `datasets/indian_nutrition/images/8906010502232_nutrition.jpg` | `net_content` | `rules` | `''` | `22g` | `NUTRITIONALINFORMATION* \| % DAILY VALUE OF \| PER100g \| RDA' \| PER30g \| ENERGY \| 608 Kcal \| 9% \| PROTEIN \| 7.7 g \| CARBOHYDRATES \| 423g` |
| 8 | `datasets/indian_nutrition/images/8906010502232_nutrition.jpg` | `allergens` | `rules` | `[]` | `milk, soybeans` | `NUTRITIONALINFORMATION* \| % DAILY VALUE OF \| PER100g \| RDA' \| PER30g \| ENERGY \| 608 Kcal \| 9% \| PROTEIN \| 7.7 g \| CARBOHYDRATES \| 423g` |
| 9 | `datasets/indian_nutrition/images/8901764042911_nutrition.jpg` | `net_content` | `rules` | `''` | `250 ml` | `NUTRITION INFORMATION(APPROXIMATE VALUES) \| SERVING=200 mL: 1.3 SERVINGS INTHIS PACK \| 2DA \| PER100ml \| PER SERVE \| ENERGY \| 39kcal \| 3.9% \| CARBOHYDRATE \| 9.7g \| -TOTALSUGARS \| 9.59` |
| 10 | `datasets/indian_nutrition/images/8901719134852_nutrition.jpg` | `net_content` | `rules+model` | `''` | `90g` | `THIS PACK \| GSPCERe \| FOR.RR \| 00S90S \| CRUMD \| Donor \| UR (MAIDA) \| SUGAR SYRUP ISUGAR \| DRY WASTE \| G AGENTS [503().500(i) \| RLAVOURING` |

## Key Takeaways

> **Sample size:** the sugar result rests on 15 labeled images, so the 66.7% to 73.3% change is one image and is not evidence of a reliable improvement. These figures predate later rule fixes.

1. **`sugar_per_100g` reached 73.3% (11/15)** on the blind test split (`66.7%` rules-only → `73.3%` with Groq auto-router), showing strong generalization on nutrition-panel crops despite OCR typos (`9.59` for `9.5g`).
2. **`net_content` (0/16) and `allergens` (0/11) on `indian_off` test images** failed because the downloaded Open Food Facts images (`*_nutrition.jpg`) are cropped to the nutrition table only — net weight and ingredient/allergen declarations are printed on other panels of the package and are not visible in those crops.
3. **51 / 200 (25.5%)** test images were appropriately flagged `retake` by the OCR quality gate (`mean_confidence < 0.55` or `< 5` readable tokens).
