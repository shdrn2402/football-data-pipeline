-- A reviewed pair resolves to one of its two IDs.
SELECT *
FROM {{ ref('player_id_overrides') }}
WHERE player_id NOT IN (lineup_id, statistics_id)
