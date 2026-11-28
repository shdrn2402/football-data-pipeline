-- Resolving IDs must not turn two rows of a match into one player.
SELECT fixture_id, player_id
FROM {{ ref('stg_player_matches_resolved') }}
GROUP BY fixture_id, player_id
HAVING count() > 1
