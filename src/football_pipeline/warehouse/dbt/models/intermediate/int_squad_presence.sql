-- Club matches a player was not part of, between the first and the last match of
-- a season that lists them. Not a measure of injuries, see
-- docs/availability_assessment.md.
WITH listings AS
(
    SELECT
        l.league_id AS league_id,
        l.season AS season,
        l.fixture_id AS fixture_id,
        l.team_id AS team_id,
        if(c.lineup_id = 0, l.player_id, c.player_id) AS player_id,
        l.source AS source
    FROM {{ ref('stg_match_listings') }} AS l
    LEFT ANY JOIN {{ ref('stg_player_id_corrections') }} AS c
        ON c.fixture_id = l.fixture_id AND c.team_id = l.team_id AND c.lineup_id = l.player_id AND l.source = 'lineup'
    WHERE l.source = 'lineup'
),

-- Only matches with lineups can tell who was left out.
team_matches AS
(
    SELECT DISTINCT l.season AS season, l.team_id AS team_id, l.fixture_id AS fixture_id, f.match_at AS match_at
    FROM listings AS l
    INNER JOIN (SELECT fixture_id, match_at FROM {{ ref('stg_fixtures') }} FINAL) AS f ON f.fixture_id = l.fixture_id
),

listed AS
(
    SELECT DISTINCT season, team_id, fixture_id, player_id
    FROM
    (
        SELECT season, team_id, fixture_id, player_id FROM listings
        UNION ALL
        SELECT season, team_id, fixture_id, player_id FROM {{ ref('stg_player_matches_resolved') }}
    )
    WHERE player_id != 0
),

-- Listings in matches with lineups, which are the ones counted.
counted AS
(
    SELECT l.season AS season, l.team_id AS team_id, l.player_id AS player_id, t.match_at AS match_at
    FROM listed AS l
    INNER JOIN team_matches AS t ON t.season = l.season AND t.team_id = l.team_id AND t.fixture_id = l.fixture_id
),

membership AS
(
    SELECT season, team_id, player_id, min(match_at) AS first_at, max(match_at) AS last_at, count() AS listed_matches
    FROM counted
    GROUP BY season, team_id, player_id
),

per_club AS
(
    SELECT
        m.season AS season,
        m.player_id AS player_id,
        any(m.listed_matches) AS club_listed,
        count() AS club_matches
    FROM membership AS m
    INNER JOIN team_matches AS t ON t.season = m.season AND t.team_id = m.team_id
    WHERE t.match_at >= m.first_at AND t.match_at <= m.last_at
    GROUP BY m.season, m.player_id, m.team_id
)

SELECT
    season,
    player_id,
    -- A single listing opens no window to judge by.
    if(sum(club_listed) < 2, NULL, sum(club_matches)) AS squad_matches,
    if(sum(club_listed) < 2, NULL, sum(club_matches) - sum(club_listed)) AS matches_out_of_squad
FROM per_club
GROUP BY season, player_id
