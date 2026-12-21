-- Matches that name one footballer by two IDs, with the ID that stands for both. The
-- candidates decide whether two IDs are linked, the pin decides which one is kept.
-- A reviewed pair of the seed player_id_overrides goes before its pin.
{{ config(materialized='table', engine='MergeTree', order_by='(fixture_id, team_id, statistics_id)') }}

SELECT
    c.fixture_id AS fixture_id,
    c.team_id AS team_id,
    c.lineup_id AS lineup_id,
    c.statistics_id AS statistics_id,
    if(c.rule = 'manual', c.rule_player_id, p.player_id) AS player_id,
    c.rule AS rule,
    c.is_starter AS is_starter
FROM {{ ref('stg_player_id_candidates') }} AS c
LEFT ANY JOIN {{ ref('player_id_pins') }} AS p
    ON p.low_id = least(c.lineup_id, c.statistics_id)
    AND p.high_id = greatest(c.lineup_id, c.statistics_id)
SETTINGS join_use_nulls = 0
