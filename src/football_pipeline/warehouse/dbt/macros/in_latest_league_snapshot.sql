{# Keeps the rows of the latest snapshot of each league season of a raw table. #}
{% macro in_latest_league_snapshot(table) -%}
(league_id, season, snapshot_date) IN
(
    SELECT league_id, season, max(snapshot_date)
    FROM {{ source('raw', table) }}
    GROUP BY league_id, season
)
{%- endmacro %}
