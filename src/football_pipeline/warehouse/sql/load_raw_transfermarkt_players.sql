INSERT INTO raw_transfermarkt_players (snapshot_date, ingested_at, player_id, name, date_of_birth, country_of_citizenship)
SELECT
    {snapshot_date:Date},
    _time,
    toUInt64(player_id),
    name,
    date_of_birth,
    country_of_citizenship
FROM s3({s3_url:String}, '__AWS_ACCESS_KEY_ID__', '__AWS_SECRET_ACCESS_KEY__', 'CSVWithNames', 'player_id String, name String, date_of_birth String, country_of_citizenship String')
-- Without this the date= of the key replaces a file column of the same name.
SETTINGS use_hive_partitioning = 0;
