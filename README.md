# JobScope AI — Job Market Intelligence & Application Tracker

Automated pipeline that fetches Data, Business, BI, SQL, Reporting, and MIS Analyst job listings (fresher to 2 years experience, India/remote), enriches each role using Google's Gemini API, and syncs the structured results to Google Sheets via n8n Cloud.

## Tech Stack
- **Python & Pandas** — ingestion, normalization, and batch syncing
- **REST APIs** — public job boards (11 configured sources in `boards.json`)
- **Gemini API (`gemini-3.1-flash-lite`)** — free-tier role enrichment with local caching (`gemini_cache.json`)
- **n8n Cloud** — webhook-triggered workflow (`JobScope AI — Sync`)
- **Google Sheets** — `jobs_enriched` (synced roles) and `applications` (manual tracking with status dropdown)

## Project Structure
- `src/clean_jobs.py` — normalizes and filters raw job listings
- `src/api/sync_to_n8n.py` — sends enriched rows from `jobs_enriched.csv` to the n8n webhook
- `n8n/jobscope_sync_workflow.json` — exported n8n workflow (Webhook -> Split Out -> Google Sheets Append/Update on `job_id`)
- `.env.example` — template for required environment variables (no secrets committed)

## Security & Billing Notes
- All API keys, webhook URLs, and spreadsheet IDs are stored in `.env` (excluded via `.gitignore`).
- Built strictly on free-tier quotas with no paid billing enabled.
