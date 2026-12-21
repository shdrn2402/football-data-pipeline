-- The source may still deliver these matches, so they are only a warning.
{{ config(severity='warn') }}

SELECT league_id, season, fixture_id, days_missing
FROM {{ ref('quarantined_matches') }}
WHERE {{ quarantine_scope() }}
  AND days_missing < {{ var('quarantine_days') }}
