# Auto-Router Comparison: Rules Only vs Rules + Gemini vs Rules + Groq (Tuning Split)

- **Tuning images evaluated**: 50

## Run Summary
| Mode | Route Breakdown | Fields Filled by Model | Invalid JSON | API Errors | Avg Model Latency (s) | Rejected Values |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| `rules_only` | `{'rules': 39, 'retake': 11}` | 0 | 0 | 0 | 0.0 | 0 |
| `gemini` | `{'rules': 39, 'retake': 11}` | 0 | 0 | 37 | 26.335 | 0 |
| `groq` | `{'rules': 18, 'rules+model': 21, 'retake': 11}` | 34 | 0 | 0 | 1.506 | 1 |

## Per-Field Accuracy & Extraction Comparison
| Field | Labeled (GT) | Rules Only | Rules + Gemini | Rules + Groq | Extracted (Rules / Gemini / Groq) |
| :--- | ---: | ---: | ---: | ---: | :--- |
| `mrp` | 0 | N/A | N/A | N/A | 11 / 11 / 22 |
| `expiry_date` | 0 | N/A | N/A | N/A | 1 / 1 / 12 |
| `mfg_date` | 0 | N/A | N/A | N/A | 6 / 6 / 6 |
| `net_content` | 3 | 0.0% (0/3) | 0.0% (0/3) | 0.0% (0/3) | 11 / 11 / 20 |
| `sugar_per_100g` | 4 | 25.0% (1/4) | 25.0% (1/4) | 25.0% (1/4) | 6 / 6 / 9 |
| `allergens` | 1 | 0.0% (0/1) | 0.0% (0/1) | 0.0% (0/1) | 6 / 6 / 6 |

## Model Values Rejected by Validator
- `groq` | `datasets/flipkart/legal_metrology/train/images/WhatsApp-Image-2026-08-29-at-13-53-19-1-_jpeg_jpg.rf.4b55f9d32a92c24d95d1d20b47390710.jpg`: `{'net_content': "invalid_unit('20 Strips')"}`