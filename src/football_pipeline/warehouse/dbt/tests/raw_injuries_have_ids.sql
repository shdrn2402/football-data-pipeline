-- A changed response format would load zeros silently. This runs before the model
-- and a failure skips it, so staging and the mart keep the previous data.
{{ snapshots_with_missing_ids('raw_injuries', 'player_id = 0 OR fixture_id = 0') }}
