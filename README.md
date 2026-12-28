# Smart Product Verification System

AI-powered food product label verification system built with free and open-source tools. Smart Label scans product barcodes, looks up product metadata, reads label images with OCR, extracts structured fields, and validates nutrition/claim consistency.

## Project Structure

- `backend/app/`: FastAPI application (`main.py`, `config.py`, `routers/`, `services/`)
- `frontend/`: React website
- `src/`: Data preparation and evaluation scripts
- `data/`: PackSense product data, splits and synthetic test labels
- `reports/`: Experiment and verification outputs
- `tests/`: Automated tests

## Open the website

You need [Python 3.11](https://www.python.org/downloads/) and [Node.js 24](https://nodejs.org/) (the locked ZXing dependency requires Node.js 24 or newer). Run these in PowerShell from the project folder.

First time only:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
cd frontend
npm ci
npm run build
cd ..
```

Every time:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app
```

Then open <http://127.0.0.1:8000>. The first label analysis downloads the OCR models, so it needs internet and takes longer.

The website uses one **Scan & Analyze** flow: optionally scan or enter a barcode, then upload the label photos. A barcode number is shown in results only when a scanner or OCR detection supplies it; otherwise that row is omitted.

On macOS or Linux, use `.venv/bin/python` instead of `.\.venv\Scripts\python.exe`.

### While changing the website

Keep the API running, and in a second window:

```powershell
cd frontend
npm run dev
```

Open <http://localhost:5173>.

## Settings

Copy `.env.example` to `.env` to change API keys, allowed origins, the photo size limit or the request limit.

## Deploy with Docker

```powershell
docker build -t smart-label .
docker run -p 8000:8000 --env-file .env smart-label
```

There is no login. Add one before sharing a public address with people you do not know. Camera scanning needs HTTPS anywhere other than your own computer.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Download a PDF Report

Use **Download PDF Report** under the results on the website. To call the API directly instead, start the server, open <http://127.0.0.1:8000/docs>, expand `POST /verify/report.pdf`, click **Try it out**, add one or more photos of the same product (up to 8), click **Execute**, then **Download file**.

## Label Declaration Checks

`POST /verify` returns a `compliance` object, and the PDF lists each FSSAI (2020) and Legal Metrology (2011) declaration as True or False. False means "not found in the readable photos", so upload every side of the package. Unclear photos are listed in `unreadable_photos`. This is an automated screening aid, not a legal compliance certificate.

### Synthetic test data

`data/compliance/` holds 100 computer-drawn labels with a known True/False answer for every check. They test the rules, not accuracy on real packages.

```powershell
python src/eval/make_compliance_dataset.py
python src/eval/eval_compliance.py
```

To measure the deterministic field extractor without running OCR, use the companion harness (the result is saved in `reports/extraction_synthetic_text.md`):

```powershell
python src/eval/eval_extraction_synthetic.py
```

These synthetic scores measure rules and extraction on computer-drawn labels, not end-to-end OCR or LLM accuracy on real packages.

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

## LLM Auto-Router Configuration

- **Offline / CI default**: `LLM_PROVIDER=none`
- **Recommended primary provider**: `LLM_PROVIDER=groq` (`GROQ_API_KEY` in `.env`, `GROQ_MODEL=qwen/qwen3.8-27b`)
- **Automatic secondary fallback**: `gemini` (`GEMINI_API_KEY` in `.env`, `GEMINI_MODEL=gemini-3.8-flash`)

## Evaluation

Evaluation needs `data/answer_key.csv` and the images under `datasets/`. Neither is in this repository, so add your own copies first. Reference lookup uses `data/packsense_india_usable.csv`.

```powershell
# Evaluate on tuning split (default, uses data/ocr_cache/ and data/llm_cache/)
.\.venv\Scripts\python.exe src\eval\run_eval.py --split tuning
```
