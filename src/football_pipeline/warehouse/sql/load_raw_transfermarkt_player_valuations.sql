INSERT INTO raw_transfermarkt_player_valuations (snapshot_date, ingested_at, player_id, date, market_value_in_eur, current_club_name)
SELECT
    {snapshot_date:Date},
    _time,
    toUInt64(player_id),
    date,
    market_value_in_eur,
    current_club_name
FROM s3({s3_url:String}, '__AWS_ACCESS_KEY_ID__', '__AWS_SECRET_ACCESS_KEY__', 'CSVWithNames', 'player_id String, date String, market_value_in_eur String, current_club_name String')
-- Without this the date= of the key replaces a file column of the same name.
SETTINGS use_hive_partitioning = 0;
