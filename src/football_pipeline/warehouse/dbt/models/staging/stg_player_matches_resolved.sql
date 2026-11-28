-- stg_player_matches with split IDs resolved. source_player_id keeps the ID of the
-- player statistics.
{{ config(materialized='view') }}

SELECT
    m.* EXCEPT (player_id, is_starter),
    m.player_id AS source_player_id,
    if(c.statistics_id = 0, m.player_id, c.player_id) AS player_id,
    -- A starter listed under the other ID was not recognised as one.
    if(c.statistics_id = 0, m.is_starter, c.is_starter) AS is_starter,
    c.rule AS id_correction
FROM {{ ref('stg_player_matches') }} AS m
LEFT ANY JOIN {{ ref('stg_player_id_corrections') }} AS c
    ON c.fixture_id = m.fixture_id AND c.team_id = m.team_id AND c.statistics_id = m.player_id
SETTINGS join_use_nulls = 0
