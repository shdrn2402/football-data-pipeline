{% macro per_90(total, minutes) %}90 * {{ total }} / nullIf({{ minutes }}, 0){% endmacro %}
{% macro percentage(part, whole) %}100 * {{ part }} / nullIf({{ whole }}, 0){% endmacro %}
{# At most 100, for a source that counts more successes than attempts. Not least(),
   which skips a NULL and would turn an unknown share into 100. #}
{% macro capped_percentage(part, whole) -%}
if({{ percentage(part, whole) }} > 100, 100, {{ percentage(part, whole) }})
{%- endmacro %}
{# Share of the comparison group ranked below, 0 to 100; 50 for a group of one. #}
{% macro percentile(value, partition) %}
if(
    NOT is_ranked OR {{ value }} IS NULL, NULL,
    if(
        count({{ value }}) OVER (PARTITION BY {{ partition }}) = 1, 50,
        100 * (rank() OVER (PARTITION BY {{ partition }}, isNull({{ value }}) ORDER BY {{ value }}) - 1)
            / (count({{ value }}) OVER (PARTITION BY {{ partition }}) - 1)
    )
)
{% endmacro %}
{# ClickHouse converts the hidden value of a NULL too, which may be a division by
   zero, so it is replaced before the conversion. #}
{% macro nullable_decimal(value, precision, scale) -%}
if(
    isNull({{ value }}), NULL,
    toNullable(toDecimal64(round(ifNotFinite(toFloat64(assumeNotNull({{ value }})), 0), {{ scale }}), {{ scale }}))
)::Nullable(Decimal({{ precision }}, {{ scale }}))
{%- endmacro %}
