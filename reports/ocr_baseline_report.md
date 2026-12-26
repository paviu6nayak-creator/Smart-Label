# PaddleOCR Baseline Report (Tuning Split Only)

- **Total tuning images**: 50
- **Succeeded**: 50
- **Failures**: 0
- **Average inference time**: 53.79 s/image
- **Average OCR confidence**: 0.7139


## 10-Image Comparison (Tuning Split: 4 `indian_off` + 6 `flipkart_legal_metrology`)

| # | Image | Source | Ground Truth (`answer_key.csv`) | Pretrained PaddleOCR Extract (Key Snippets) | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `8906010500559_nutrition.jpg` | `indian_off` | `sugar_per_100g=1.0`, `net_content=25 g` | `Nutriatal Iilorma6en* Per 100g \| Eng 465 Kcal \| Protein 21.8g \| Catotydratns 55.19 \| of wtich Suga 539 \| Fat 1749` | **Wrong** (`1.0g` read as `539` / `55.1g` as `55.19`) |
| 2 | `8901719134845_nutrition.jpg` | `indian_off` | `sugar_per_100g=25.5`, `net_content=45gm`, `allergens=gluten, milk` | `NUTAITIOKAL INFORIMATIONA \| 121491 \| AR.M5 \| ATE(O)` (avg_conf `0.454`) | **Missed** (nutrition values & allergens unreadable) |
| 3 | `8906010500023_ingredients.jpg` | `indian_off` | `ingredients`, `sugar_per_100g=0.8` | `INGREDIENTS: \| EDIBLEVEGETABLE \| POTATO (89%). \| OIL(PALMOLEIN), \| EDIBLE COMMONSALT (0.4%). \| PER 100g \| ENERGY` | **Right** (ingredients mostly right) / **Missed** (sugar value cut off) |
| 4 | `3948764032912_nutrition.jpg` | `indian_off` | `sugar_per_100g=9.8`, `net_content=250ml` | `PER100ml \| 40kcal \| CARBOHYDRATE 10g \| -TOTAL SUGARS 9.89 \| -ADDED SUGARS 9.89 \| SODIUM 14mg` | **Wrong / Partial** (`9.8g` read as `9.89`, `SODIUM` as `SODUM`, `g`→`9`) |
| 5 | `20260830_114745_jpg.rf.9c256707415f07b606957ce66d99c833.jpg` | `flipkart_legal_metrology` | `CONSUMER_CARE`, `EXPIRY_DATE`, `MANUFACTURER_DETAILS`, `MANUFACTURING_DATE`, `MRP_BLOCK`, `NET_QUANTITY`, `UNIT_SALE_PRICE` | `USP.Rs.0.44/9 \| M.R.P (in ₹): 22.00 \| MRP30.00 \| CUSTOMER CARE No. : 18003454439 \| OM OIL & FLOUR MILLS LTD. \| Cuttack-753010` | **Right** (MRP, USP, customer care, manufacturer captured; `g` in USP read as `9`) |
| 6 | `IMG-20260910-WA0072_jpg.rf.25f1eb7e9093bc4b09ee8b8067e0b7b2.jpg` | `flipkart_legal_metrology` | `CONSUMER_CARE`, `COUNTRY_OF_ORIGIN`, `MANUFACTURER_DETAILS`, `NET_QUANTITY` | `MADE IN INDIA \| MKTD. BY: HINDUSTAN UNILEVER LIMITED \| Net Wt.: 9 g \| TOLL FREE: 1800-10-22-221 \| LEVER.CARE@UNILEVER.COM` | **Right** (all 4 declared blocks captured cleanly, avg_conf `0.982`) |
| 7 | `20260830_111259_jpg.rf.e92b5e963398cd25867300b01dbbb2d3.jpg` | `flipkart_legal_metrology` | `CONSUMER_CARE`, `EXPIRY_DATE`, `MANUFACTURER_DETAILS`, `MANUFACTURING_DATE`, `MRP_BLOCK`, `NET_QUANTITY`, `UNIT_SALE_PRICE` | `Dabur India Ltd., \| Himachal Pradesh-174101 \| NET QUANTITY:` (only 14 lines) | **Missed** (MRP, Mfg/Exp dates, USP, and net quantity value missed) |
| 8 | `WhatsApp-Image-2026-08-29-at-13-21-17-1-_jpeg_jpg.rf.b81785a16766fba3225c0d84ee655b51.jpg` | `flipkart_legal_metrology` | `CONSUMER_CARE`, `GENERIC_NAME`, `MANUFACTURER_DETAILS`, `NET_QUANTITY` | `Net weight : 20 gm \| Toll-Free: 18005724144 \| care@asmitaorganicfarm.com \| Total Sugars (g) 0 \| Carbohydrate (g) 69.96` | **Right** (net weight, consumer care, nutrition mostly right; minor typos `tazes`, `hgvdents`) |
| 9 | `IMG-20260910-WA0059_jpg.rf.42c6292184983c1deecbdcbcd87a4e72.jpg` | `flipkart_legal_metrology` | `GENERIC_NAME`, `MRP_BLOCK`, `NET_QUANTITY`, `UNIT_SALE_PRICE` | `HHMAAS \| LIRT \| SP r U \| :100 \| (inc aes) \| statutory details pis refer to the individual Packs.` | **Missed / Wrong** (MRP, USP, and Net Quantity garbled or missed) |
| 10 | `WhatsApp-Image-2026-08-29-at-19-26-33_jpeg_jpg.rf.699be5502b30087c062a8534749c7033.jpg` | `flipkart_legal_metrology` | `CONSUMER_CARE`, `COUNTRY_OF_ORIGIN`, `GENERIC_NAME`, `MANUFACTURER_DETAILS`, `NET_QUANTITY` | `MADE IN INDIA \| MKTD. BY: HINDUSTAN UNILEVER LIMITED \| Net Wt.: \| 1800-10-22-221 \| LEVER.CAREOUNILEVER.COM` | **Right / Partial** (origin, manufacturer, care read; Net Wt. value `9 g` missed, `@`→`O`) |

