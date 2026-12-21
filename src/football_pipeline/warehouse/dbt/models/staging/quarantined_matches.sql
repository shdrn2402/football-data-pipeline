-- Finished matches whose details are not loaded: the API omitted them, or their
-- download failed. Derived from raw as a whole, so a match leaves the list once
-- its details arrive. days_missing counts from the day a download first showed the
-- match as finished, not from the match or from the snapshot date, which can be
-- set by hand, so a paused DAG or a backfill raises no false alarm.
{{ config(materialized='table', engine='MergeTree', order_by='(league_id, season, fixture_id)') }}

WITH missing AS
(
    SELECT league_id, season, fixture_id, match_at, home_team_name, away_team_name
    FROM {{ ref('stg_fixtures') }} FINAL
    WHERE status IN ('FT', 'AET', 'PEN')
      AND fixture_id NOT IN (SELECT fixture_id FROM {{ source('raw', 'raw_match_details') }})
),

first_seen AS
(
    SELECT fixture_id, min(toDate(ingested_at)) AS missing_since
    FROM {{ source('raw', 'raw_fixtures') }} FINAL
    WHERE fixture_id IN (SELECT fixture_id FROM missing)
      AND JSONExtractString(payload, 'fixture', 'status', 'short') IN ('FT', 'AET', 'PEN')
    GROUP BY fixture_id
)

SELECT
    m.league_id AS league_id,
    m.season AS season,
    m.fixture_id AS fixture_id,
    m.match_at AS match_at,
    m.home_team_name AS home_team_name,
    m.away_team_name AS away_team_name,
    f.missing_since AS missing_since,
    toInt32(dateDiff('day', f.missing_since, toDate(now('UTC')))) AS days_missing,
    toUInt8(m.fixture_id IN (SELECT fixture_id FROM {{ ref('quarantine_acknowledged') }})) AS is_acknowledged
FROM missing AS m
INNER JOIN first_seen AS f ON f.fixture_id = m.fixture_id
