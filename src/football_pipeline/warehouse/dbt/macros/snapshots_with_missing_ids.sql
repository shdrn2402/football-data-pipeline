{# League snapshots with too many records without an ID. A single record is never
   an error, as in a small snapshot it alone would exceed any percentage. The IDs themselves are
   checked, as rows loaded before missing_id_hash existed have 0 there. #}
{% macro snapshots_with_missing_ids(table, id_is_missing) -%}
SELECT
    league_id,
    season,
    snapshot_date,
    countIf({{ id_is_missing }}) AS missing,
    count() AS records
FROM {{ source('raw', table) }} FINAL
WHERE {{ in_latest_league_snapshot(table) }}
GROUP BY league_id, season, snapshot_date
HAVING missing > 1 AND 100 * missing > {{ var('max_missing_id_percent') }} * records
{%- endmacro %}
