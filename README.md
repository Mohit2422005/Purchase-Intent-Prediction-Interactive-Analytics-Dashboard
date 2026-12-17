# Purchase Intent Prediction & Interactive Analytics Dashboard

An end-to-end machine learning and business intelligence project built with **Python**, **SQLite**, and **HTML/SVG/JavaScript** that analyzes **12,205 e-commerce browsing sessions** to identify who buys, when they buy, and how accurately a model can prioritize high-intent visitors.

> **Analysed by:** Mohit S S · **Reg. No:** `311623243031` · **Institution:** Misrimal Navajee Munoth Jain Engineering College

---

## Key Business & Model Highlights

| Metric | Result |
|---|---|
| **Raw Dataset** | 12,330 sessions, 18 attributes (UCI Dataset #468 — *Online Shoppers Purchasing Intention*, Sakar et al., 2019) |
| **Cleaned Dataset** | **12,205 unique sessions** (0 missing values; 125 exact duplicate rows removed) |
| **Overall Conversion Rate** | **15.63%** (1,908 purchases / 10,297 non-purchases) |
| **Selected Model** | `HistGradientBoostingClassifier` (5-fold CV, stratified 80/20 hold-out, `random_state=42`) |
| **Performance (With Page Value)** | Hold-out **ROC-AUC: 0.938** · **PR-AUC: 0.757** · Precision: **66%** · Recall: **73%** · F1: **0.69** |
| **Performance (Without Page Value)** | Hold-out **ROC-AUC: 0.787** · **PR-AUC: 0.367** · Precision: **33%** · Recall: **65%** |
| **Targeting Lift (Top 20% Scored)** | Captures **48%** of purchases pre-checkout (**2.4x lift**) and **78%** with page value (**3.9x lift**) |
| **Decision Cut-off** | **0.3549** (maximizes out-of-fold F1 score) |

> **Methodological Caveat (`page_value`):** `page_value` reflects the historical value of pages visited prior to a transaction and strongly correlates with checkout pages. The dashboard includes a **"With / Without page value"** toggle so stakeholders can evaluate realistic early-session targeting before checkout.

---

## Dashboard Features

- **4 Interactive Views:**
  1. **Overview:** Conversion KPIs and breakdowns by month, visitor type, top 10 traffic sources, and weekday vs. weekend.
  2. **What Drives Purchases:** Conversion by product pages viewed, time on site, page value, month x visitor heatmap, and permutation feature importance.
  3. **Targeting & Model:** Hold-out confusion matrix & metrics, cumulative gain lift curve, score deciles, interactive probability cut-off slider, and a **paginated Sessions Explorer** (Top 50 or all 12,205 filtered sessions).
  4. **Data Dictionary:** Manager-friendly documentation of data source, cleaning steps, normalization/scaling rules, modeling caveats, and a **searchable, paginated 27-field dictionary**.
- **Global Filtering & Table/Chart Toggle:** Filter across Month, Visitor Type, and Region; toggle any chart to a data table.
- **Direct Offline PDF Export (`Export`):** Generates and downloads a multi-page `purchase_intent_report.pdf` directly in the browser with active filter context, executive KPIs, **Business Strategy & Actionable Takeaways**, data preparation summary, and plain-English descriptions for all 11 visuals.
- **Zero-Server Standalone Option:** Open `dashboard/dashboard_standalone.html` directly in any modern browser.

---

## Business Strategy Summary (For Non-Technical Stakeholders)

1. **Focus Budget on Top-Scoring Visitors (2.4x–3.9x Lift):** Target incentives at the top 20% of scored visits instead of discounting all traffic.
2. **Trigger Offers After Real Engagement:** Sessions under 1 minute convert at **2.4%** vs. **23.0%** for 15+ minute sessions; 0–5 product pages convert at **4.5%** vs. **24.1%** for 41+ product pages.
3. **Align Spend with Seasonality & Visitor Mix:** Conversion peaks in **November (25.5%)** vs. **10–11%** in March, May, and June. **New visitors convert at 24.9%** vs. **14.1%** for returning visitors (who drive ~85% of traffic).

---

## Data Pipeline & Normalization

1. **Cleaning (`src/01_build_database.py` & `sql/01_schema.sql`):**
   - Verified 0 missing values across all 18 columns.
   - Removed 125 exact duplicates (`12,330` -> `12,205` sessions).
   - Standardized `"June"` -> `"Jun"` (`dim_month`); note that January (`1`) and April (`4`) are absent in the source dataset.
   - Cast boolean flags (`Weekend`, `Revenue`) to `0`/`1` and enforced SQLite `CHECK` constraints.
2. **Feature Engineering & Preprocessing (`sql/01_schema.sql` & `src/02_train_model.py`):**
   - Engineered `total_pages`, `total_seconds`, `seconds_per_page`, `product_page_share`, and manager-friendly bands (`product_pages_band`, `session_length_band`, `page_value_band`).
   - Applied `log1p` + `StandardScaler` to skewed numeric features and `StandardScaler` to bounded ratios for **Logistic Regression** only; tree-based models (**HistGradientBoosting**, **RandomForest**) use unscaled numeric inputs. Categoricals are one-hot encoded (`OneHotEncoder`).
   - Generated out-of-fold (OOF) probabilities so no session is scored by a model that trained on it.

---

## Project Structure

```text
purchase_intent_project/
├── data/raw/online_shoppers_intention.csv   # Raw UCI dataset (12,330 rows)
├── sql/
│   ├── 01_schema.sql                        # SQLite schema, CHECK constraints, enriched view
│   ├── 02_analysis_views.sql                # Segment conversion & KPI views
│   └── 03_scored_views.sql                  # Model scores joined to sessions
├── src/
│   ├── 01_build_database.py                 # Clean & load SQLite database
│   ├── 02_train_model.py                    # 5-fold CV comparison, hold-out eval, OOF scoring
│   ├── 03_export_powerbi.py                 # Export Power BI CSVs
│   └── 04_build_dashboard.py                # Build index.html & dashboard_standalone.html
├── dashboard/
│   ├── template.html                        # Dashboard source template
│   ├── index.html                           # Web dashboard (loads sessions.csv & model.json)
│   └── dashboard_standalone.html            # Self-contained offline dashboard
├── powerbi/                                 # Power BI CSV exports & guide
├── reports/data_cleaning_log.txt            # Cleaning & distribution audit log
├── run_pipeline.py                          # Full end-to-end pipeline runner
└── requirements.txt
```

---

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run the full pipeline (rebuilds DB, trains models, exports CSVs & dashboard)
python run_pipeline.py

# 3. Rebuild only the web dashboard after template edits
python src/04_build_dashboard.py
```

Open `dashboard/dashboard_standalone.html` directly in your browser, or serve `dashboard/` locally


site is live at https://mohit2422005.github.io/Purchase-Intent-Prediction-Interactive-Analytics-Dashboard/

```bash
cd dashboard
python -m http.server 8765
```
