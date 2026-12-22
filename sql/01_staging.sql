-- Staging: one clean row per customer in the experiment.
CREATE SCHEMA IF NOT EXISTS staging;

CREATE OR REPLACE TABLE staging.stg_customers AS
SELECT
    customer_id,
    arm,
    arm <> 'control'                         AS is_treated,
    recency                                  AS months_since_last_purchase,
    history_segment,
    history                                  AS spend_prior_year,      -- pre-period covariate for CUPED
    mens = 1                                 AS bought_mens_last_year,
    womens = 1                               AS bought_womens_last_year,
    CASE zip_code WHEN 'Surburban' THEN 'Suburban' ELSE zip_code END AS zip_type,  -- fix source typo
    newbie = 1                               AS is_new_customer,
    channel                                  AS purchase_channel,
    visit::INT                               AS visited,
    conversion::INT                          AS converted,
    spend                                    AS spend_2wk
FROM raw.hillstrom;
