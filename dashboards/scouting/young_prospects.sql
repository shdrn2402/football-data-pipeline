-- Young players worth watching: at most 22 at the season start, in the
-- top fifth of their league and position, valued at up to 1 million euros.
-- The thresholds are a choice, not derived from data; players without a market
-- value are left out. Metabase variables: season (text list 2021 to 2025, default 2025); league
-- and position (text) optional.
SELECT
    player_name AS player,
    transform(primary_league_id, [40, 88, 94, 144],
        ['EFL Championship', 'Eredivisie', 'Liga Portugal', 'Belgian Pro League'], 'Other') AS league,
    transform(toString(primary_position), ['G', 'D', 'M', 'F'],
        ['Goalkeeper', 'Defender', 'Midfielder', 'Forward'], 'Unknown') AS position,
    age_at_season_start AS age,
    total_minutes_played AS minutes,
    efficiency_index,
    position_percentile AS percentile,
    market_value_eur
FROM dm_scouting_efficiency
WHERE season = toUInt16({{season}})
  AND efficiency_index IS NOT NULL
  AND age_at_season_start <= 22
  AND position_percentile >= 80
  AND market_value_eur <= 1000000
  [[AND league = {{league}}]]
  [[AND position = {{position}}]]
ORDER BY percentile DESC, efficiency_index DESC, player_id
