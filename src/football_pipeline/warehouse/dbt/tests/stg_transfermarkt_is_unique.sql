-- One row per Transfermarkt player, per valuation date and per matched player.
SELECT 'players' AS model, transfermarkt_player_id AS id
FROM {{ ref('stg_transfermarkt_players') }}
GROUP BY transfermarkt_player_id
HAVING count() > 1

UNION ALL

SELECT 'valuations', transfermarkt_player_id
FROM {{ ref('stg_transfermarkt_valuations') }}
GROUP BY transfermarkt_player_id, valuation_date
HAVING count() > 1

UNION ALL

SELECT 'matches', player_id
FROM {{ ref('stg_transfermarkt_matches') }}
GROUP BY player_id
HAVING count() > 1
