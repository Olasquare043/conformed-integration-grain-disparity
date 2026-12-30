-- Grain: one pickup day of valid trips that get a fuel price in the fine task: the latest
-- NYSERDA label on or before the pickup day, for the pickup zone's region (the same join as
-- sql/features/fine_trip_sample.sql). test_trips counts the trips in the test buckets.
WITH priced_trips AS (
    SELECT
        pickup_day.full_date AS pickup_date,
        pickup_day.week_start_date AS label_date,
        CAST(('0x' || left(md5(CAST(trips.trip_id AS VARCHAR)), 8)) AS UBIGINT)
        % $bucket_count AS sample_bucket
    FROM fact_trip AS trips
    INNER JOIN dim_date AS pickup_day
        ON pickup_day.date_key = trips.pickup_date_key
    INNER JOIN dim_geography AS pickup_zone
        ON pickup_zone.geography_key = trips.pickup_geography_key
    INNER JOIN dim_geography AS pickup_region
        ON pickup_region.geography_level = 'metro_region'
        AND pickup_region.geography_code = pickup_zone.region_code
    INNER JOIN fact_fuel_price_weekly AS prices
        ON prices.nyserda_week_label_date_key = pickup_day.week_start_date_key
        AND prices.geography_key = pickup_region.geography_key
)

SELECT
    pickup_date,
    label_date,
    COUNT(*) AS trips,
    COUNT(*) FILTER (WHERE sample_bucket BETWEEN $test_bucket_first AND $test_bucket_last)
        AS test_trips
FROM priced_trips
GROUP BY pickup_date, label_date
ORDER BY pickup_date
