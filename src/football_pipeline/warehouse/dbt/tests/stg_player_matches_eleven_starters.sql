-- A team starts with eleven players. Fewer usually means starters without an ID.
{{ config(severity='warn') }}

SELECT fixture_id, team_id, countIf(is_starter) AS starters
FROM {{ ref('stg_player_matches_resolved') }}
GROUP BY fixture_id, team_id
HAVING countIf(is_starter IS NOT NULL) > 0 AND starters != 11
