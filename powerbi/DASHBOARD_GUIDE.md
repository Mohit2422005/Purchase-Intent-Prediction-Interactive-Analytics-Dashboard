# Power BI dashboard guide

Build time: about 45 to 60 minutes in Power BI Desktop. Everything below uses the CSVs in this folder,
which the pipeline regenerates (`python run_pipeline.py`). After a rerun, click **Refresh** in Power BI.

## 1. Load the data

**Home → Get data → Text/CSV**, one file at a time. Load these (names become your table names):

| Table | Rows | Use |
|---|---|---|
| `fact_sessions_scored` | 12,205 | Main fact table: one row per session, with model score |
| `dim_month` | 12 | Month names with correct sort order |
| `gain_table` | 20 | Targeting curve, two scenarios |
| `feature_importance` | 41 | Drivers, two scenarios |
| `model_holdout_metrics` | 3 | Test-set accuracy figures |
| `model_run_info` | 1 | Threshold, base rate, sample sizes |

Optional (reference or validation only; the fact table can produce all of these with measures):
`conversion_by_segment`, `conversion_month_visitor`, `model_comparison`.

> **Connect to the SQL database directly (optional).** Install the SQLite ODBC driver, then
> **Get data → ODBC** and choose `v_scored_sessions`. The CSV route needs no driver and is simpler.
> If you move the schema to PostgreSQL or SQL Server, use their native connectors instead.

## 2. Model view

1. Relationship: `fact_sessions_scored[month_num]` → `dim_month[month_num]` (many-to-one, single direction).
2. Select `dim_month[month_abbr]` → **Column tools → Sort by column → `month_num`**.
3. Leave `gain_table`, `feature_importance`, `model_holdout_metrics`, `model_run_info` unrelated.
4. Formats: `purchase_probability`, `bounce_rate`, `exit_rate` as percentage; set
   `fact_sessions_scored[purchased]` to **Don't summarize**.

## 3. DAX measures

Create them in a dedicated `_Measures` table (**Enter data**, one blank column, then delete the column).

```dax
Sessions = COUNTROWS ( fact_sessions_scored )

Purchases = SUM ( fact_sessions_scored[purchased] )

Conversion Rate = DIVIDE ( [Purchases], [Sessions] )

Avg Purchase Probability = AVERAGE ( fact_sessions_scored[purchase_probability] )

Lift vs Average =
DIVIDE (
    [Conversion Rate],
    CALCULATE ( [Conversion Rate], ALLSELECTED ( fact_sessions_scored ) )
)

Share of Purchases =
DIVIDE ( [Purchases], CALCULATE ( [Purchases], ALLSELECTED ( fact_sessions_scored ) ) )

-- Model quality at the pipeline's saved threshold (predicted_purchase = 1)
Predicted Buyers =
CALCULATE ( [Sessions], fact_sessions_scored[predicted_purchase] = 1 )

True Positives =
CALCULATE ( [Sessions], fact_sessions_scored[outcome_class] = "True positive" )

Precision = DIVIDE ( [True Positives], [Predicted Buyers] )

Recall = DIVIDE ( [True Positives], [Purchases] )

F1 = DIVIDE ( 2 * [Precision] * [Recall], [Precision] + [Recall] )
```

### Threshold what-if slider

**Modeling → New parameter → Numeric range**: name `Threshold`, minimum 0.05, maximum 0.95, increment
0.05, default 0.35, add slicer. Power BI creates the `Threshold` table and a `Threshold Value` measure.
Then add:

```dax
Predicted Buyers @ Threshold =
VAR t = [Threshold Value]
RETURN CALCULATE ( [Sessions], fact_sessions_scored[purchase_probability] >= t )

True Positives @ Threshold =
VAR t = [Threshold Value]
RETURN CALCULATE ( [Purchases], fact_sessions_scored[purchase_probability] >= t )

Precision @ Threshold =
DIVIDE ( [True Positives @ Threshold], [Predicted Buyers @ Threshold] )

Recall @ Threshold =
DIVIDE ( [True Positives @ Threshold], [Purchases] )
```

