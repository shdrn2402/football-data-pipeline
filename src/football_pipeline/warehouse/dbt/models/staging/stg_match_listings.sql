-- Everyone a match names, in its lineups and in its player statistics, under the
-- ID each of the two uses. The source does not always use the same one.
{{
    config(
        incremental_strategy='delete_insert',
        unique_key='fixture_id',
        engine='MergeTree',
        order_by='(league_id, season, fixture_id, team_id, source, player_id)',
        partition_by='(league_id, season)',
        post_hook='{{ delete_superseded_matches() }}'
    )
}}

WITH matches AS
(
    SELECT league_id, season, fixture_id, ingested_at, payload
    FROM {{ source('raw', 'raw_match_details') }} FINAL
    WHERE {{ is_latest_match_version() }}
    {% if is_incremental() %}
      AND (fixture_id, ingested_at) NOT IN (SELECT fixture_id, ingested_at FROM {{ this }})
    {% endif %}
),

lineups AS
(
    SELECT *, arrayJoin(JSONExtractArrayRaw(payload, 'lineups')) AS side
    FROM matches
),

lineup_entries AS
(
    SELECT
        *,
        arrayJoin(arrayConcat(
            arrayMap(entry -> (1, entry), JSONExtractArrayRaw(side, 'startXI')),
            arrayMap(entry -> (0, entry), JSONExtractArrayRaw(side, 'substitutes'))
        )) AS part
    FROM lineups
),

teams AS
(
    SELECT *, arrayJoin(JSONExtractArrayRaw(payload, 'players')) AS side
    FROM matches
),

statistics_entries AS
(
    SELECT *, arrayJoin(JSONExtractArrayRaw(side, 'players')) AS entry
    FROM teams
)

SELECT
    league_id,
    season,
    fixture_id,
    toUInt32(JSONExtractUInt(side, 'team', 'id')) AS team_id,
    CAST('lineup', 'LowCardinality(String)') AS source,
    JSONExtractUInt(part.2, 'player', 'id') AS player_id,
    JSONExtractString(part.2, 'player', 'name') AS player_name,
    toUInt16(JSONExtractUInt(part.2, 'player', 'number')) AS shirt_number,
    toUInt8(part.1) AS is_starter,
    ingested_at
FROM lineup_entries

UNION ALL

SELECT
    league_id,
    season,
    fixture_id,
    toUInt32(JSONExtractUInt(side, 'team', 'id')) AS team_id,
    CAST('statistics', 'LowCardinality(String)') AS source,
    JSONExtractUInt(entry, 'player', 'id') AS player_id,
    JSONExtractString(entry, 'player', 'name') AS player_name,
    toUInt16(JSONExtractUInt(entry, 'statistics', 1, 'games', 'number')) AS shirt_number,
    toUInt8(0) AS is_starter,
    ingested_at
FROM statistics_entries
