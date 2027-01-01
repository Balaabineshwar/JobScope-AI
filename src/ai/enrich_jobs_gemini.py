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


def extract_json_object(text: str) -> dict:
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return json.loads(cleaned)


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
    if source and company and jid:
        return f"{source}:{company}:{jid}"
    return jid


def call_gemini(api_key: str, model: str, row: pd.Series) -> dict:
    desc = str(row.get("description_text") or "")[:1500]
    prompt = f"""
Extract structured job intelligence from this posting. Return ONLY valid JSON with these exact keys:
- seniority_level: one of ["Fresher/Entry", "Mid", "Senior", "Leadership", "Unclear"]
- fresher_friendly: boolean
- required_skills: list of strings (tools, languages, BI, databases, domain skills)
- min_years_experience: number or null
- work_mode: one of ["Remote", "Hybrid", "Onsite", "Unclear"]
- one_line_summary: short string

Job Title: {row.get("title", "")}
Company: {row.get("company", "")}
Location: {row.get("location", "")}
Description:
{desc}
""".strip()

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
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
            params={"key": api_key},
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
            return extract_json_object(raw_text)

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
    model = (os.getenv("GEMINI_MODEL") or "gemini-3.1-flash-lite").strip()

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
            ext = cache[key]
            print(f"[CACHE] {row.get('company')} - {row.get('title')}")
        elif legacy_jid and legacy_jid in cache:
            ext = cache[legacy_jid]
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

        skills = ext.get("required_skills") or []
        if not isinstance(skills, list):
            skills = [str(skills)]

        rec = row.to_dict()
        rec["ai_model"] = model
        rec["seniority_level"] = ext.get("seniority_level", "Unclear")
        rec["fresher_friendly"] = bool(ext.get("fresher_friendly", False))
        rec["min_years_experience"] = ext.get("min_years_experience")
        rec["work_mode"] = ext.get("work_mode", "Unclear")
        rec["required_skills"] = " | ".join(str(s).strip() for s in skills if str(s).strip())
        rec["one_line_summary"] = str(ext.get("one_line_summary", "")).strip()
        enriched_rows.append(rec)

    out_df = pd.DataFrame(enriched_rows)
    out_df.to_csv(OUT_CSV, index=False, encoding="utf-8")
    print(f"[SAVED] {OUT_CSV} ({len(out_df)} rows)")
    print(out_df[["company", "title", "seniority_level", "fresher_friendly", "work_mode"]].to_string(index=False))


if __name__ == "__main__":
    main()
