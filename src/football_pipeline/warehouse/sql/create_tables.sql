-- Staging tables are built and owned by dbt.

-- One row per fixture per snapshot, keeping the original API JSON untouched.
CREATE TABLE IF NOT EXISTS raw_fixtures
(
    league_id UInt32,
    season UInt16,
    snapshot_date Date,
    fixture_id UInt64,
    ingested_at DateTime64(3, 'UTC'),
    payload String
)
ENGINE = ReplacingMergeTree(ingested_at)
PARTITION BY (league_id, season)
ORDER BY (league_id, season, snapshot_date, fixture_id);

-- Latest details of every match. source_modified_at is the S3 modification time,
-- which tells whether the object changed since it was loaded.
CREATE TABLE IF NOT EXISTS raw_match_details
(
    league_id UInt32,
    season UInt16,
    fixture_id UInt64,
    ingested_at DateTime64(3, 'UTC'),
    source_modified_at DateTime('UTC'),
    payload String
)
ENGINE = ReplacingMergeTree(ingested_at)
PARTITION BY (league_id, season)
ORDER BY (league_id, season, fixture_id);

-- One row per player of a players snapshot. missing_id_hash is 0,
-- or a hash of the record and its position if it came without an ID: such records would otherwise
-- share a key and collapse into one row, which hides how many there are.
-- snapshot_team_id is 0 for a snapshot of the whole league, or the team it was limited to.
-- The ALTER adds both columns to tables made before them and changes nothing on later runs.
-- It is one statement, as a sorting key takes only columns added by the same ALTER.
CREATE TABLE IF NOT EXISTS raw_players
(
    league_id UInt32,
    season UInt16,
    snapshot_date Date,
    player_id UInt64,
    ingested_at DateTime64(3, 'UTC'),
    payload String,
    missing_id_hash UInt64,
    snapshot_team_id UInt32
)
ENGINE = ReplacingMergeTree(ingested_at)
PARTITION BY (league_id, season)
ORDER BY (league_id, season, snapshot_date, player_id, missing_id_hash, snapshot_team_id);

ALTER TABLE raw_players
    ADD COLUMN IF NOT EXISTS missing_id_hash UInt64,
    ADD COLUMN IF NOT EXISTS snapshot_team_id UInt32,
    MODIFY ORDER BY (league_id, season, snapshot_date, player_id, missing_id_hash, snapshot_team_id);

-- One row per requested player of a sidelined snapshot, '[]' without absences.
-- snapshot_team_id works as in raw_players.
CREATE TABLE IF NOT EXISTS raw_sidelined
(
    league_id UInt32,
    season UInt16,
    snapshot_date Date,
    player_id UInt64,
    ingested_at DateTime64(3, 'UTC'),
    periods String,
    snapshot_team_id UInt32
)
ENGINE = ReplacingMergeTree(ingested_at)
PARTITION BY (league_id, season)
ORDER BY (league_id, season, snapshot_date, player_id, snapshot_team_id);

ALTER TABLE raw_sidelined
    ADD COLUMN IF NOT EXISTS snapshot_team_id UInt32,
    MODIFY ORDER BY (league_id, season, snapshot_date, player_id, snapshot_team_id);

-- One row per player and match of an injuries snapshot.
-- missing_id_hash and snapshot_team_id work as in raw_players.
CREATE TABLE IF NOT EXISTS raw_injuries
(
    league_id UInt32,
    season UInt16,
    snapshot_date Date,
    fixture_id UInt64,
    player_id UInt64,
    ingested_at DateTime64(3, 'UTC'),
    payload String,
    missing_id_hash UInt64,
    snapshot_team_id UInt32
)
ENGINE = ReplacingMergeTree(ingested_at)
PARTITION BY (league_id, season)
ORDER BY (league_id, season, snapshot_date, fixture_id, player_id, missing_id_hash, snapshot_team_id);

ALTER TABLE raw_injuries
    ADD COLUMN IF NOT EXISTS missing_id_hash UInt64,
    ADD COLUMN IF NOT EXISTS snapshot_team_id UInt32,
    MODIFY ORDER BY (league_id, season, snapshot_date, fixture_id, player_id, missing_id_hash, snapshot_team_id);

-- One row per player of a transfermarkt-datasets snapshot, values as in the file.
-- Current and highest market values are not loaded: they would leak the future.
CREATE TABLE IF NOT EXISTS raw_transfermarkt_players
(
    snapshot_date Date,
    player_id UInt64,
    ingested_at DateTime('UTC'),
    name String,
    date_of_birth String,
    country_of_citizenship String
)
ENGINE = ReplacingMergeTree(ingested_at)
ORDER BY (snapshot_date, player_id);

-- One row per player and valuation date of a transfermarkt-datasets snapshot.
CREATE TABLE IF NOT EXISTS raw_transfermarkt_player_valuations
(
    snapshot_date Date,
    player_id UInt64,
    date String,
    ingested_at DateTime('UTC'),
    market_value_in_eur String,
    current_club_name String
)
ENGINE = ReplacingMergeTree(ingested_at)
ORDER BY (snapshot_date, player_id, date);
