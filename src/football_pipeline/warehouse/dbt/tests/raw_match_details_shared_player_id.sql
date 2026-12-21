-- Two entries of a match under one ID: staging keeps only the one with more minutes.
{{ config(severity='warn') }}

SELECT fixture_id, player_id, count() AS entries
FROM
(
    SELECT
        fixture_id,
        JSONExtractUInt(
            arrayJoin(JSONExtractArrayRaw(
                arrayJoin(JSONExtractArrayRaw(payload, 'players')), 'players'
            )),
            'player', 'id'
        ) AS player_id
    FROM {{ source('raw', 'raw_match_details') }} FINAL
    WHERE {{ is_latest_match_version() }}
)
WHERE player_id != 0
GROUP BY fixture_id, player_id
HAVING entries > 1
