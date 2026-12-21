-- Matches that name one footballer by two IDs: one in the lineups, another in the
-- player statistics. A row says which ID the rules choose for both on today's data.
-- That choice can change with new data: read stg_player_id_corrections, which keeps
-- the first one. IDs are never merged as a whole, as an ID may belong to someone else
-- in other matches.
{{ config(materialized='table', engine='MergeTree', order_by='(fixture_id, team_id, statistics_id)') }}

WITH
-- Entries one side lists and the other does not, if their shirt number is unique among them.
lineup_only AS
(
    SELECT *, count() OVER (PARTITION BY fixture_id, team_id, shirt_number) AS same_number
    FROM {{ ref('stg_match_listings') }}
    WHERE source = 'lineup' AND player_id != 0 AND shirt_number != 0
      AND (fixture_id, team_id, player_id) NOT IN
          (SELECT fixture_id, team_id, player_id FROM {{ ref('stg_match_listings') }} WHERE source = 'statistics')
),

statistics_only AS
(
    SELECT *, count() OVER (PARTITION BY fixture_id, team_id, shirt_number) AS same_number
    FROM {{ ref('stg_match_listings') }}
    WHERE source = 'statistics' AND player_id != 0 AND shirt_number != 0
      AND (fixture_id, team_id, player_id) NOT IN
          (SELECT fixture_id, team_id, player_id FROM {{ ref('stg_match_listings') }} WHERE source = 'lineup')
),

pairs AS
(
    SELECT
        l.fixture_id AS fixture_id,
        l.team_id AS team_id,
        l.player_id AS lineup_id,
        s.player_id AS statistics_id,
        l.is_starter AS is_starter,
        {{ name_words('l.player_name') }} AS lineup_words,
        {{ name_words('s.player_name') }} AS statistics_words
    FROM lineup_only AS l
    INNER JOIN statistics_only AS s
        ON s.fixture_id = l.fixture_id AND s.team_id = l.team_id AND s.shirt_number = l.shirt_number
    WHERE l.same_number = 1 AND s.same_number = 1
),

-- Pairs whose two IDs some match lists side by side: those are two people.
together AS
(
    SELECT DISTINCT p.lineup_id AS lineup_id, p.statistics_id AS statistics_id
    FROM (SELECT DISTINCT lineup_id, statistics_id FROM pairs) AS p
    INNER JOIN {{ ref('stg_match_listings') }} AS a ON a.player_id = p.lineup_id
    INNER JOIN {{ ref('stg_match_listings') }} AS b
        ON b.fixture_id = a.fixture_id AND b.source = a.source AND b.player_id = p.statistics_id
),

appearances AS
(
    SELECT player_id, count() AS matches
    FROM {{ ref('stg_match_listings') }}
    WHERE source = 'statistics'
    GROUP BY player_id
),

judged AS
(
    SELECT
        p.fixture_id AS fixture_id,
        p.team_id AS team_id,
        p.lineup_id AS lineup_id,
        p.statistics_id AS statistics_id,
        p.is_starter AS is_starter,
        o.player_id AS manual_id,
        length(p.lineup_words) > 0 AND length(p.statistics_words) > 0
            AND (has(p.statistics_words, p.lineup_words[-1]) OR has(p.lineup_words, p.statistics_words[-1])) AS same_surname,
        p.lineup_id IN (SELECT player_id FROM {{ ref('stg_players') }}) AS lineup_profile,
        p.statistics_id IN (SELECT player_id FROM {{ ref('stg_players') }}) AS statistics_profile,
        ifNull(l.birth_date = s.birth_date, 0) AS same_birth_date,
        -- Of two profiles of one person, the ID with more matches; the lower one on a tie.
        if((ls.matches, p.statistics_id) > (ss.matches, p.lineup_id), p.lineup_id, p.statistics_id) AS main_id
    FROM pairs AS p
    LEFT JOIN {{ ref('player_id_overrides') }} AS o
        -- In either direction, like the pins.
        ON least(o.lineup_id, o.statistics_id) = least(p.lineup_id, p.statistics_id)
        AND greatest(o.lineup_id, o.statistics_id) = greatest(p.lineup_id, p.statistics_id)
    LEFT JOIN {{ ref('stg_players') }} AS l ON l.player_id = p.lineup_id
    LEFT JOIN {{ ref('stg_players') }} AS s ON s.player_id = p.statistics_id
    LEFT JOIN appearances AS ls ON ls.player_id = p.lineup_id
    LEFT JOIN appearances AS ss ON ss.player_id = p.statistics_id
    WHERE (p.lineup_id, p.statistics_id) NOT IN (SELECT lineup_id, statistics_id FROM together)
)

SELECT
    fixture_id,
    team_id,
    lineup_id,
    statistics_id,
    multiIf(
        manual_id != 0, manual_id,
        lineup_profile AND NOT statistics_profile, lineup_id,
        statistics_profile AND NOT lineup_profile, statistics_id,
        main_id
    ) AS rule_player_id,
    CAST(multiIf(
        manual_id != 0, 'manual',
        lineup_profile != statistics_profile, 'one profile',
        'same birth date'
    ), 'LowCardinality(String)') AS rule,
    is_starter
FROM judged
WHERE manual_id != 0
   OR (same_surname AND (lineup_profile != statistics_profile OR (lineup_profile AND same_birth_date)))
-- Without matching profiles a LEFT JOIN must give NULL, not a default date.
SETTINGS join_use_nulls = 0
