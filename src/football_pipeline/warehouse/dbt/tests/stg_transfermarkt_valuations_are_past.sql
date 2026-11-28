-- A valuation precedes the snapshot. Equal dates mean the loader read the date
-- of the object key instead of the date in the file.
SELECT transfermarkt_player_id, valuation_date
FROM {{ ref('stg_transfermarkt_valuations') }}
WHERE valuation_date >= snapshot_date
