"""Step 3 - Export Power BI-ready tables from the SQL database to CSV.

Reads  : db/shoppers.db
Writes : powerbi/*.csv  (UTF-8, header row, one table per file)
"""
from pathlib import Path
import sqlite3

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "db" / "shoppers.db"
OUT_DIR = ROOT / "powerbi"

# file name -> SQL that produces it
EXPORTS = {
    "fact_sessions_scored": "SELECT * FROM v_scored_sessions ORDER BY session_id",
    "dim_month": "SELECT * FROM dim_month ORDER BY month_num",
    "conversion_by_segment": "SELECT * FROM v_conversion_by_segment ORDER BY dimension, sort_order, segment",
    "conversion_month_visitor": "SELECT * FROM v_conversion_month_visitor ORDER BY month_num, visitor_type",
    "gain_table": "SELECT * FROM gain_table ORDER BY scenario, score_decile",
    "feature_importance": "SELECT * FROM feature_importance ORDER BY scenario, rank",
    "model_comparison": "SELECT * FROM model_comparison",
    "model_holdout_metrics": "SELECT * FROM model_holdout_metrics",
    "model_run_info": "SELECT * FROM model_run_info",
}


def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    try:
        for name, query in EXPORTS.items():
            df = pd.read_sql(query, con)
            path = OUT_DIR / f"{name}.csv"
            df.to_csv(path, index=False, encoding="utf-8")
            print(f"{path.relative_to(ROOT)!s:<45} {len(df):>7,} rows  {df.shape[1]:>2} cols")
    finally:
        con.close()


if __name__ == "__main__":
    main()
