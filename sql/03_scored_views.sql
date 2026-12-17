-- ============================================================================
-- Scored sessions: joins model output (table model_scores, written by
-- src/02_train_model.py) back onto the enriched session data.
-- This view is the main fact table for the Power BI dashboard.
-- ============================================================================

DROP VIEW IF EXISTS v_scored_sessions;

CREATE VIEW v_scored_sessions AS
SELECT
    e.*,
    p.purchase_probability,
    p.predicted_purchase,
    p.score_decile,
    p.propensity_band,
    CASE
        WHEN p.predicted_purchase = 1 AND e.purchased = 1 THEN 'True positive'
        WHEN p.predicted_purchase = 1 AND e.purchased = 0 THEN 'False positive'
        WHEN p.predicted_purchase = 0 AND e.purchased = 1 THEN 'False negative'
        ELSE 'True negative'
    END AS outcome_class
FROM v_sessions_enriched AS e
JOIN model_scores        AS p ON p.session_id = e.session_id;
