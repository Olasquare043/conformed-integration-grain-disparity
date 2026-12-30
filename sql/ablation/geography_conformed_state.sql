-- Grain: one state member per pickup year of published trips, rolled up from zones straight
-- to the state level of dim_geography, without passing through the regions.
SELECT
    days.year AS pickup_year,
    state.geography_code AS state_code,
    SUM(zone_days.trip_count) AS trips
FROM agg_trip_zone_day AS zone_days
INNER JOIN dim_date AS days
    ON days.date_key = zone_days.date_key
INNER JOIN dim_geography AS zone
    ON zone.geography_key = zone_days.pickup_geography_key
INNER JOIN dim_geography AS state
    ON state.geography_level = 'state'
    AND state.geography_code = zone.state_code
WHERE days.year BETWEEN $first_year AND $last_year
GROUP BY days.year, state.geography_code
ORDER BY pickup_year, state_code
