-- ============================================================================
-- Purchase-intent project: database schema
-- Target: SQLite. Portable to PostgreSQL / MySQL / SQL Server with minor type
-- changes (INTEGER PRIMARY KEY -> SERIAL / IDENTITY, REAL -> NUMERIC / FLOAT).
-- ============================================================================

-- Dimension: calendar months (gives Power BI a proper sort order and quarter)
CREATE TABLE dim_month (
    month_num   INTEGER PRIMARY KEY CHECK (month_num BETWEEN 1 AND 12),
    month_abbr  TEXT    NOT NULL,
    month_name  TEXT    NOT NULL,
    quarter     TEXT    NOT NULL
);

INSERT INTO dim_month (month_num, month_abbr, month_name, quarter) VALUES
    (1,  'Jan', 'January',   'Q1'),
    (2,  'Feb', 'February',  'Q1'),
    (3,  'Mar', 'March',     'Q1'),
    (4,  'Apr', 'April',     'Q2'),
    (5,  'May', 'May',       'Q2'),
    (6,  'Jun', 'June',      'Q2'),
    (7,  'Jul', 'July',      'Q3'),
    (8,  'Aug', 'August',    'Q3'),
    (9,  'Sep', 'September', 'Q3'),
    (10, 'Oct', 'October',   'Q4'),
    (11, 'Nov', 'November',  'Q4'),
    (12, 'Dec', 'December',  'Q4');

-- Fact: one row per website session (cleaned, de-duplicated)
CREATE TABLE sessions (
    session_id              INTEGER PRIMARY KEY,
    administrative_pages    INTEGER NOT NULL CHECK (administrative_pages >= 0),
    administrative_seconds  REAL    NOT NULL CHECK (administrative_seconds >= 0),
    informational_pages     INTEGER NOT NULL CHECK (informational_pages >= 0),
    informational_seconds   REAL    NOT NULL CHECK (informational_seconds >= 0),
    product_pages           INTEGER NOT NULL CHECK (product_pages >= 0),
    product_seconds         REAL    NOT NULL CHECK (product_seconds >= 0),
    bounce_rate             REAL    NOT NULL CHECK (bounce_rate BETWEEN 0 AND 1),
    exit_rate               REAL    NOT NULL CHECK (exit_rate BETWEEN 0 AND 1),
    page_value              REAL    NOT NULL CHECK (page_value >= 0),
    special_day             REAL    NOT NULL CHECK (special_day BETWEEN 0 AND 1),
    month_num               INTEGER NOT NULL REFERENCES dim_month (month_num),
    operating_system        INTEGER NOT NULL,
    browser                 INTEGER NOT NULL,
    region                  INTEGER NOT NULL,
    traffic_type            INTEGER NOT NULL,
    visitor_type            TEXT    NOT NULL
                            CHECK (visitor_type IN ('New_Visitor', 'Returning_Visitor', 'Other')),
    is_weekend              INTEGER NOT NULL CHECK (is_weekend IN (0, 1)),
    purchased               INTEGER NOT NULL CHECK (purchased IN (0, 1))
);

CREATE INDEX idx_sessions_month    ON sessions (month_num);
CREATE INDEX idx_sessions_visitor  ON sessions (visitor_type);
CREATE INDEX idx_sessions_traffic  ON sessions (traffic_type);
CREATE INDEX idx_sessions_purchase ON sessions (purchased);

-- Enriched view: derived engagement fields + readable bands.
-- (A CTE is used because SQLite cannot reuse a SELECT alias inside the same SELECT.)
CREATE VIEW v_sessions_enriched AS
WITH base AS (
    SELECT
        s.*,
        m.month_abbr AS month,
        m.month_name,
        m.quarter,
        s.administrative_pages + s.informational_pages + s.product_pages     AS total_pages,
        s.administrative_seconds + s.informational_seconds + s.product_seconds AS total_seconds
    FROM sessions AS s
    JOIN dim_month AS m ON m.month_num = s.month_num
)
SELECT
    base.*,
    CASE WHEN total_pages > 0 THEN total_seconds * 1.0 / total_pages ELSE 0 END AS seconds_per_page,
    CASE WHEN total_pages > 0 THEN product_pages * 1.0 / total_pages ELSE 0 END AS product_page_share,
    CASE
        WHEN product_pages <= 5  THEN '1. 0-5 pages'
        WHEN product_pages <= 15 THEN '2. 6-15 pages'
        WHEN product_pages <= 40 THEN '3. 16-40 pages'
        ELSE                          '4. 41+ pages'
    END AS product_pages_band,
    CASE
        WHEN page_value = 0  THEN '1. Zero'
        WHEN page_value < 10 THEN '2. Low (<10)'
        WHEN page_value < 30 THEN '3. Medium (10-30)'
        ELSE                      '4. High (30+)'
    END AS page_value_band,
    CASE
        WHEN total_seconds < 60   THEN '1. Under 1 min'
        WHEN total_seconds < 300  THEN '2. 1-5 min'
        WHEN total_seconds < 900  THEN '3. 5-15 min'
        ELSE                           '4. 15+ min'
    END AS session_length_band
FROM base;
