-- Players and market values must come from one dataset snapshot. The files are loaded
-- one after the other, so a failed load can leave the tables on different dates.
-- Without a loaded dataset both are empty, which is allowed.
WITH snapshots AS
(
    SELECT
        (SELECT groupUniqArray(snapshot_date) FROM {{ ref('stg_transfermarkt_players') }}) AS players,
        (SELECT groupUniqArray(snapshot_date) FROM {{ ref('stg_transfermarkt_valuations') }}) AS valuations
)

SELECT players, valuations
FROM snapshots
WHERE players != valuations