## Top Observed Failure Patterns
1. **`g` misread as `9` on nutrition values and unit prices**: Seen in `8906010500559_nutrition.jpg` (`55.1g` → `55.19`, `17.4g` → `1749`), `3948764032912_nutrition.jpg` (`9.8g` → `9.89`, `0g` → `09`), and `20260830_114745` (`Rs.0.44/g` → `USP.Rs.0.44/9`).
2. **Low-resolution / blurry or compressed nutrition crops**: `8901719134845_nutrition.jpg` (Parle-G) produced garbled tokens (`NUTAITIOKAL INFORIMATIONA | 121491 | AR.M5`, avg_conf `0.454`), missing both sugar (`25.5g`) and allergens (`gluten, milk`).
3. **Glare / crinkled foil wrappers / curved packaging**: `20260830_111259` (Dabur) and `IMG-20260910-WA0059` lost MRP, manufacturing/expiry dates, and net quantity values (`(inc aes)`), leaving only partial headers.
4. **Missing spaces & character substitutions in dense small print**: Seen in `8906010500023_ingredients.jpg` (`EDIBLEVEGETABLE`, `COMMONSALT`), `3948764032912_nutrition.jpg` (`SODUM`, `ACIDRTY`), and `WhatsApp-Image-2026-08-29-at-19-26-33` (`LEVER.CAREOUNILEVER.COM` where `@` became `O`).
5. **Separated label-value pairing**: In `WhatsApp-Image-2026-08-29-at-19-26-33` and `20260830_111259`, field headers like `Net Wt.:` and `NET QUANTITY:` were detected, while the adjacent numeric value was missed or detached.
