{# Keeps the rows of the latest snapshot of each league season of a raw table.
   A snapshot of one team never stands for its league. #}
{% macro in_latest_league_snapshot(table) -%}
snapshot_team_id = 0
AND (league_id, season, snapshot_date) IN
(
    SELECT league_id, season, max(snapshot_date)
    FROM {{ source('raw', table) }}
    WHERE snapshot_team_id = 0
    GROUP BY league_id, season
)
{%- endmacro %}
