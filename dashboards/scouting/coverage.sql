-- Completeness of the data: players with 450 or more minutes by season and
-- league, and how many of them have a market value. No variables.
SELECT
    season,
    transform(primary_league_id, [40, 88, 94, 144],
        ['EFL Championship', 'Eredivisie', 'Liga Portugal', 'Belgian Pro League'], 'Other') AS league,
    countIf(is_eligible) AS players,
    countIf(is_eligible AND market_value_eur IS NOT NULL) AS with_market_value
FROM dm_scouting_efficiency
GROUP BY season, league
ORDER BY season, league
