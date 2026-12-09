# Smart Label Evaluation Report (`test` split)

- **Images evaluated**: 200
- **Primary provider**: `groq` (fallback: `gemini`)
- **Route breakdown**: {'rules+model': 88, 'rules': 61, 'retake': 51}
- **Critical Allergen Alerts**: 34

| Field | Labeled (GT) | Rules-Only Accuracy | Rules+Router Accuracy | Extracted (Rules / Router) |
| :--- | ---: | ---: | ---: | :--- |
| `mrp` | 0 | N/A | N/A | 29 / 62 |
| `expiry_date` | 0 | N/A | N/A | 11 / 45 |
| `mfg_date` | 0 | N/A | N/A | 18 / 18 |
| `net_content` | 16 | 0.0% (0/16) | 0.0% (0/16) | 43 / 98 |
| `sugar_per_100g` | 15 | 66.7% (10/15) | 73.3% (11/15) | 50 / 60 |
| `allergens` | 11 | 0.0% (0/11) | 0.0% (0/11) | 39 / 39 |

## Field Provenance
| Field | `rules` | `model` | `retake` |
| :--- | ---: | ---: | ---: |
| `mrp` | 116 | 33 | 51 |
| `expiry_date` | 115 | 34 | 51 |
| `net_content` | 94 | 55 | 51 |
| `sugar_per_100g` | 139 | 10 | 51 |