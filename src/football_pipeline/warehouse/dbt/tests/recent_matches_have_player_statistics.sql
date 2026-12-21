-- Finished matches of the last days without player statistics. If the section is empty,
-- the match is missing from the mart; if it lists players without any count, only
-- their minutes are there. Older ones are known gaps of the source.
{{ config(severity='warn') }}

SELECT league_id, season, fixture_id
FROM {{ source('raw', 'raw_match_details') }} FINAL
WHERE {{ is_latest_match_version() }}
  AND JSONExtractString(payload, 'fixture', 'status', 'short') IN ('FT', 'AET', 'PEN')
  AND toDate(parseDateTimeBestEffortOrNull(JSONExtractString(payload, 'fixture', 'date'), 'UTC'))
      >= toDate(now('UTC')) - {{ var('recent_match_days') }}
  AND fixture_id NOT IN (SELECT fixture_id FROM {{ ref('stg_player_matches') }} WHERE passes_total IS NOT NULL)
