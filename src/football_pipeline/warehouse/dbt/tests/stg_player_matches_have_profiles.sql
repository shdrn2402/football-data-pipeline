-- Profiles are loaded less often than matches, so a newcomer may lack one for a
-- while. A lasting result means the dimension is not being refreshed.
{{ config(severity='warn') }}

SELECT DISTINCT player_id
FROM {{ ref('stg_player_matches_resolved') }}
WHERE minutes_played > 0
  AND player_id NOT IN (SELECT player_id FROM {{ ref('stg_players') }})
