import hashlib
import json
import os
from pathlib import Path
import time
from dotenv import load_dotenv
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = ROOT / ".env"
INPUT_CSV = ROOT / "data" / "processed" / "jobs_india_target_roles.csv"
SAMPLE_JSON = ROOT / "data" / "processed" / "gemini_sample_test.json"
CACHE_JSON = ROOT / "data" / "processed" / "gemini_cache.json"
OUT_CSV = ROOT / "data" / "processed" / "jobs_enriched.csv"

ALLOWED_SENIORITY = {"Fresher/Entry", "Mid", "Senior", "Leadership", "Unclear"}
ALLOWED_WORK_MODE = {"Remote", "Hybrid", "Onsite", "Unclear"}


def extract_json_object(text: str) -> dict:
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    data = json.loads(cleaned)
    if not isinstance(data, dict):
        raise ValueError("Gemini response JSON must be an object/dict.")
    return data


def parse_strict_bool(value, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        v = value.strip().lower()
        if v in ("true", "yes", "1"):
            return True
        if v in ("false", "no", "0", ""):
            return False
    return default


def parse_min_years(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value if value >= 0 else None
    if isinstance(value, str):
        v = value.strip()
        if not v or v.lower() in ("null", "none", "n/a", "unknown"):
            return None
        try:
            num = float(v)
            return int(num) if num.is_integer() else num
        except ValueError:
            return None
    return None


def validate_extraction(ext: dict) -> dict:
    seniority = str(ext.get("seniority_level") or "Unclear").strip()
    if seniority not in ALLOWED_SENIORITY:
        seniority = "Unclear"

    work_mode = str(ext.get("work_mode") or "Unclear").strip()
    if work_mode not in ALLOWED_WORK_MODE:
        work_mode = "Unclear"

    raw_skills = ext.get("required_skills")
    if isinstance(raw_skills, list):
        skills = [str(s).strip() for s in raw_skills if str(s).strip()]
    elif isinstance(raw_skills, str) and raw_skills.strip():
        skills = [s.strip() for s in raw_skills.split(",") if s.strip()]
    else:
        skills = []

    return {
        "seniority_level": seniority,
        "fresher_friendly": parse_strict_bool(ext.get("fresher_friendly"), default=False),
        "min_years_experience": parse_min_years(ext.get("min_years_experience")),
        "work_mode": work_mode,
        "required_skills": skills,
        "one_line_summary": str(ext.get("one_line_summary") or "").strip(),
    }


def load_cache() -> dict:
    cache = {}
    if CACHE_JSON.exists():
        try:
            cache = json.loads(CACHE_JSON.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            cache = {}
    if SAMPLE_JSON.exists():
        try:
            sample = json.loads(SAMPLE_JSON.read_text(encoding="utf-8"))
            jid = str(sample.get("job_id", "")).strip()
            ext = sample.get("extracted")
            if jid and isinstance(ext, dict) and jid not in cache:
                cache[jid] = ext
        except json.JSONDecodeError:
            pass
    return cache


def cache_key_for_row(row: pd.Series) -> str:
    source = str(row.get("source", "")).strip().lower()
    company = str(row.get("company", "")).strip().lower()
    jid = str(row.get("job_id", "")).strip()
    desc_norm = " ".join(str(row.get("description_text") or "").lower().split())
    desc_hash = hashlib.sha256(desc_norm.encode("utf-8")).hexdigest()[:12]
    if source and company and jid:
        return f"{source}:{company}:{jid}:{desc_hash}"
    return f"{jid}:{desc_hash}"


def call_gemini(api_key: str, model: str, row: pd.Series) -> dict:
    desc = str(row.get("description_text") or "")[:1500]
    prompt = f"""
Extract structured job intelligence ONLY from the text provided below.
Do NOT guess, assume, or invent skills, years of experience, work mode, or seniority that are not clearly supported by the posting.
- If experience is not explicitly stated, return null for min_years_experience.
- If skills are not clearly listed, return [] for required_skills.
- If seniority or work mode is unclear, return "Unclear".

Return ONLY valid JSON with these exact keys:
- seniority_level: one of ["Fresher/Entry", "Mid", "Senior", "Leadership", "Unclear"]
- fresher_friendly: boolean (true or false)
- required_skills: list of strings (tools, languages, BI, databases, domain skills)
- min_years_experience: number or null
- work_mode: one of ["Remote", "Hybrid", "Onsite", "Unclear"]
- one_line_summary: short factual string

Job Title: {row.get("title", "")}
Company: {row.get("company", "")}
Location: {row.get("location", "")}
Description:
{desc}
""".strip()

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "maxOutputTokens": 2048,
            "responseMimeType": "application/json",
        },
    }

    for attempt in range(1, 4):
        resp = requests.post(
            url,
            headers=headers,
            json=payload,
            timeout=(15, 120),
        )
        if resp.status_code == 200:
            body = resp.json()
            candidates = body.get("candidates") or []
            parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
            non_thought = "".join(p.get("text", "") for p in parts if isinstance(p, dict) and not p.get("thought"))
            all_text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
            raw_text = non_thought or all_text
            return validate_extraction(extract_json_object(raw_text))

        if resp.status_code in (429, 503) and attempt < 3:
            wait_s = 15 * attempt
            print(f"[WARN] HTTP {resp.status_code}; retrying in {wait_s}s...")
            time.sleep(wait_s)
            continue

        raise RuntimeError(f"Gemini HTTP {resp.status_code}: {resp.text[:500]}")

    raise RuntimeError("Exhausted Gemini retries")


def main() -> None:
    load_dotenv(ENV_PATH)
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    model = (os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip()

    if not api_key or api_key == "paste_your_copied_key_here":
        raise RuntimeError("Missing GEMINI_API_KEY in .env")
    if not INPUT_CSV.exists():
        raise FileNotFoundError(f"Missing input CSV: {INPUT_CSV}")

    df = pd.read_csv(INPUT_CSV)
    if df.empty:
        print(f"[WARN] No rows found in {INPUT_CSV}")
        return

    cache = load_cache()
    enriched_rows = []
    total = len(df)

    for idx, (_, row) in enumerate(df.iterrows()):
        key = cache_key_for_row(row)
        legacy_jid = str(row.get("job_id", "")).strip()

        if key in cache:
            ext = validate_extraction(cache[key])
            print(f"[CACHE] {row.get('company')} - {row.get('title')}")
        elif legacy_jid and legacy_jid in cache:
            ext = validate_extraction(cache[legacy_jid])
            cache[key] = ext
            CACHE_JSON.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"[CACHE] {row.get('company')} - {row.get('title')}")
        else:
            print(f"[API]   {row.get('company')} - {row.get('title')}")
            ext = call_gemini(api_key, model, row)
            cache[key] = ext
            CACHE_JSON.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
            if idx < total - 1:
                time.sleep(13)

        rec = row.to_dict()
        rec["ai_model"] = model
        rec["seniority_level"] = ext["seniority_level"]
        rec["fresher_friendly"] = ext["fresher_friendly"]
        rec["min_years_experience"] = ext["min_years_experience"]
        rec["work_mode"] = ext["work_mode"]
        rec["required_skills"] = " | ".join(ext["required_skills"])
        rec["one_line_summary"] = ext["one_line_summary"]
        enriched_rows.append(rec)

    out_df = pd.DataFrame(enriched_rows)
    out_df.to_csv(OUT_CSV, index=False, encoding="utf-8")
    print(f"[SAVED] {OUT_CSV} ({len(out_df)} rows)")
    print(out_df[["company", "title", "seniority_level", "fresher_friendly", "work_mode"]].to_string(index=False))


if __name__ == "__main__":
    main()

