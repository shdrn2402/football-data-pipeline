-- Players matched to one Transfermarkt player: split IDs, or a wrong match.
{{ config(severity='warn') }}

SELECT player_id, transfermarkt_player_id, match_rule
FROM {{ ref('stg_transfermarkt_matches') }}
WHERE players_sharing_match > 1
