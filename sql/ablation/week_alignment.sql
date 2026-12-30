-- Grain: one metro region per Monday-start week, with the price each week-label design
-- attaches to it. Conformed: the label that describes the week (week + 7 days), through the
-- fact's described-week key. Naive: the label printed with the week's own Monday.
-- Weeks run from $first_week to the last week a conformed price can describe.
WITH weeks AS (
    SELECT
        date_key,
        full_date AS week_start
    FROM dim_date
    WHERE iso_day_of_week = 1
        AND full_date >= CAST($first_week AS DATE)
        AND date_key <= (SELECT MAX(week_start_date_key) FROM fact_fuel_price_weekly)
),

regions AS (
    SELECT
        geography_key,
        geography_code AS region_code
    FROM dim_geography
    WHERE geography_level = 'metro_region' AND is_nyserda_region
)

SELECT
    regions.region_code,
    weeks.week_start,
    conformed_label.full_date AS conformed_label_date,
    conformed.price_usd_per_gallon AS conformed_price_usd,
    naive_label.full_date AS naive_label_date,
    naive.price_usd_per_gallon AS naive_price_usd
FROM weeks
CROSS JOIN regions
LEFT JOIN fact_fuel_price_weekly AS conformed
    ON conformed.week_start_date_key = weeks.date_key
    AND conformed.geography_key = regions.geography_key
LEFT JOIN dim_date AS conformed_label
    ON conformed_label.date_key = conformed.nyserda_week_label_date_key
LEFT JOIN fact_fuel_price_weekly AS naive
    ON naive.nyserda_week_label_date_key = weeks.date_key
    AND naive.geography_key = regions.geography_key
LEFT JOIN dim_date AS naive_label
    ON naive_label.date_key = naive.nyserda_week_label_date_key
ORDER BY regions.region_code, weeks.week_start
