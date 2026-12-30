-- Grain: one pickup zone per pickup year of published trips, with the region a naive borough
-- mapping gives it. The mapping knows the five boroughs only, so naive_region_code is NULL
-- for any zone that a join on it would silently drop.
WITH naive_mapping (borough_name, region_code) AS (
    VALUES
        ('Bronx', 'new_york_city'),
        ('Brooklyn', 'new_york_city'),
        ('Manhattan', 'new_york_city'),
        ('Queens', 'new_york_city'),
        ('Staten Island', 'new_york_city')
)

SELECT
    days.year AS pickup_year,
    zone.zone_id,
    zone.region_code AS conformed_region_code,
    naive_mapping.region_code AS naive_region_code,
    SUM(zone_days.trip_count) AS trips
FROM agg_trip_zone_day AS zone_days
INNER JOIN dim_date AS days
    ON days.date_key = zone_days.date_key
INNER JOIN dim_geography AS zone
    ON zone.geography_key = zone_days.pickup_geography_key
INNER JOIN stg_zone_lookup AS lookup
    ON lookup.zone_id = zone.zone_id
LEFT JOIN naive_mapping
    ON naive_mapping.borough_name = lookup.borough_name
WHERE days.year BETWEEN $first_year AND $last_year
GROUP BY days.year, zone.zone_id, zone.region_code, naive_mapping.region_code
ORDER BY pickup_year, zone.zone_id
