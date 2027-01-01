import html
import json
from pathlib import Path
import re
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"

INDIA_KEYWORDS = [
    "india",
    "bengaluru",
    "bangalore",
    "chennai",
    "hyderabad",
    "coimbatore",
    "pune",
    "mumbai",
    "delhi",
    "ncr",
    "gurugram",
    "gurgaon",
    "noida",
    "kolkata",
    "ahmedabad",
    "jaipur",
    "kochi",
    "thiruvananthapuram",
    "tiruchirapalli",
    "trichy",
    "salem",
    "vellore",
]

ROLE_KEYWORDS = [
    "data analyst",
    "junior data analyst",
    "business analyst",
    "associate business analyst",
    "bi analyst",
    "business intelligence",
    "power bi",
    "sql developer",
    "reporting analyst",
    "mis analyst",
    "analytics associate",
    "product analyst",
    "operations analyst",
]


def strip_html(raw_html: str) -> str:
    if not raw_html:
        return ""
    text = html.unescape(raw_html)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def latest_raw_files() -> list[Path]:
    latest_by_key: dict[tuple[str, str], Path] = {}
    for path in sorted(RAW_DIR.glob("*.json")):
        parts = path.stem.split("_")
        if len(parts) < 3:
            continue
        source = parts[0]
        identifier = "_".join(parts[1:-1])
        latest_by_key[(source, identifier)] = path
    return [latest_by_key[k] for k in sorted(latest_by_key)]


def parse_file(path: Path) -> list[dict]:
    parts = path.stem.split("_")
    source = parts[0]
    identifier = "_".join(parts[1:-1])
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows: list[dict] = []

    if source == "greenhouse" and isinstance(payload, dict):
        for job in payload.get("jobs", []):
            loc = (job.get("location") or {}).get("name") or ""
            depts = [d.get("name", "") for d in (job.get("departments") or []) if d.get("name")]
            rows.append(
                {
                    "source": "greenhouse",
                    "company": identifier,
                    "job_id": str(job.get("id", "")),
                    "title": (job.get("title") or "").strip(),
                    "location": loc.strip(),
                    "department": ", ".join(depts),
                    "updated_at": job.get("updated_at") or "",
                    "job_url": (job.get("absolute_url") or "").strip(),
                    "description_text": strip_html(job.get("content") or ""),
                }
            )
    elif source == "lever" and isinstance(payload, list):
        for job in payload:
            cats = job.get("categories") or {}
            created_ms = job.get("createdAt")
            updated_iso = ""
            if isinstance(created_ms, (int, float)):
                updated_iso = pd.to_datetime(created_ms, unit="ms", utc=True).isoformat()
            rows.append(
                {
                    "source": "lever",
                    "company": identifier,
                    "job_id": str(job.get("id", "")),
                    "title": (job.get("text") or "").strip(),
                    "location": (cats.get("location") or "").strip(),
                    "department": (cats.get("team") or cats.get("department") or "").strip(),
                    "updated_at": updated_iso,
                    "job_url": (job.get("hostedUrl") or "").strip(),
                    "description_text": strip_html(job.get("description") or ""),
                }
            )
    return rows


def contains_any(text: str, keywords: list[str]) -> bool:
    lowered = (text or "").lower()
    return any(kw in lowered for kw in keywords)


def deduplicate_jobs(df: pd.DataFrame) -> pd.DataFrame:
    # 1. Primary identity: (source, job_id)
    deduped = df.drop_duplicates(subset=["source", "job_id"], keep="first").copy()

    # 2. Secondary identity: job_url only when non-empty
    url_series = deduped["job_url"].fillna("").astype(str).str.strip()
    has_url = url_series != ""

    with_url = deduped[has_url].drop_duplicates(subset=["job_url"], keep="first")
    without_url = deduped[~has_url]

    return pd.concat([with_url, without_url], ignore_index=True)


def main() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    files = latest_raw_files()
    all_rows: list[dict] = []
    for f in files:
        all_rows.extend(parse_file(f))

    df = pd.DataFrame(all_rows)
    if df.empty:
        print("[WARN] No job rows found in latest raw files.")
        return

    df["company"] = df["company"].str.strip().str.title()
    df["location"] = df["location"].replace("", np.nan).fillna("Unknown")
    df["department"] = df["department"].replace("", np.nan).fillna("Unknown")
    df["job_url"] = df["job_url"].fillna("").astype(str).str.strip()
    df["updated_at_parsed"] = pd.to_datetime(df["updated_at"], errors="coerce", utc=True)

    before_dedup = len(df)
    df = deduplicate_jobs(df)
    after_dedup = len(df)

    df["is_india_or_remote"] = df.apply(
        lambda r: contains_any(r["location"], INDIA_KEYWORDS)
        or ("remote" in str(r["location"]).lower() and "india" in str(r["description_text"]).lower()),
        axis=1,
    )
    df["is_target_role"] = df["title"].apply(lambda t: contains_any(t, ROLE_KEYWORDS))

    all_path = PROCESSED_DIR / "jobs_standardized.csv"
    filtered_path = PROCESSED_DIR / "jobs_india_target_roles.csv"

    df.to_csv(all_path, index=False, encoding="utf-8")
    filtered = df[df["is_india_or_remote"] & df["is_target_role"]].copy()
    filtered.to_csv(filtered_path, index=False, encoding="utf-8")

    print(f"[OK] Files processed: {len(files)}")
    print(f"[OK] Standardized rows: {after_dedup} (dropped {before_dedup - after_dedup} duplicates)")
    print(f"[OK] India/Remote matches: {int(df['is_india_or_remote'].sum())}")
    print(f"[OK] Target role matches: {int(df['is_target_role'].sum())}")
    print(f"[OK] Filtered India + Target Role rows: {len(filtered)}")
    print(f"[SAVED] {all_path}")
    print(f"[SAVED] {filtered_path}")


if __name__ == "__main__":
    main()
