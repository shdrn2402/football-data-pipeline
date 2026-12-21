INSERT INTO raw_injuries (league_id, season, snapshot_date, fixture_id, player_id, ingested_at, payload, missing_id_hash, snapshot_team_id)
SELECT
    {league_id:UInt32},
    {season:UInt16},
    {snapshot_date:Date},
    JSONExtractUInt(item, 'fixture', 'id'),
    JSONExtractUInt(item, 'player', 'id'),
    parseDateTime64BestEffort(JSONExtractString(json, '_metadata', 'ingested_at'), 3, 'UTC'),
    item,
    if(
        JSONExtractUInt(item, 'fixture', 'id') = 0 OR JSONExtractUInt(item, 'player', 'id') = 0,
        cityHash64(position, item),
        0
    ),
    {team_id:UInt32}
FROM s3({s3_url:String}, '__AWS_ACCESS_KEY_ID__', '__AWS_SECRET_ACCESS_KEY__', 'JSONAsString', 'json String')
ARRAY JOIN
    JSONExtractArrayRaw(json, 'payload', 'response') AS item,
    arrayEnumerate(JSONExtractArrayRaw(json, 'payload', 'response')) AS position;
