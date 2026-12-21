-- A changed response format would load zeros silently. This runs before the model.
-- An older version left under another league or season is not read by any model.
SELECT fixture_id
FROM {{ source('raw', 'raw_match_details') }} FINAL
WHERE {{ is_latest_match_version() }}
  AND (
      fixture_id = 0
      OR league_id = 0
      OR season = 0
      OR arrayExists(
          team -> JSONExtractUInt(team, 'team', 'id') = 0,
          JSONExtractArrayRaw(payload, 'players')
      )
  )
