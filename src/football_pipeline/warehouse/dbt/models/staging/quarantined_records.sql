-- Player and injury records left out of staging, as they came without an ID.
-- Derived from the latest snapshot of each league season, so the list
-- starts anew with every snapshot. Too many of them fail the build before
-- this model (raw_players_have_ids, raw_injuries_have_ids).
{{ config(materialized='table', engine='MergeTree', order_by='(dataset, league_id, season)') }}

SELECT
    'players' AS dataset,
    league_id,
    season,
    snapshot_date,
    toUInt64(0) AS fixture_id,
    player_id,
    ingested_at,
    payload
FROM {{ source('raw', 'raw_players') }} FINAL
WHERE player_id = 0
  AND {{ in_latest_league_snapshot('raw_players') }}

UNION ALL

SELECT
    'injuries' AS dataset,
    league_id,
    season,
    snapshot_date,
    fixture_id,
    player_id,
    ingested_at,
    payload
FROM {{ source('raw', 'raw_injuries') }} FINAL
WHERE (player_id = 0 OR fixture_id = 0)
  AND {{ in_latest_league_snapshot('raw_injuries') }}
