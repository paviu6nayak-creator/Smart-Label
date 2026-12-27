# Smart Label

AI-powered food product label verification system built with free and open-source tools. Smart Label scans product barcodes, looks up product metadata, reads label images with OCR, extracts structured fields, and validates nutrition/claim consistency.

## Project Structure

- `backend/app/`: FastAPI application (`main.py`, `config.py`, `routers/`, `services/`, `models/`)
- `src/`: Data preparation and experiment scripts
- `data/`: Filtered/processed datasets
- `datasets/`: Raw downloaded datasets
- `reports/`: Experiment and verification outputs
- `tests/`: Automated tests

## Setup & Run

1. Activate the virtual environment:
   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```
2. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
3. Start the API server:
   ```powershell
   uvicorn backend.app.main:app --reload
   ```
4. Check health:
   ```powershell
   Invoke-RestMethod http://127.0.0.1:8000/health
   ```

<<<<<<< HEAD
## Download a PDF Report

Start the server, open <http://127.0.0.1:8000/docs>, expand `POST /verify/report.pdf`, click **Try it out**, add one or more photos of the same product (up to 8), click **Execute**, then **Download file**.

## Label Declaration Checks

`POST /verify` returns a `compliance` object, and the PDF lists each FSSAI (2020) and Legal Metrology (2011) declaration as True or False. False means "not found in the readable photos", so upload every side of the package. Unclear photos are listed in `unreadable_photos`. This is an automated screening aid, not a legal compliance certificate.

### Synthetic test data

`data/compliance/` holds 100 computer-drawn labels with a known True/False answer for every check. They test the rules, not accuracy on real packages.

```powershell
python src/eval/make_compliance_dataset.py
python src/eval/eval_compliance.py
```

### Real photos for improving the checks

```powershell
python src/fetch_off_india.py --count 100
```

This saves photos to `data/off_india/` with blank answer sheets. Fill each check with `1` (present), `0` (absent) or leave it blank, then:

```powershell
python src/eval/eval_compliance.py --data data/off_india --labels tuning.csv
```

Fix rules using `tuning.csv` only; run `--labels holdout.csv` to measure the result. Photos are CC BY-SA, from Open Food Facts contributors.

### Your own photos

Put each product's photos in `data/my_photos/<product name>/`, using the name printed on the pack as the folder name. Then:

```powershell
python src/make_answer_sheet.py
```

Fill `tuning.csv` and `holdout.csv` with `1`, `0` or blank, then:

```powershell
python src/eval/eval_compliance.py --data data/my_photos --labels tuning.csv
```

Fix rules using `tuning.csv` only, and measure with `holdout.csv`.

=======
>>>>>>> tejas-smart-label
## LLM Auto-Router Configuration

- **Offline / CI default**: `LLM_PROVIDER=none`
- **Recommended primary provider**: `LLM_PROVIDER=groq` (`GROQ_API_KEY` in `.env`, `GROQ_MODEL=qwen/qwen3.8-27b`)
- **Automatic secondary fallback**: `gemini` (`GEMINI_API_KEY` in `.env`, `GEMINI_MODEL=gemini-3.8-flash`)

## Evaluation

Evaluation needs `data/answer_key.csv`, and reference lookup also uses `data/packsense_india_usable.csv`.

```powershell
# Evaluate on tuning split (default, uses data/ocr_cache/ and data/llm_cache/)
.\.venv\Scripts\python.exe src\eval\run_eval.py --split tuning
```
