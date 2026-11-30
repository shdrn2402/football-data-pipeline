SELECT player_id, season
FROM {{ ref('dm_value_training') }}
GROUP BY player_id, season
HAVING count() > 1
