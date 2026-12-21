-- Pairs whose rules would now choose another ID than the pinned one. The pin stays,
-- so this is only a warning. A reviewed row in player_id_overrides ends it.
{{ config(severity='warn') }}

SELECT DISTINCT
    c.lineup_id AS lineup_id,
    c.statistics_id AS statistics_id,
    p.player_id AS pinned_id,
    c.rule_player_id AS rule_player_id,
    c.rule AS rule
FROM {{ ref('stg_player_id_candidates') }} AS c
INNER JOIN {{ ref('player_id_pins') }} AS p
    ON p.low_id = least(c.lineup_id, c.statistics_id)
    AND p.high_id = greatest(c.lineup_id, c.statistics_id)
WHERE c.rule != 'manual' AND c.rule_player_id != p.player_id
