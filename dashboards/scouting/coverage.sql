-- Completeness of the data: players with 450 or more minutes by season and
-- league, how many of them have a market value, and how fresh the league is: the
-- day its fixtures were last downloaded and its last match with statistics. A
-- league that lags behind the others failed to load. No variables.
SELECT
    season,
    transform(primary_league_id, [40, 88, 94, 144],
        ['EFL Championship', 'Eredivisie', 'Liga Portugal', 'Belgian Pro League'], 'Other') AS league,
    countIf(is_eligible) AS players,
    countIf(is_eligible AND market_value_eur IS NOT NULL) AS with_market_value,
    max(league_updated_on) AS updated_on,
    max(league_last_match_on) AS last_match_on
FROM dm_scouting_efficiency
GROUP BY season, league
ORDER BY season, league
