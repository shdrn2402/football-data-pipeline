-- Which metrics the source recorded in a league season. Staging reads a missing
-- count of a player who played as zero, which is wrong where a whole league
-- season lacks the metric: such a season shows almost no events of its kind.
{% set metrics = ['shots_on', 'passes_key', 'dribbles_success', 'tackles', 'interceptions', 'blocks', 'duels_total'] %}

WITH rates AS
(
    SELECT
        league_id,
        season,
        {% for metric in metrics %}
        sum({{ metric }}) / sum(minutes_played) AS {{ metric }}_rate,
        {% endfor %}
        countIf(passes_accurate IS NOT NULL) / nullIf(countIf(passes_total > 0), 0) AS accuracy_share
    FROM {{ ref('stg_player_matches_resolved') }}
    WHERE minutes_played > 0
    GROUP BY league_id, season
),

medians AS
(
    SELECT
        {% for metric in metrics %}
        quantileExact(0.5)(ifNull({{ metric }}_rate, 0)) AS {{ metric }}_median{{ "," if not loop.last }}
        {% endfor %}
    FROM rates
)

SELECT
    league_id,
    season,
    {% for metric in metrics %}
    ifNull({{ metric }}_rate > 0 AND {{ metric }}_rate >= {{ var('recorded_share') }} * {{ metric }}_median, 0) AS has_{{ metric }},
    {% endfor %}
    ifNull(accuracy_share >= {{ var('recorded_share') }}, 0) AS has_accuracy
FROM rates
CROSS JOIN medians
