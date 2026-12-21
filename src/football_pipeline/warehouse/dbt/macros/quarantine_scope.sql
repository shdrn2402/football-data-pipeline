{# Limits the quarantine tests to the leagues and season of a run, if it names them.
   A run with an as-of date leaves matches out on purpose, and a later run of
   another season must not fail because of them. #}
{% macro quarantine_scope() -%}
NOT is_acknowledged
{%- if var('quarantine_season', none) is not none %}
  AND season = {{ var('quarantine_season') | int }}
{%- endif %}
{%- if var('quarantine_league_ids', []) %}
  AND league_id IN ({{ var('quarantine_league_ids') | map('int') | join(', ') }})
{%- endif %}
{%- endmacro %}
