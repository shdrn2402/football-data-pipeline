-- A few broken records do not stop the load, so they are only a warning.
{{ config(severity='warn') }}

SELECT dataset, league_id, season, snapshot_date, fixture_id, player_id
FROM {{ ref('quarantined_records') }}
