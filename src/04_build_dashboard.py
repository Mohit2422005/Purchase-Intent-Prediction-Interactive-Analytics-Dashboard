"""Step 4 - Build the interactive web dashboard (no Power BI needed).

Reads  : powerbi/*.csv, dashboard/template.html
Writes : dashboard/sessions.csv         compact per-session table (one row per session)
         dashboard/model.json           gain table, feature importance, metrics, labels
         dashboard/index.html           page that fetch()es the two files above (for hosting)
         dashboard/dashboard_standalone.html   ONE file with the data embedded: double-click to open
"""
from pathlib import Path
import json

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PB = ROOT / "powerbi"
OUT = ROOT / "dashboard"
TEMPLATE = OUT / "template.html"

VISITOR_CODE = {"Returning_Visitor": 0, "New_Visitor": 1, "Other": 2}
BAND_COLS = {"pb": "product_pages_band", "sb": "session_length_band", "vb": "page_value_band"}


def band_index(series: pd.Series) -> pd.Series:
    """'3. 16-40 pages' -> 2 (zero-based, keeps the logical order)."""
    return series.str.extract(r"^(\d)\.")[0].astype(int) - 1


def main() -> None:
    f = pd.read_csv(PB / "fact_sessions_scored.csv")
    dim_month = pd.read_csv(PB / "dim_month.csv")

    sessions = pd.DataFrame({
        "id": f["session_id"],
        "m": f["month_num"],
        "v": f["visitor_type"].map(VISITOR_CODE),
        "r": f["region"],
        "t": f["traffic_type"],
        "w": f["is_weekend"],
        "y": f["purchased"],
        "pb": band_index(f[BAND_COLS["pb"]]),
        "sb": band_index(f[BAND_COLS["sb"]]),
        "vb": band_index(f[BAND_COLS["vb"]]),
        "pp": f["product_pages"],
        "p": f["purchase_probability"].round(5),
        "d": f["score_decile"],
    })
    assert sessions.notna().all().all(), "unexpected missing values"
    csv_text = sessions.to_csv(index=False)

    present = sorted(f["month_num"].unique())
    months = [
        {"n": int(r.month_num), "abbr": r.month_abbr, "name": r.month_name}
        for r in dim_month.itertuples() if r.month_num in present
    ]
    run = pd.read_csv(PB / "model_run_info.csv").iloc[0].to_dict()
    model = {
        "months": months,
        "bands": {
            "pages": ["0-5 pages", "6-15 pages", "16-40 pages", "41+ pages"],
            "time": ["Under 1 min", "1-5 min", "5-15 min", "15+ min"],
            "value": ["Zero", "Low (<10)", "Medium (10-30)", "High (30+)"],
        },
        "gain": pd.read_csv(PB / "gain_table.csv").to_dict("records"),
        "importance": pd.read_csv(PB / "feature_importance.csv").to_dict("records"),
        "holdout": pd.read_csv(PB / "model_holdout_metrics.csv").to_dict("records"),
        "comparison": pd.read_csv(PB / "model_comparison.csv").to_dict("records"),
        "run": {k: (v.item() if hasattr(v, "item") else v) for k, v in run.items()},
    }

    OUT.mkdir(exist_ok=True)
    (OUT / "sessions.csv").write_text(csv_text)
    (OUT / "model.json").write_text(json.dumps(model, separators=(",", ":")))

    fragment = TEMPLATE.read_text()
    assert "/*EMBED*/" in fragment
    (OUT / "index.html").write_text(fragment.replace("/*EMBED*/", ""))

    embed = "window.__EMBED__=" + json.dumps({"csv": csv_text, "model": model}, separators=(",", ":")) + ";"
    standalone = (
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"></head><body>\n'
        + fragment.replace("/*EMBED*/", embed)
        + "\n</body></html>\n"
    )
    (OUT / "dashboard_standalone.html").write_text(standalone)

    for name in ["sessions.csv", "model.json", "index.html", "dashboard_standalone.html"]:
        print(f"dashboard/{name:<28} {(OUT / name).stat().st_size / 1024:8.0f} KB")
    print(f"{len(sessions):,} sessions, {len(months)} months present")


if __name__ == "__main__":
    main()
