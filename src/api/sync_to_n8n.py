import os
from pathlib import Path
from dotenv import load_dotenv
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = ROOT / ".env"
ENRICHED_CSV = ROOT / "data" / "processed" / "jobs_enriched.csv"


def main() -> None:
    load_dotenv(ENV_PATH)
    webhook_url = (os.getenv("N8N_WEBHOOK_URL") or "").strip()
    sheet_id = (os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID") or "").strip()

    if not webhook_url:
        raise RuntimeError("Missing N8N_WEBHOOK_URL in .env")
    if not sheet_id or sheet_id.startswith("http"):
        raise RuntimeError("GOOGLE_SHEETS_SPREADSHEET_ID must be the ID only, not a URL")

    df = pd.read_csv(ENRICHED_CSV)
    if df.empty:
        raise RuntimeError(f"No rows found in {ENRICHED_CSV}")

    records = df.fillna("").to_dict(orient="records")
    payload = {
        "source": "JobScope-AI",
        "spreadsheet_id": sheet_id,
        "target_tab": "jobs_enriched",
        "total_rows": len(records),
        "jobs": records,
    }

    resp = requests.post(webhook_url, json=payload, timeout=45)
    print(f"HTTP {resp.status_code} (sent {len(records)} rows)")
    print(resp.text[:500])
    resp.raise_for_status()


if __name__ == "__main__":
    main()
