# Smart Label Indian Label Evaluation

- Indian labelled records found: 20
- Images successfully evaluated: 20
- Missing or unreadable OCR caches: 0
- OCR quality counts: {'low_confidence_retake': 2, 'ok': 18}

This is a development evaluation on manually labelled Indian records. It is not an independent test-set accuracy score.

## Field results

| Field | Comparable labels | Correct | Incorrect | Missed | Unscorable | Accuracy | Coverage |
|---|---:|---:|---:|---:|---:|---:|---:|
| net_content | 17 | 0 | 17 | 17 | 2 | 0.0% | 0.0% |
| sugar_per_100g | 19 | 9 | 10 | 7 | 0 | 47.4% | 63.2% |
| allergens | 12 | 1 | 11 | 10 | 1 | 8.3% | 16.7% |
| allergen_traces | 3 | 1 | 2 | 2 | 1 | 33.3% | 33.3% |

Accuracy = correct / comparable labelled examples.

Coverage = non-empty predictions / comparable labelled examples.

Unscorable values are excluded from accuracy and coverage.

## Incorrect or missed predictions

- Image: `datasets/indian_nutrition/images/8901719134845_nutrition.jpg`
  - Field: `net_content`
  - Expected: `45gm`
  - Predicted: ``
- Image: `datasets/indian_nutrition/images/8901719134845_nutrition.jpg`
  - Field: `sugar_per_100g`
  - Expected: `25.5`
  - Predicted: `None`
- Image: `datasets/indian_nutrition/images/8901719134845_nutrition.jpg`
  - Field: `allergens`
  - Expected: `gluten, milk`
  - Predicted: `[]`
- Image: `datasets/indian_nutrition/images/8901719134852_nutrition.jpg`
  - Field: `net_content`
  - Expected: `90g`
  - Predicted: ``
- Image: `datasets/indian_nutrition/images/8901719134852_nutrition.jpg`
  - Field: `sugar_per_100g`
  - Expected: `25.5`
  - Predicted: `0.0`
- Image: `datasets/indian_nutrition/images/8901719134852_nutrition.jpg`
  - Field: `allergens`
  - Expected: `gluten, milk`
  - Predicted: `['gluten']`
- Image: `datasets/indian_nutrition/images/8901063139329_nutrition.jpg`
  - Field: `net_content`
  - Expected: `50g`
  - Predicted: ``
- Image: `datasets/indian_nutrition/images/8901063139329_nutrition.jpg`
  - Field: `allergens`
  - Expected: `gluten, milk`
  - Predicted: `[]`
- Image: `datasets/indian_nutrition/images/8902080000227_nutrition.jpg`
  - Field: `net_content`
  - Expected: `250 ml`
  - Predicted: ``
- Image: `datasets/indian_nutrition/images/8902080000227_nutrition.jpg`
  - Field: `sugar_per_100g`
  - Expected: `7.0`
  - Predicted: `0.2`
- Image: `datasets/indian_nutrition/images/8906010500764_nutrition.jpg`
  - Field: `net_content`
  - Expected: `25g`
  - Predicted: ``
- Image: `datasets/indian_nutrition/images/8906010500764_nutrition.jpg`
  - Field: `sugar_per_100g`
  - Expected: `2.0`
  - Predicted: `None`
- Image: `datasets/indian_nutrition/images/8901063093522_nutrition.jpg`
  - Field: `net_content`
  - Expected: `52.5 g`
  - Predicted: ``
- Image: `datasets/indian_nutrition/images/8901063093522_nutrition.jpg`
  - Field: `allergens`
  - Expected: `gluten, milk, nuts, soybeans`
  - Predicted: `[]`
- Image: `datasets/indian_nutrition/images/8901058017687_nutrition.jpg`
  - Field: `sugar_per_100g`
  - Expected: `1.8`
  - Predicted: `50.0`
- Image: `datasets/indian_nutrition/images/8901063162914_nutrition.jpg`
  - Field: `net_content`
  - Expected: `64 g`
  - Predicted: ``
- Image: `datasets/indian_nutrition/images/8901063162914_nutrition.jpg`
  - Field: `allergens`
  - Expected: `gluten, milk`
  - Predicted: `[]`
- Image: `datasets/indian_nutrition/images/8906010500559_nutrition.jpg`
  - Field: `net_content`
  - Expected: `25 g`
  - Predicted: ``
- Image: `datasets/indian_nutrition/images/8906010500559_nutrition.jpg`
  - Field: `sugar_per_100g`
  - Expected: `1.0`
  - Predicted: `None`
