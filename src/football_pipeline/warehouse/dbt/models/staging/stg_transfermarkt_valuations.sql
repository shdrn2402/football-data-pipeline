-- One row per Transfermarkt player and valuation date of the latest snapshot.
{{ config(materialized='table', engine='MergeTree', order_by='(transfermarkt_player_id, valuation_date)') }}

SELECT
    player_id AS transfermarkt_player_id,
    toDate(date) AS valuation_date,
    toDecimal64(market_value_in_eur, 2) AS market_value_eur,
    nullIf(current_club_name, '') AS club_name,
    snapshot_date
FROM {{ source('raw', 'raw_transfermarkt_player_valuations') }} FINAL
WHERE snapshot_date =
    (SELECT max(snapshot_date) FROM {{ source('raw', 'raw_transfermarkt_player_valuations') }})
    AND market_value_in_eur != ''
