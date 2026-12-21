-- Missing for too long: load the match by hand, or add it to the seed
-- quarantine_acknowledged once the user has confirmed the source does not have it.
SELECT league_id, season, fixture_id, days_missing
FROM {{ ref('quarantined_matches') }}
WHERE {{ quarantine_scope() }}
  AND days_missing >= {{ var('quarantine_days') }}