- Image: `datasets/indian_nutrition/images/8901764042911_nutrition.jpg`
  - Field: `net_content`
  - Expected: `250 ml`
  - Predicted: ``
- Image: `datasets/indian_nutrition/images/8906010500245_nutrition.jpg`
  - Field: `net_content`
  - Expected: `40 g`
  - Predicted: ``
- Image: `datasets/indian_nutrition/images/8906010500245_nutrition.jpg`
  - Field: `allergens`
  - Expected: `soybeans`
  - Predicted: `[]`
- Image: `datasets/indian_nutrition/images/8906010502232_nutrition.jpg`
  - Field: `net_content`
  - Expected: `22g`
  - Predicted: ``
- Image: `datasets/indian_nutrition/images/8906010502232_nutrition.jpg`
  - Field: `allergens`
  - Expected: `milk, soybeans`
  - Predicted: `[]`
- Image: `datasets/indian_nutrition/images/8906010500900_nutrition.jpg`
  - Field: `net_content`
  - Expected: `22 g`
  - Predicted: ``
- Image: `datasets/indian_nutrition/images/8906010500900_nutrition.jpg`
  - Field: `sugar_per_100g`
  - Expected: `2.0`
  - Predicted: `None`
- Image: `datasets/indian_nutrition/images/8906010500900_nutrition.jpg`
  - Field: `allergens`
  - Expected: `gluten`
  - Predicted: `[]`
- Image: `datasets/indian_nutrition/images/8906010500023_ingredients.jpg`
  - Field: `sugar_per_100g`
  - Expected: `0.8`
  - Predicted: `None`
- Image: `datasets/indian_nutrition/images/8901764032912_nutrition.jpg`
  - Field: `net_content`
  - Expected: `250 ml`
  - Predicted: ``
- Image: `datasets/indian_nutrition/images/7622202225512_nutrition.jpg`
  - Field: `net_content`
  - Expected: `41.75 g`
  - Predicted: ``
- Image: `datasets/indian_nutrition/images/7622202225512_nutrition.jpg`
  - Field: `sugar_per_100g`
  - Expected: `38.9`
  - Predicted: `None`
- Image: `datasets/indian_nutrition/images/7622202225512_nutrition.jpg`
  - Field: `allergens`
  - Expected: `gluten, soybeans, sulphur dioxide and sulphites`
  - Predicted: `[]`
- Image: `datasets/indian_nutrition/images/7622202225512_nutrition.jpg`
  - Field: `allergen_traces`
  - Expected: `gluten, milk`
  - Predicted: `[]`
- Image: `datasets/indian_nutrition/images/8904043901015_nutrition.jpg`
  - Field: `net_content`
  - Expected: `1 kg`
  - Predicted: ``
- Image: `datasets/indian_nutrition/images/8904043901015_nutrition.jpg`
  - Field: `sugar_per_100g`
  - Expected: `0.0`
  - Predicted: `None`
- Image: `datasets/indian_nutrition/images/8901058000290_nutrition.jpg`
  - Field: `allergens`
  - Expected: `gluten`
  - Predicted: `[]`
- Image: `datasets/indian_nutrition/images/8901058000290_nutrition.jpg`
  - Field: `allergen_traces`
  - Expected: `gluten, milk, mustard, soybeans`
  - Predicted: `[]`
- Image: `datasets/indian_nutrition/images/3948764032912_nutrition.jpg`
  - Field: `net_content`
  - Expected: `250ml`
  - Predicted: ``
- Image: `datasets/indian_nutrition/images/8901063092853_nutrition.jpg`
  - Field: `net_content`
  - Expected: `30.2 g`
  - Predicted: ``
- Image: `datasets/indian_nutrition/images/8901063092853_nutrition.jpg`
  - Field: `allergens`
  - Expected: `gluten, milk`
  - Predicted: `[]`

## Unscorable annotations

- Image: `datasets/indian_nutrition/images/8902080000227_nutrition.jpg`
  - Field: `allergens`
  - Annotation: `acesulfame potassium`
  - Prediction: `[]`
- Image: `datasets/indian_nutrition/images/8901058017687_nutrition.jpg`
  - Field: `net_content`
  - Annotation: `75`
  - Prediction: ``
- Image: `datasets/indian_nutrition/images/8901764032912_nutrition.jpg`
  - Field: `allergen_traces`
  - Annotation: `contains non caloric sweetener, no caffeine, this contains steviol glycosides`
  - Prediction: `[]`
- Image: `datasets/indian_nutrition/images/8901058000290_nutrition.jpg`
  - Field: `net_content`
  - Annotation: `70`
  - Prediction: ``

## Missing OCR caches

None.
