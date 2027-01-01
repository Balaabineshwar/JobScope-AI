import json
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "config" / "boards.json"


def check_greenhouse(boards: list[str]) -> None:
    for token in boards:
        url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs"
        try:
            resp = requests.get(url, params={"content": "true"}, timeout=20)
            resp.raise_for_status()
            jobs = resp.json().get("jobs", [])
            print(f"[OK] Greenhouse '{token}': {len(jobs)} jobs")
        except Exception as exc:
            print(f"[FAIL] Greenhouse '{token}': {exc}")


def check_lever(companies: list[str]) -> None:
    for company in companies:
        url = f"https://api.lever.co/v0/postings/{company}"
        try:
            resp = requests.get(url, params={"mode": "json", "limit": 5}, timeout=20)
            resp.raise_for_status()
            data = resp.json()
            count = len(data) if isinstance(data, list) else 0
            print(f"[OK] Lever '{company}': {count} sample jobs (page 1)")
        except Exception as exc:
            print(f"[FAIL] Lever '{company}': {exc}")


def main() -> None:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    check_greenhouse(config.get("greenhouse_boards", []))
    check_lever(config.get("lever_companies", []))


if __name__ == "__main__":
    main()
