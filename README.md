# JobScope AI — Job Market Intelligence & Application Tracker

An automated job ingestion, AI enrichment, and application tracking pipeline built for entry-level and junior **Data Analyst, Business Analyst, BI Analyst, SQL, Reporting, and MIS Analyst** roles in India.

## Problem Statement
Manually checking multiple company career boards every day is slow and repetitive. **JobScope AI** automates collecting, cleaning, deduplicating, and enriching job postings with structured metadata so you can focus on applying to best-fit roles and tracking progress in one place.

## Architecture
Public Job APIs (Greenhouse & Lever — 10 sources)
↓
Python API Collection (`src/api/fetch_jobs.py`)
↓
Pandas Cleaning, Deduplication & Filtering (`src/processing/clean_jobs.py`)
↓
Gemini API Enrichment + Local Caching (`src/ai/enrich_jobs_gemini.py`)
↓
n8n Cloud Webhook (`n8n/jobscope_sync_workflow.json`)
↓
Google Sheets Tracker (`jobs_enriched` & `applications` tabs)

## Tech Stack
- **Language:** Python 3.x
- **Data Processing:** Pandas, NumPy, Requests, python-dotenv
- **AI Enrichment:** Google Gemini API (`gemini-3.1-flash-lite`, Free Tier)
- **Automation:** n8n Cloud (Webhook -> Split Out -> Google Sheets)
- **Storage & Tracking:** Google Sheets (`JobScope AI — Tracker`)

## Configured Job Sources (10 Total)
Defined in `config/boards.json`:
- **Greenhouse (7):** Stripe, Figma, Razorpay, InMobi, Zenoti, HackerRank, Sigmoid
- **Lever (3):** Paytm, Meesho, CRED

## Project Structure
- `config/boards.json` — Greenhouse & Lever board identifiers
- `data/raw/` — Raw JSON snapshots (gitignored)
- `data/processed/` — Cleaned & enriched CSVs + cache (gitignored)
- `n8n/jobscope_sync_workflow.json` — Exported n8n Cloud workflow
- `src/api/fetch_jobs.py` — Fetches jobs with `?content=true` & retry logic
- `src/api/sync_to_n8n.py` — Sends enriched rows to n8n webhook with retries
- `src/api/test_n8n_webhook.py` — Webhook connectivity test
- `src/api/verify_boards.py` — Verifies configured board identifiers
- `src/processing/clean_jobs.py` — Normalizes, deduplicates & filters target roles
- `src/processing/inspect_filtered.py` — Inspects filtered analyst roles
- `src/ai/enrich_jobs_gemini.py` — Extracts structured fields + collision-safe cache
- `src/ai/test_gemini_one.py` — Single-job Gemini API test
- `.env.example` — Required environment variables template
- `.gitignore` — Ignored runtime artifacts and secrets
- `README.md` — Project documentation
- `requirements.txt` — Python dependencies

## Setup Instructions

### 1. Clone & Install Dependencies
```powershell
git clone https://github.com/Balaabineshwar/JobScope-AI.git
cd JobScope-AI
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
### 2. Configure Environment Variables
Copy `.env.example` to `.env` and fill in your values:
- `GEMINI_API_KEY` — Google AI Studio API key for Gemini enrichment
- `GEMINI_MODEL` — Defaults to `gemini-3.5-flash-lite` (note: `gemini-3.1-flash-lite` is scheduled for retirement on May 7, 2027)
- `N8N_WEBHOOK_URL` — Your n8n Cloud Webhook URL (`webhook-test` for manual tests, `webhook` when published)
- `GOOGLE_SHEETS_SPREADSHEET_ID` — ID of your target Google Sheet
- `GOOGLE_SHEETS_TARGET_TAB` — Target tab name (`jobs_enriched`)

### 3. Run the Pipeline
```powershell
# Verify all 10 configured job boards respond properly
python .\src\api\verify_boards.py

# Fetch raw job postings (Greenhouse & Lever)
python .\src\api\fetch_jobs.py

# Clean, normalize, deduplicate, and filter target analyst roles
python .\src\processing\clean_jobs.py

# Enrich filtered roles using Gemini API + local JSON cache
python .\src\ai\enrich_jobs_gemini.py

# Push enriched rows to n8n Cloud webhook -> Google Sheets
python .\src\api\sync_to_n8n.py

