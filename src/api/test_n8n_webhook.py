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
    if sheet_id.startswith("http"):
        raise RuntimeError("GOOGLE_SHEETS_SPREADSHEET_ID should be the ID only, not a URL")

    df = pd.read_csv(ENRICHED_CSV)
    sample_row = df.iloc[0].fillna("").to_dict() if not df.empty else {}

    payload = {
        "source": "JobScope-AI",
        "spreadsheet_id": sheet_id,
        "target_tabs": ["jobs_enriched", "applications"],
        "total_enriched_rows": int(len(df)),
        "sample_job": sample_row,
    }

    resp = requests.post(webhook_url, json=payload, timeout=30)
    print(f"HTTP {resp.status_code}")
    print(resp.text[:500])
    resp.raise_for_status()


if __name__ == "__main__":
    main()
