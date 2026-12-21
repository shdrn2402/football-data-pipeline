-- The ID first chosen for two IDs of one footballer. Rows are only added, so new
-- matches or profiles never move past seasons to the other ID.
-- This is state, not derived data: a rebuild would choose again. full_refresh is off
-- for that reason. The pair is stored without its direction, as the lineups and the
-- statistics may use the two IDs the other way round in another match.
{{
    config(
        materialized='incremental',
        incremental_strategy='append',
        engine='MergeTree',
        order_by='(low_id, high_id)',
        full_refresh=false
    )
}}

SELECT
    least(lineup_id, statistics_id) AS low_id,
    greatest(lineup_id, statistics_id) AS high_id,
    any(c.rule_player_id) AS player_id,
    any(c.rule) AS rule,
    now('UTC') AS pinned_at
FROM {{ ref('stg_player_id_candidates') }} AS c
-- A reviewed pair is fixed by its seed row.
WHERE c.rule != 'manual'
{% if is_incremental() %}
  AND (least(lineup_id, statistics_id), greatest(lineup_id, statistics_id)) NOT IN
      (SELECT low_id, high_id FROM {{ this }})
{% endif %}
GROUP BY low_id, high_id
