-- One row per team and match.
SELECT fixture_id, team_id
FROM {{ ref('stg_team_matches') }}
GROUP BY fixture_id, team_id
HAVING count() > 1
