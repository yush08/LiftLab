-- Marts: arm-level summary and a marketing cube for dashboards.
CREATE SCHEMA IF NOT EXISTS marts;

CREATE OR REPLACE TABLE marts.arm_summary AS
SELECT
    arm,
    COUNT(*)                                      AS customers,
    AVG(visited)                                  AS visit_rate,
    AVG(converted)                                AS conversion_rate,
    AVG(spend_2wk)                                AS spend_per_customer,
    SUM(spend_2wk)                                AS total_spend,
    SUM(spend_2wk) / NULLIF(SUM(converted), 0)    AS spend_per_buyer
FROM staging.stg_customers
GROUP BY arm;

-- One row per combination of arm x segment x zip x channel, including subtotals
-- (NULL = "all"). This is the "data cube" Tableau reads from.
CREATE OR REPLACE TABLE marts.campaign_cube AS
SELECT
    COALESCE(arm, 'ALL')               AS arm,
    COALESCE(history_segment, 'ALL')   AS history_segment,
    COALESCE(zip_type, 'ALL')          AS zip_type,
    COALESCE(purchase_channel, 'ALL')  AS purchase_channel,
    GROUPING(arm, history_segment, zip_type, purchase_channel) AS grouping_id,
    COUNT(*)                           AS customers,
    SUM(visited)                       AS visits,
    SUM(converted)                     AS conversions,
    SUM(spend_2wk)                     AS spend
FROM staging.stg_customers
GROUP BY CUBE (arm, history_segment, zip_type, purchase_channel);

-- Lift by segment vs control, for the heterogeneity page of the dashboard.
CREATE OR REPLACE TABLE marts.segment_lift AS
WITH seg AS (
    SELECT history_segment, arm,
           COUNT(*) AS n, AVG(converted) AS cr, AVG(spend_2wk) AS spend
    FROM staging.stg_customers
    GROUP BY history_segment, arm
)
SELECT t.history_segment, t.arm,
       t.n, c.n AS n_control,
       t.cr - c.cr         AS conversion_lift,
       t.spend - c.spend   AS spend_lift
FROM seg t
JOIN seg c ON c.history_segment = t.history_segment AND c.arm = 'control'
WHERE t.arm <> 'control';
