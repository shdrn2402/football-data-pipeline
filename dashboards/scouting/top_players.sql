-- The best players of their position. Metabase variables: season
-- (text list 2021 to 2025, default 2025); league, position (text) and max_age (number) optional.
-- The percentile compares a player with those of the same league, season and position.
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
  [[AND league = {{league}}]]
  [[AND position = {{position}}]]
  [[AND age_at_season_start <= {{max_age}}]]
ORDER BY percentile DESC, efficiency_index DESC, player_id
LIMIT 100
