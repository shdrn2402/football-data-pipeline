{# Keeps the latest version of every match of raw_match_details. FINAL alone is not
   enough: the league and season are part of the key, so a match that moved to
   another one keeps its older row. #}
{% macro is_latest_match_version() -%}
(fixture_id, ingested_at) IN
(
    SELECT fixture_id, max(ingested_at)
    FROM {{ source('raw', 'raw_match_details') }}
    GROUP BY fixture_id
)
{%- endmacro %}

{# Post-hook of the models that are delete_insert by match. They replace only matches
   with new rows, so a match whose latest version lost its section would keep the old
   ones. Runs after the insert: until then the old rows stay. A match that is not in
   raw at all is kept, as that is a loss of data and a test must report it. Without
   such rows it returns nothing, as every DELETE is a mutation. #}
{% macro delete_superseded_matches() -%}
{%- set condition -%}
fixture_id IN (SELECT fixture_id FROM {{ source('raw', 'raw_match_details') }})
AND NOT {{ is_latest_match_version() }}
{%- endset -%}
{%- if execute and flags.WHICH in ['run', 'build']
    and run_query('SELECT count() FROM ' ~ this ~ ' WHERE ' ~ condition).columns[0].values()[0] | int > 0 -%}
DELETE FROM {{ this }} WHERE {{ condition }}
{%- endif -%}
{%- endmacro %}
