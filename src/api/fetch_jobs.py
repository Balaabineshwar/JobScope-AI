from datetime import datetime, timezone
import json
from pathlib import Path
import time
import requests

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "config" / "boards.json"
RAW_DIR = ROOT / "data" / "raw"
LOG_PATH = RAW_DIR / "fetch_errors.jsonl"


def log_error(source: str, identifier: str, url: str, error: str) -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "source": source,
        "identifier": identifier,
        "url": url,
        "error": error,
    }
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def request_with_retry(url: str, params: dict, retries: int = 3) -> requests.Response:
    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(url, params=params, timeout=25)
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


def save_raw(filename: str, payload: object) -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    out_path = RAW_DIR / filename
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path


def fetch_all() -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))

    for token in config.get("greenhouse_boards", []):
        url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs"
        try:
            resp = request_with_retry(url, {"content": "true"})
            data = resp.json()
            path = save_raw(f"greenhouse_{token}_{stamp}.json", data)
            print(f"[SAVED] {path.name} ({len(data.get('jobs', []))} jobs)")
        except Exception as exc:
            log_error("greenhouse", token, url, str(exc))
            print(f"[ERROR] Greenhouse '{token}': {exc}")

    for company in config.get("lever_companies", []):
        url = f"https://api.lever.co/v0/postings/{company}"
        all_jobs = []
        skip = 0
        limit = 100
        try:
            while True:
                resp = request_with_retry(url, {"mode": "json", "limit": limit, "skip": skip})
                page = resp.json()
                if not isinstance(page, list) or not page:
                    break
                all_jobs.extend(page)
                if len(page) < limit:
                    break
                skip += limit
            path = save_raw(f"lever_{company}_{stamp}.json", all_jobs)
            print(f"[SAVED] {path.name} ({len(all_jobs)} jobs)")
        except Exception as exc:
            log_error("lever", company, url, str(exc))
            print(f"[ERROR] Lever '{company}': {exc}")


if __name__ == "__main__":
    fetch_all()
