# Smart Label Evaluation Report (`tuning` split)

- **Images evaluated**: 50
- **Primary provider**: `groq` (fallback: `gemini`)
- **Route breakdown**: {'rules': 18, 'rules+model': 21, 'retake': 11}
- **Critical Allergen Alerts**: 1

| Field | Labeled (GT) | Rules-Only Accuracy | Rules+Router Accuracy | Extracted (Rules / Router) |
| :--- | ---: | ---: | ---: | :--- |
| `mrp` | 0 | N/A | N/A | 11 / 22 |
| `expiry_date` | 0 | N/A | N/A | 1 / 12 |
| `mfg_date` | 0 | N/A | N/A | 6 / 6 |
| `net_content` | 3 | 0.0% (0/3) | 0.0% (0/3) | 11 / 20 |
| `sugar_per_100g` | 4 | 25.0% (1/4) | 25.0% (1/4) | 6 / 9 |
| `allergens` | 1 | 0.0% (0/1) | 0.0% (0/1) | 6 / 6 |

## Field Provenance
| Field | `rules` | `model` | `retake` |
| :--- | ---: | ---: | ---: |
| `mrp` | 28 | 11 | 11 |
| `expiry_date` | 28 | 11 | 11 |
| `net_content` | 30 | 9 | 11 |
| `sugar_per_100g` | 36 | 3 | 11 |