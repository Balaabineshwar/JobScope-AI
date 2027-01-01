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
OUT_JSON = ROOT / "data" / "processed" / "gemini_sample_test.json"
DEBUG_JSON = ROOT / "data" / "processed" / "gemini_debug_raw.json"


def extract_json_object(text: str) -> dict:
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return json.loads(cleaned)


def main() -> None:
    load_dotenv(ENV_PATH)
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    model = (os.getenv("GEMINI_MODEL") or "gemini-helium").strip()

    if not api_key or api_key == "paste_your_copied_key_here":
        raise RuntimeError("Missing GEMINI_API_KEY in .env")

    df = pd.read_csv(INPUT_CSV)
    if df.empty:
        raise RuntimeError(f"No rows found in {INPUT_CSV}")

    row = df.iloc[0]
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

    last_exc = None
    body = None
    for attempt in range(1, 3):
        try:
            resp = requests.post(
                url,
                params={"key": api_key},
                json=payload,
                timeout=(15, 120),
            )
            if resp.status_code != 200:
                print(f"[ERROR] HTTP {resp.status_code}: {resp.text[:800]}")
                resp.raise_for_status()
            body = resp.json()
            break
        except requests.ReadTimeout as exc:
            last_exc = exc
            print(f"[WARN] Read timed out on attempt {attempt}; waiting 5s before retry...")
            time.sleep(5)
    if body is None:
        raise last_exc

    candidates = body.get("candidates") or []
    finish_reason = candidates[0].get("finishReason") if candidates else None
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []

    non_thought = "".join(p.get("text", "") for p in parts if isinstance(p, dict) and not p.get("thought"))
    all_text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
    raw_text = non_thought or all_text

    if not raw_text.strip():
        DEBUG_JSON.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[WARN] Empty text returned (finishReason={finish_reason}). Saved debug to {DEBUG_JSON}")
        print("Parts summary:", [{"keys": list(p.keys()), "thought": p.get("thought")} for p in parts if isinstance(p, dict)])
        return

    parsed = extract_json_object(raw_text)
    result = {
        "job_id": str(row.get("job_id", "")),
        "company": str(row.get("company", "")),
        "title": str(row.get("title", "")),
        "location": str(row.get("location", "")),
        "model_used": model,
        "extracted": parsed,
    }

    OUT_JSON.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[SAVED] {OUT_JSON}")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
