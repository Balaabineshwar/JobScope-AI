import os
from pathlib import Path
import time
from dotenv import load_dotenv
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = ROOT / ".env"
ENRICHED_CSV = ROOT / "data" / "processed" / "jobs_enriched.csv"


def post_with_retry(url: str, payload: dict, retries: int = 3) -> requests.Response:
    for attempt in range(1, retries + 1):
        try:
            resp = requests.post(url, json=payload, timeout=45)
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(2 ** attempt)
                continue
            resp.raise_for_status()
            return resp
        except requests.RequestException:
            if attempt == retries:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError("Unreachable retry state")


def main() -> None:
    load_dotenv(ENV_PATH)
    webhook_url = (os.getenv("N8N_WEBHOOK_URL") or "").strip()
    sheet_id = (os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID") or "").strip()
    target_tab = (os.getenv("GOOGLE_SHEETS_TARGET_TAB") or "jobs_enriched").strip()

    if not webhook_url:
        raise RuntimeError("Missing N8N_WEBHOOK_URL in .env")
    if not sheet_id or sheet_id.startswith("http"):
        raise RuntimeError("GOOGLE_SHEETS_SPREADSHEET_ID must be the ID only, not a URL")
    if not ENRICHED_CSV.exists():
        raise FileNotFoundError(f"Missing enriched CSV: {ENRICHED_CSV}")

    df = pd.read_csv(ENRICHED_CSV)
    if df.empty:
        raise RuntimeError(f"No rows found in {ENRICHED_CSV}")

    records = df.astype(object).fillna("").to_dict(orient="records")
    payload = {
        "source": "JobScope-AI",
        "spreadsheet_id": sheet_id,
        "target_tab": target_tab,
        "total_rows": len(records),
        "jobs": records,
    }

    resp = post_with_retry(webhook_url, payload)
    print(f"HTTP {resp.status_code} (sent {len(records)} rows to '{target_tab}')")
    print(resp.text[:500])


if __name__ == "__main__":
    main()
