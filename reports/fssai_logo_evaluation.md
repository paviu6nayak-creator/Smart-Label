# FSSAI Logo Detector: Evaluation

Model: YOLOv8n, pretrained on COCO, fine-tuned on 67 logo images (76 hand-drawn boxes) plus 120 pasted-logo scenes per training run. Confidence threshold 0.40, a match needs IoU 0.5.

## Logo detection (4-fold cross-validation)

Each image was scored by a model that did not train on it or its near-duplicates.

| Measure | Result |
|---|---|
| Logos found (recall) | 75 of 76 (98.7%) |
| Correct detections (precision) | 75 of 77 (97.4%) |
| AP@0.5 | 0.999 |
| Images with at least one logo found | 67 of 67 |
| Photos without a logo wrongly flagged | 3 of 64 (4.7%) |

The final model, trained on all 67 images, flagged 1 of those 64 photos and 1 of the 100 synthetic text labels in `data/compliance/` (none of which draws the logo). Its recall cannot be measured, because no logo images were left out. Detection takes about 0.12 s per photo on a 2-core CPU.

## Licence number beside the logo

| Test | Result |
|---|---|
| Drawn labels with a logo (bare 14-digit number beside it) | 90 of 90 read exactly |
| Drawn labels with a 14-digit number but no logo | 0 of 30 taken as a licence |
| Dataset images with a visible number | 5 of 6 read exactly (one tiny number had one digit wrong) |

## Limits

- The 67 images are mostly web graphics with a large, clean logo. **Accuracy on photos of real packages is not measured** and is likely lower.
- The drawn labels are flat and sharp, so their 100% is a check of the pairing rule, not of OCR on real packs.
- The licence tests used RapidOCR. The app uses PaddleOCR, whose models could not be downloaded where this was run.
- The number is checked for length and first digit only, not against the FSSAI register.

The photos without a logo are the second half of the COCO128 sample; the first half was used as training backgrounds.
