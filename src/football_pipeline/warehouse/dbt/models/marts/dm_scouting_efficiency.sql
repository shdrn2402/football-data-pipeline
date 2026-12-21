-- One row per player and season for screening, see docs/scouting_mart_spec.md.
-- Rebuilt as a whole; dbt swaps the new table in, so readers never see it empty.
{{ config(engine='MergeTree', order_by='(season, player_id)') }}

{% set groups = ['attack', 'creation', 'defence', 'passing', 'rating', 'keeping'] %}
{# Metrics ranked within a comparison group, and the index group each belongs to. #}
{% set ranked = {
    'goal_involvement_per_90': 'attack',
    'shots_on_per_90': 'creation',
    'key_passes_per_90': 'creation',
    'dribbles_success_per_90': 'creation',
    'tackles_per_90': 'defence',
    'interceptions_per_90': 'defence',
    'blocks_per_90': 'defence',
    'duels_won_per_90': 'defence',
    'pass_accuracy_pct': 'passing',
    'avg_rating': 'rating',
    'saves_per_90': 'keeping',
    'goals_conceded_per_90': 'keeping',
    'cards_per_90': none,
} %}

{% set peers = 'season, primary_league_id, primary_position, is_ranked' %}

WITH season_calendar AS
(
    SELECT
        league_id,
        season,
        toDate32(min(match_at)) AS starts_on,
        countIf(status IN ('NS', 'TBD', 'PST', '1H', 'HT', '2H', 'ET', 'BT', 'P', 'SUSP', 'INT', 'LIVE')) = 0 AS is_complete,
        toDate(max(ingested_at)) AS updated_on
    FROM {{ ref('stg_fixtures') }} FINAL
    GROUP BY league_id, season
),

-- Fixtures can be fresh while the match details are not, so both dates are kept.
last_matches AS
(
    SELECT league_id, season, toDate(max(match_at)) AS last_match_on
    FROM {{ ref('stg_player_matches') }}
    -- A match can list its players without any statistics.
    WHERE minutes_played > 0
    GROUP BY league_id, season
),

-- League seasons in which /injuries covers at least 90% of the played matches.
suspension_coverage AS
(
    SELECT s.league_id AS league_id, s.season AS season
    FROM
        (SELECT league_id, season, uniqExact(fixture_id) AS played FROM {{ ref('stg_player_matches') }} GROUP BY league_id, season) AS s
    INNER JOIN
        (SELECT league_id, season, uniqExact(fixture_id) AS reported FROM {{ ref('stg_injuries') }}
         WHERE fixture_id IN (SELECT fixture_id FROM {{ ref('stg_player_matches') }})
         GROUP BY league_id, season) AS i
    ON i.league_id = s.league_id AND i.season = s.season
    WHERE i.reported >= 0.9 * s.played
),

suspensions AS
(
    SELECT season, player_id, uniqExact(fixture_id) AS matches
    FROM {{ ref('stg_injuries') }}
    WHERE type = 'Missing Fixture'
      AND reason IN ('Red Card', 'Yellow Cards', 'Suspended', 'Red card Suspended')
      AND fixture_id IN (SELECT fixture_id FROM {{ ref('stg_fixtures') }} FINAL WHERE status IN ('FT', 'AET', 'PEN'))
    GROUP BY season, player_id
),

metrics AS
(
    SELECT
        s.player_id AS player_id,
        s.season AS season,
        if(p.player_id = 0 OR p.player_name = '', s.match_name, p.player_name) AS player_name,
        if(p.player_id = 0, NULL, p.birth_date) AS birth_date,
        if(birth_date IS NULL, NULL, intDiv(toYYYYMMDD(c.starts_on) - toYYYYMMDD(assumeNotNull(birth_date)), 10000)) AS age_at_season_start,
        if(p.player_id = 0, NULL, p.nationality) AS nationality,
        s.primary_position AS primary_position,
        s.primary_league_id AS primary_league_id,
        s.current_club_id AS current_club_id,
        s.clubs_count AS clubs_count,
        c.is_complete AS is_season_complete,
        c.updated_on AS league_updated_on,
        l.last_match_on AS league_last_match_on,
        s.matches_played AS matches_played,
        s.matches_started AS matches_started,
        s.total_minutes_played AS total_minutes_played,
        s.total_minutes_played >= {{ var('min_minutes') }} AS is_eligible,
        NOT is_eligible AND s.goals_total + s.assists_total >= 3 AS is_impact_sub,
        -- Only eligible players with a known position are compared.
        is_eligible AND s.primary_position != '' AS is_ranked,
        s.goals_total AS goals,
        s.assists_total AS assists,
        ifNull({{ per_90('s.goals_total', 's.counted_minutes') }}, 0) AS goals_per_90,
        ifNull({{ per_90('s.assists_total', 's.counted_minutes') }}, 0) AS assists_per_90,
        ifNull({{ per_90('(s.goals_total + s.assists_total)', 's.counted_minutes') }}, 0) AS goal_involvement_per_90,
        {{ per_90('s.shots_on_total', 's.shots_on_minutes') }} AS shots_on_per_90,
        {{ per_90('s.passes_key_total', 's.passes_key_minutes') }} AS key_passes_per_90,
        {{ per_90('s.dribbles_success_total', 's.dribbles_success_minutes') }} AS dribbles_success_per_90,
        {{ per_90('s.tackles_total', 's.tackles_minutes') }} AS tackles_per_90,
        {{ per_90('s.interceptions_total', 's.interceptions_minutes') }} AS interceptions_per_90,
        {{ per_90('s.blocks_total', 's.blocks_minutes') }} AS blocks_per_90,
        {{ per_90('s.duels_won_total', 's.duels_won_minutes') }} AS duels_won_per_90,
        {{ percentage('s.duels_won_total', 's.duels_total_total') }} AS duels_won_pct,
        least({{ percentage('s.dribbles_success_total', 's.dribbles_attempts_total') }}, 100) AS dribbles_success_pct,
        {{ percentage('s.passes_accurate_total', 's.passes_judged_total') }} AS pass_accuracy_pct,
        s.rating_minutes_sum / nullIf(s.rating_minutes, 0) AS avg_rating,
        if(s.primary_position = 'G', {{ per_90('s.saves_total', 's.keeping_minutes') }}, NULL) AS saves_per_90,
        if(s.primary_position = 'G', {{ per_90('s.goals_conceded_total', 's.keeping_minutes') }}, NULL) AS goals_conceded_per_90,
        s.yellow_total AS yellow_cards,
        s.red_total AS red_cards,
        ifNull({{ per_90('(s.yellow_total + s.red_total)', 's.counted_minutes') }}, 0) AS cards_per_90,
        {{ per_90('s.fouls_committed_total', 's.fouls_minutes') }} AS fouls_committed_per_90,
        {{ per_90('s.fouls_drawn_total', 's.fouls_minutes') }} AS fouls_drawn_per_90,
        s.penalties_conceded_total AS penalties_conceded,
        r.has_shots_on AND r.has_passes_key AND r.has_dribbles_success AND r.has_tackles
            AND r.has_interceptions AND r.has_blocks AND r.has_duels_total AND r.has_accuracy AS index_metrics_complete,
        q.squad_matches AS squad_matches,
        q.matches_out_of_squad AS matches_out_of_squad,
        if(
            hasAll((SELECT groupArray((league_id, season)) FROM suspension_coverage), arrayMap(league -> (league, s.season), s.league_ids)),
            ifNull(x.matches, 0), NULL
        ) AS suspension_matches_missed,
        s.points_minutes_sum / nullIf(s.points_minutes, 0) AS team_points_per_match
    FROM {{ ref('int_player_seasons') }} AS s
    INNER JOIN season_calendar AS c ON c.league_id = s.primary_league_id AND c.season = s.season
    INNER JOIN last_matches AS l ON l.league_id = s.primary_league_id AND l.season = s.season
    INNER JOIN {{ ref('int_recorded_metrics') }} AS r ON r.league_id = s.primary_league_id AND r.season = s.season
    LEFT JOIN {{ ref('stg_players') }} AS p ON p.player_id = s.player_id
    LEFT JOIN {{ ref('int_squad_presence') }} AS q ON q.season = s.season AND q.player_id = s.player_id
    LEFT JOIN (SELECT season, player_id, toNullable(matches) AS matches FROM suspensions) AS x
        ON x.season = s.season AND x.player_id = s.player_id
),

percentiles AS
(
    SELECT
        *,
        multiIf(age_at_season_start IS NULL, '', age_at_season_start < 21, 'U21', age_at_season_start < 24, '21-23', '24+') AS age_group,
        {% for metric in ranked %}
        {{ percentile(metric, peers) }} AS {{ metric }}_rank{{ "," if not loop.last }}
        {% endfor %}
    FROM metrics
),

grouped AS
(
    SELECT
        *,
        {% for group in groups %}
        arrayFilter(x -> x IS NOT NULL, [
            {% set members = [] %}
            {% for metric, owner in ranked.items() if owner == group %}
            {# Conceding fewer goals is better. #}
            {% do members.append('100 - goals_conceded_per_90_rank' if metric == 'goals_conceded_per_90' else metric ~ '_rank') %}
            {% endfor %}
            {{ members | join(', ') }}
        ]) AS {{ group }}_ranks,
        if(empty({{ group }}_ranks), NULL, arrayAvg(arrayMap(x -> assumeNotNull(x), {{ group }}_ranks))) AS {{ group }}_score{{ "," if not loop.last }}
        {% endfor %}
    FROM percentiles
),

weights AS
(
    SELECT
        position,
        {% for group in groups %}
        toFloat64(sumIf(weight, metric_group = '{{ group }}')) AS {{ group }}_weight{{ "," if not loop.last }}
        {% endfor %}
    FROM {{ ref('position_weights') }}
    GROUP BY position
),

-- A group nobody in a comparison group has, because the source did not record it,
-- gives up its weight to the others.
weighted AS
(
    SELECT
        g.*,
        {% for group in groups %}
        if(count(g.{{ group }}_score) OVER (PARTITION BY {{ peers }}) > 0, w.{{ group }}_weight, 0) AS {{ group }}_used,
        {% endfor %}
        {% for group in groups %}
        ({{ group }}_used > 0 AND g.{{ group }}_score IS NULL) AS {{ group }}_missing{{ "," if not loop.last }}
        {% endfor %}
    FROM grouped AS g
    LEFT JOIN weights AS w ON w.position = g.primary_position
),

indexed AS
(
    SELECT
        *,
        if(
            NOT is_ranked
                OR {% for group in groups %}{{ group }}_missing{{ " OR " if not loop.last }}{% endfor %},
            NULL,
            ({% for group in groups %}{{ group }}_used * ifNull({{ group }}_score, 0){{ " + " if not loop.last }}{% endfor %})
                / nullIf({% for group in groups %}{{ group }}_used{{ " + " if not loop.last }}{% endfor %}, 0)
                - {{ var('discipline_penalty') }} * ifNull(cards_per_90_rank, 0) / 100
        ) AS efficiency_index
    FROM weighted
),

ranked_index AS
(
    SELECT
        *,
        {{ percentile('efficiency_index', peers ~ ', isNull(efficiency_index)') }} AS position_rank,
        if(age_group = '', NULL, {{ percentile('efficiency_index', peers ~ ', age_group, isNull(efficiency_index)') }}) AS age_group_rank
    FROM indexed
),

-- The season cut-off is 30 June after the season, the next one a year later.
dated AS
(
    SELECT
        r.*,
        t.transfermarkt_player_id AS transfermarkt_player_id,
        makeDate(r.season + 1, 6, 30) AS cutoff,
        makeDate(r.season + 2, 6, 30) AS next_cutoff
    FROM ranked_index AS r
    LEFT JOIN {{ ref('stg_transfermarkt_matches') }} AS t ON t.player_id = r.player_id
),

-- ASOF takes the latest valuation on or before a cut-off. It counts if it is
-- recent enough and the cut-off had passed when the dataset was loaded. Without
-- a valuation the joined date is 1970-01-01, which is never recent enough.
priced AS
(
    SELECT
        d.*,
        if(
            d.cutoff <= (SELECT max(snapshot_date) FROM {{ ref('stg_transfermarkt_valuations') }})
                AND dateDiff('day', v.valuation_date, d.cutoff) <= {{ var('max_valuation_age_days') }},
            toNullable(v.market_value_eur), NULL
        ) AS start_value,
        if(
            d.next_cutoff <= (SELECT max(snapshot_date) FROM {{ ref('stg_transfermarkt_valuations') }})
                AND dateDiff('day', n.valuation_date, d.next_cutoff) <= {{ var('max_valuation_age_days') }}
                AND n.valuation_date > d.cutoff,
            toNullable(n.market_value_eur), NULL
        ) AS next_value
    FROM dated AS d
    ASOF LEFT JOIN {{ ref('stg_transfermarkt_valuations') }} AS v
        ON v.transfermarkt_player_id = d.transfermarkt_player_id AND d.cutoff >= v.valuation_date
    ASOF LEFT JOIN {{ ref('stg_transfermarkt_valuations') }} AS n
        ON n.transfermarkt_player_id = d.transfermarkt_player_id AND d.next_cutoff >= n.valuation_date
)

SELECT
    toUInt64(player_id) AS player_id,
    toUInt16(season) AS season,
    player_name,
    CAST(age_at_season_start, 'Nullable(UInt8)') AS age_at_season_start,
    CAST(nationality, 'LowCardinality(Nullable(String))') AS nationality,
    CAST(primary_position, 'LowCardinality(String)') AS primary_position,
    toUInt32(primary_league_id) AS primary_league_id,
    toUInt64(current_club_id) AS current_club_id,
    toUInt8(clubs_count) AS clubs_count,
    toUInt8(is_season_complete) AS is_season_complete,
    league_updated_on,
    league_last_match_on,
    toUInt8(index_metrics_complete) AS index_metrics_complete,
    toUInt16(matches_played) AS matches_played,
    toUInt16(matches_started) AS matches_started,
    toUInt32(total_minutes_played) AS total_minutes_played,
    toUInt8(is_eligible) AS is_eligible,
    toUInt8(is_impact_sub) AS is_impact_sub,
    toUInt16(goals) AS goals,
    toUInt16(assists) AS assists,
    {% for column in ['goals_per_90', 'assists_per_90', 'goal_involvement_per_90', 'cards_per_90'] %}
    toDecimal64(round(ifNotFinite(toFloat64(assumeNotNull({{ column }})), 0), 2), 2) AS {{ column }},
    {% endfor %}
    {% for column in ['shots_on_per_90', 'key_passes_per_90', 'dribbles_success_per_90', 'tackles_per_90',
        'interceptions_per_90', 'blocks_per_90', 'duels_won_per_90', 'duels_won_pct', 'dribbles_success_pct',
        'pass_accuracy_pct', 'avg_rating', 'saves_per_90', 'goals_conceded_per_90', 'fouls_committed_per_90',
        'fouls_drawn_per_90', 'team_points_per_match'] %}
    {{ nullable_decimal(column, 7, 2) }} AS {{ column }},
    {% endfor %}
    toUInt16(yellow_cards) AS yellow_cards,
    toUInt16(red_cards) AS red_cards,
    CAST(penalties_conceded, 'Nullable(UInt8)') AS penalties_conceded,
    CAST(squad_matches, 'Nullable(UInt16)') AS squad_matches,
    CAST(matches_out_of_squad, 'Nullable(UInt16)') AS matches_out_of_squad,
    CAST(suspension_matches_missed, 'Nullable(UInt16)') AS suspension_matches_missed,
    {{ nullable_decimal('position_rank', 5, 2) }} AS position_percentile,
    {{ nullable_decimal('age_group_rank', 5, 2) }} AS age_group_percentile,
    {{ nullable_decimal('efficiency_index', 8, 3) }} AS efficiency_index,
    start_value::Nullable(Decimal(12, 2)) AS market_value_eur,
    next_value::Nullable(Decimal(12, 2)) AS next_season_market_value_eur,
    (next_value - start_value)::Nullable(Decimal(12, 2)) AS value_delta_eur,
    {{ nullable_decimal('100 * toFloat64(next_value - start_value) / nullIf(toFloat64(start_value), 0)', 10, 2) }} AS price_growth_pct
FROM priced