Dragging the slider shows the precision/recall trade-off: a lower threshold finds more buyers but
wastes more contacts.

## 4. Page layout

Design rules: one accent colour for "purchase / conversion", grey for everything else; sort bars
descending; percentages to 1 decimal; write chart titles as the insight ("Conversion peaks in
November"), not the field names. Avoid pie and donut charts.

### Page 1: Overview

- **Slicers:** `dim_month[month_abbr]`, `visitor_type`, `region`.
- **Cards:** `Sessions`, `Purchases`, `Conversion Rate`.
- **Combo chart:** X = `dim_month[month_abbr]`, columns = `Sessions`, line = `Conversion Rate`.
- **Bar:** `visitor_type` × `Conversion Rate` (show `Sessions` in the tooltip).
- **Bar:** `traffic_type` × `Conversion Rate`, filtered to Top 10 by `Sessions`.
- **Clustered bar:** weekday vs weekend (`is_weekend`) × `Conversion Rate`.

### Page 2: What drives a purchase

- **Three bars:** `product_pages_band`, `session_length_band`, `page_value_band`, each × `Conversion Rate`.
- **Matrix heat-map:** rows `dim_month[month_abbr]`, columns `visitor_type`, values `Conversion Rate`,
  with conditional formatting (background colour scale). Add `Sessions` to the tooltip because several
  cells are small.
- **Bar:** `feature_importance[feature]` × `importance_mean`, Top N = 10, plus a **single-select slicer on
  `feature_importance[scenario]`**. Title: "Drop in ROC-AUC when the feature is shuffled".

### Page 3: Targeting and model quality

- **Slicer:** `gain_table[scenario]` (single select).
- **Line chart (gain curve):** X = `gain_table[score_decile]`, values = `cum_purchases_pct` and
  `cum_sessions_pct` (rename the latter "Random targeting"). The gap between the lines is the value
  of the model.
- **Column chart:** `fact_sessions_scored[score_decile]` × `Conversion Rate` (decile 1 = highest score).
- **Cards from `model_holdout_metrics`** filtered to one `variant`: `roc_auc`, `pr_auc`, `precision`,
  `recall`. Use a variant slicer (`final_all_features` vs `final_without_page_value`).
- **Slider + cards:** the `Threshold` slicer with `Precision @ Threshold`, `Recall @ Threshold`,
  `Predicted Buyers @ Threshold`.
- **Table:** `session_id`, `purchase_probability`, `propensity_band`, `visitor_type`, `month`,
  `product_pages`; Top N = 50 by `purchase_probability`.
- **Text box (keep it on the page):** "`page_value` is computed from pages viewed before a transaction
  and likely reflects the outcome. Use the *without page value* scenario for realistic pre-purchase
  scoring."

## 5. Check your numbers

If these match, the model and measures are wired correctly (all figures with no filters applied):

| Check | Expected |
|---|---|
| Sessions / Purchases / Conversion Rate | 12,205 / 1,908 / 15.6% |
| Conversion Rate, November / February | 25.5% / 1.7% |
| Conversion Rate, New / Returning visitors | 24.9% / 14.1% |
| Conversion Rate by `page_value_band` | Zero 3.9%, Low 38.4%, Medium 55.4%, High 77.8% |
| `Precision` / `Recall` (pipeline threshold 0.355) | 65.7% / 71.9% |
| Score decile 1 / decile 2 conversion | 78.1% / 43.8% |
| Gain table, 2nd decile, `with_page_value` | `cum_purchases_pct` 77.9% |
| Gain table, 2nd decile, `without_page_value` | `cum_purchases_pct` 48.5% |
| Hold-out ROC-AUC (`final_all_features`) | 0.938 |

`Avg Purchase Probability` should be close to the conversion rate (15.6%), and the three
`propensity_band` groups should show predicted ≈ actual (High 66%, Medium 24 to 25%, Low 3%).
