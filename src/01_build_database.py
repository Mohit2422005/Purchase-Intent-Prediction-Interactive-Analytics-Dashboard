"""Step 1 - Clean the raw CSV and load it into a SQLite database.

Reads  : data/raw/online_shoppers_intention.csv
Writes : db/shoppers.db  (tables: dim_month, sessions; views: v_sessions_enriched,
         v_kpi_overall, v_conversion_by_segment, v_conversion_month_visitor)
         reports/data_cleaning_log.txt
"""
from pathlib import Path
import sqlite3

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_CSV = ROOT / "data" / "raw" / "online_shoppers_intention.csv"
DB_PATH = ROOT / "db" / "shoppers.db"
SQL_DIR = ROOT / "sql"
LOG_PATH = ROOT / "reports" / "data_cleaning_log.txt"

# The raw file spells June as "June" but every other month as a 3-letter code.
MONTH_NUM = {
    "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6, "June": 6,
    "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12,
}

COLUMN_MAP = {
    "Administrative": "administrative_pages",
    "Administrative_Duration": "administrative_seconds",
    "Informational": "informational_pages",
    "Informational_Duration": "informational_seconds",
    "ProductRelated": "product_pages",
    "ProductRelated_Duration": "product_seconds",
    "BounceRates": "bounce_rate",
    "ExitRates": "exit_rate",
    "PageValues": "page_value",
    "SpecialDay": "special_day",
    "OperatingSystems": "operating_system",
    "Browser": "browser",
    "Region": "region",
    "TrafficType": "traffic_type",
    "VisitorType": "visitor_type",
    "Weekend": "is_weekend",
    "Revenue": "purchased",
}


def clean(raw: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    log: list[str] = []
    df = raw.copy()
    log.append(f"Raw rows: {len(df):,}   columns: {df.shape[1]}")

    # 1. Missing values -------------------------------------------------------
    nulls = int(df.isna().sum().sum())
    log.append(f"Missing values: {nulls}")
    if nulls:
        raise ValueError("Unexpected missing values - decide on an imputation rule first.")

    # 2. Exact duplicate rows -------------------------------------------------
    # The file has no session id, so identical rows cannot be proven to be
    # different visits. They are dropped (conservative) and the count is logged.
    dups = int(df.duplicated().sum())
    df = df.drop_duplicates().reset_index(drop=True)
    log.append(f"Exact duplicate rows dropped: {dups}")

    # 3. Standardise names and types -----------------------------------------
    df["month_num"] = df["Month"].map(MONTH_NUM)
    if df["month_num"].isna().any():
        raise ValueError(f"Unmapped month labels: {df.loc[df['month_num'].isna(), 'Month'].unique()}")
    df = df.drop(columns="Month").rename(columns=COLUMN_MAP)
    df["is_weekend"] = df["is_weekend"].astype(int)
    df["purchased"] = df["purchased"].astype(int)
    df.insert(0, "session_id", range(1, len(df) + 1))

    # 4. Range checks (mirror the CHECK constraints in the schema) -----------
    assert df["bounce_rate"].between(0, 1).all()
    assert df["exit_rate"].between(0, 1).all()
    assert df["special_day"].between(0, 1).all()
    for col in ["administrative_pages", "informational_pages", "product_pages",
                "administrative_seconds", "informational_seconds", "product_seconds", "page_value"]:
        assert (df[col] >= 0).all(), f"negative values in {col}"

    months_present = sorted(int(m) for m in df["month_num"].unique())
    missing_months = sorted(set(range(1, 13)) - set(months_present))
    log.append(f"Clean rows: {len(df):,}")
    log.append(f"Purchase rate: {df['purchased'].mean():.2%}")
    log.append(f"Months present: {months_present}   months with NO data: {missing_months}")
    log.append("Visitor types: " + ", ".join(f"{k}={v}" for k, v in df["visitor_type"].value_counts().items()))

    ordered = ["session_id"] + [c for c in COLUMN_MAP.values() if c in df.columns]
    ordered.insert(ordered.index("special_day") + 1, "month_num")
    return df[ordered], log


def main() -> None:
    raw = pd.read_csv(RAW_CSV)
    df, log = clean(raw)

    DB_PATH.parent.mkdir(exist_ok=True)
    DB_PATH.unlink(missing_ok=True)  # always rebuild from scratch
    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA foreign_keys = ON")
    try:
        con.executescript((SQL_DIR / "01_schema.sql").read_text())
        df.to_sql("sessions", con, if_exists="append", index=False)
        con.executescript((SQL_DIR / "02_analysis_views.sql").read_text())
        con.commit()

        n_db = con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        fk_problems = con.execute("PRAGMA foreign_key_check").fetchall()
        assert n_db == len(df), "row count mismatch between DataFrame and database"
        assert not fk_problems, f"foreign key violations: {fk_problems}"
        log.append(f"Loaded into SQLite: {n_db:,} rows, 0 foreign-key violations")
    finally:
        con.close()

    LOG_PATH.parent.mkdir(exist_ok=True)
    LOG_PATH.write_text("\n".join(log) + "\n")
    print("\n".join(log))
    print(f"\nDatabase written to {DB_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
