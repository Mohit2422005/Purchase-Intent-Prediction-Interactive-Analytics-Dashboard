-- ============================================================================
-- Analysis views: reusable SQL answers to "who converts, and when?"
-- Each view is also exported to CSV for Power BI (src/03_export_powerbi.py).
-- ============================================================================

-- Headline KPIs -------------------------------------------------------------
CREATE VIEW v_kpi_overall AS
SELECT
    COUNT(*)                                        AS sessions,
    SUM(purchased)                                  AS purchases,
    ROUND(1.0 * SUM(purchased) / COUNT(*), 4)       AS conversion_rate
FROM sessions;

-- Conversion by segment (tidy / long format, one table for every breakdown) --
-- `dimension` = which breakdown, `segment` = the value, `sort_order` = display order.
CREATE VIEW v_conversion_by_segment AS
SELECT 'Month' AS dimension, month AS segment, month_num AS sort_order,
       COUNT(*) AS sessions, SUM(purchased) AS purchases,
       ROUND(1.0 * SUM(purchased) / COUNT(*), 4) AS conversion_rate
FROM v_sessions_enriched GROUP BY month, month_num

UNION ALL
SELECT 'Visitor type', visitor_type, 0,
       COUNT(*), SUM(purchased), ROUND(1.0 * SUM(purchased) / COUNT(*), 4)
FROM v_sessions_enriched GROUP BY visitor_type

UNION ALL
SELECT 'Traffic type', 'Type ' || traffic_type, traffic_type,
       COUNT(*), SUM(purchased), ROUND(1.0 * SUM(purchased) / COUNT(*), 4)
FROM v_sessions_enriched GROUP BY traffic_type

UNION ALL
SELECT 'Region', 'Region ' || region, region,
       COUNT(*), SUM(purchased), ROUND(1.0 * SUM(purchased) / COUNT(*), 4)
FROM v_sessions_enriched GROUP BY region

UNION ALL
SELECT 'Day type', CASE is_weekend WHEN 1 THEN 'Weekend' ELSE 'Weekday' END, is_weekend,
       COUNT(*), SUM(purchased), ROUND(1.0 * SUM(purchased) / COUNT(*), 4)
FROM v_sessions_enriched GROUP BY is_weekend

UNION ALL
SELECT 'Product pages viewed', product_pages_band, 0,
       COUNT(*), SUM(purchased), ROUND(1.0 * SUM(purchased) / COUNT(*), 4)
FROM v_sessions_enriched GROUP BY product_pages_band

UNION ALL
SELECT 'Session length', session_length_band, 0,
       COUNT(*), SUM(purchased), ROUND(1.0 * SUM(purchased) / COUNT(*), 4)
FROM v_sessions_enriched GROUP BY session_length_band

UNION ALL
SELECT 'Page value', page_value_band, 0,
       COUNT(*), SUM(purchased), ROUND(1.0 * SUM(purchased) / COUNT(*), 4)
FROM v_sessions_enriched GROUP BY page_value_band

UNION ALL
SELECT 'Closeness to special day', 'Closeness ' || printf('%.1f', special_day), CAST(special_day * 10 AS INTEGER),
       COUNT(*), SUM(purchased), ROUND(1.0 * SUM(purchased) / COUNT(*), 4)
FROM v_sessions_enriched GROUP BY special_day;

-- Month x visitor type (for a heat-map / matrix visual) ----------------------
CREATE VIEW v_conversion_month_visitor AS
SELECT month_num, month, visitor_type,
       COUNT(*) AS sessions, SUM(purchased) AS purchases,
       ROUND(1.0 * SUM(purchased) / COUNT(*), 4) AS conversion_rate
FROM v_sessions_enriched
GROUP BY month_num, month, visitor_type;
