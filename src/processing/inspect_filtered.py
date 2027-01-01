from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "data" / "processed" / "jobs_india_target_roles.csv"


def main() -> None:
    if not PATH.exists():
        print(f"[ERROR] Missing {PATH}")
        return

    df = pd.read_csv(PATH)
    print(f"Total filtered rows: {len(df)}")
    if df.empty:
        return

    cols = [c for c in ["company", "title", "location", "department", "job_url"] if c in df.columns]
    for idx, row in df[cols].iterrows():
        print(f"\n--- Row {idx + 1} ---")
        for col in cols:
            print(f"{col}: {row[col]}")


if __name__ == "__main__":
    main()
