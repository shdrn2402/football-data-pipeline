-- One row per team and match with the team statistics of the source. A reloaded
-- match replaces its rows. Unlike the player statistics, a missing value stays
-- NULL: whether it means zero was not checked.
{{
    config(
        incremental_strategy='delete_insert',
        unique_key='fixture_id',
        engine='MergeTree',
        order_by='(league_id, season, fixture_id, team_id)',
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

teams AS
(
    SELECT *, arrayJoin(JSONExtractArrayRaw(payload, 'statistics')) AS team
    FROM matches
),

parsed AS
(
    SELECT
        *,
        JSONExtractArrayRaw(team, 'statistics') AS items,
        -- Statistic name to its value as text, without quotes and the percent sign.
        mapFromArrays(
            arrayMap(item -> JSONExtractString(item, 'type'), items),
            arrayMap(item -> replaceRegexpAll(JSONExtractRaw(item, 'value'), '["%]', ''), items)
        ) AS stats
    FROM teams
)

SELECT
    league_id,
    season,
    fixture_id,
    toUInt32(JSONExtractUInt(team, 'team', 'id')) AS team_id,
    JSONExtractString(team, 'team', 'name') AS team_name,
    CAST(parseDateTimeBestEffort(JSONExtractString(payload, 'fixture', 'date'), 'UTC'), 'DateTime(\'UTC\')') AS match_at,
    toLowCardinality(JSONExtractString(payload, 'fixture', 'status', 'short')) AS status,
    team_id = JSONExtractUInt(payload, 'teams', 'home', 'id') AS is_home,
    toUInt32(JSONExtractUInt(payload, 'teams', if(is_home, 'away', 'home'), 'id')) AS opponent_id,
    JSONExtract(payload, 'goals', if(is_home, 'home', 'away'), 'Nullable(UInt8)') AS team_goals,
    JSONExtract(payload, 'goals', if(is_home, 'away', 'home'), 'Nullable(UInt8)') AS opponent_goals,
    toDecimal32OrNull(stats['expected_goals'], 2) AS expected_goals,
    toDecimal32OrNull(stats['goals_prevented'], 2) AS goals_prevented,
    toUInt8OrNull(stats['Ball Possession']) AS possession_pct,
    toUInt16OrNull(stats['Total Shots']) AS shots_total,
    toUInt16OrNull(stats['Shots on Goal']) AS shots_on,
    toUInt16OrNull(stats['Shots off Goal']) AS shots_off,
    toUInt16OrNull(stats['Blocked Shots']) AS shots_blocked,
    toUInt16OrNull(stats['Shots insidebox']) AS shots_inside_box,
    toUInt16OrNull(stats['Shots outsidebox']) AS shots_outside_box,
    toUInt16OrNull(stats['Corner Kicks']) AS corners,
    toUInt16OrNull(stats['Offsides']) AS offsides,
    toUInt16OrNull(stats['Fouls']) AS fouls,
    toUInt16OrNull(stats['Yellow Cards']) AS yellow_cards,
    toUInt16OrNull(stats['Red Cards']) AS red_cards,
    toUInt16OrNull(stats['Goalkeeper Saves']) AS saves,
    toUInt16OrNull(stats['Total passes']) AS passes_total,
    toUInt16OrNull(stats['Passes accurate']) AS passes_accurate,
    ingested_at
FROM parsed
