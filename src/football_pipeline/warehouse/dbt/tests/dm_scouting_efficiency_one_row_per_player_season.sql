SELECT player_id, season
FROM {{ ref('dm_scouting_efficiency') }}
GROUP BY player_id, season
HAVING count() > 1
