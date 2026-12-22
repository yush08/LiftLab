-- Criteo uplift test: staging plus an arm summary computed over all ~14M rows.
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS marts;

CREATE OR REPLACE TABLE staging.stg_criteo AS
SELECT
    row_number() OVER () AS user_id,
    f0, f1, f2, f3, f4, f5, f6, f7, f8, f9, f10, f11,
    treatment::INT  AS treatment,
    exposure::INT   AS exposed,      -- treated users who actually saw an ad
    visit::INT      AS visit,
    conversion::INT AS conversion
FROM raw.criteo;

CREATE OR REPLACE TABLE marts.criteo_arm_summary AS
SELECT
    treatment,
    COUNT(*)          AS users,
    SUM(visit)        AS visits,
    SUM(conversion)   AS conversions,
    SUM(exposed)      AS exposed_users,
    AVG(visit)        AS visit_rate,
    AVG(conversion)   AS conversion_rate
FROM staging.stg_criteo
GROUP BY treatment;
