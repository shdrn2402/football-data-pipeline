-- Staging must hold exactly the player IDs of the latest details of every match.
-- Rows left from an older version of a match that lost its players are reported too.
SELECT fixture_id
FROM
(
    SELECT
        fixture_id,
        ingested_at,
        length(arrayDistinct(arrayFilter(
            id -> id != 0,
            arrayFlatten(arrayMap(
                team -> arrayMap(
                    entry -> JSONExtractUInt(entry, 'player', 'id'),
                    JSONExtractArrayRaw(team, 'players')
                ),
                JSONExtractArrayRaw(payload, 'players')
            ))
        ))) AS expected
    FROM {{ source('raw', 'raw_match_details') }} FINAL
    WHERE {{ is_latest_match_version() }}
) AS raw
FULL OUTER JOIN
(
    SELECT fixture_id, max(ingested_at) AS ingested_at, count() AS actual
    FROM {{ ref('stg_player_matches') }}
    GROUP BY fixture_id
) AS staging USING (fixture_id)
WHERE raw.expected != staging.actual
   OR (raw.expected > 0 AND raw.ingested_at != staging.ingested_at)
