-- A pair has one pin, and it is one of its two IDs.
SELECT low_id, high_id
FROM {{ ref('player_id_pins') }}
GROUP BY low_id, high_id
HAVING count() > 1 OR NOT has([low_id, high_id], any(player_id))
