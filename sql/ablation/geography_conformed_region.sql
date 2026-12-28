-- Grain: one metro-region member per pickup year of published trips, rolled up from zones
-- through dim_geography (including the New Jersey and Unknown members).
SELECT
    days.year AS pickup_year,
    region.geography_code AS region_code,
    SUM(zone_days.trip_count) AS trips
FROM agg_trip_zone_day AS zone_days
INNER JOIN dim_date AS days
    ON days.date_key = zone_days.date_key
INNER JOIN dim_geography AS zone
    ON zone.geography_key = zone_days.pickup_geography_key
INNER JOIN dim_geography AS region
    ON region.geography_level = 'metro_region'
    AND region.geography_code = zone.region_code
WHERE days.year BETWEEN $first_year AND $last_year
GROUP BY days.year, region.geography_code
ORDER BY pickup_year, region_code
