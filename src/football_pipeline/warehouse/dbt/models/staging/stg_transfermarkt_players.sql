-- One row per Transfermarkt player of the latest dataset snapshot.
{{ config(materialized='table', engine='MergeTree', order_by='transfermarkt_player_id') }}

SELECT
    player_id AS transfermarkt_player_id,
    name AS player_name,
    toDate32OrNull(substring(date_of_birth, 1, 10)) AS birth_date,
    nullIf(country_of_citizenship, '') AS citizenship,
    snapshot_date
FROM {{ source('raw', 'raw_transfermarkt_players') }} FINAL
WHERE snapshot_date =
    (SELECT max(snapshot_date) FROM {{ source('raw', 'raw_transfermarkt_players') }})
