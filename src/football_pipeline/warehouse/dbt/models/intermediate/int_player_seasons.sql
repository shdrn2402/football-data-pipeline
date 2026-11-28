-- One row per player and season with the totals of all clubs and tracked leagues.
-- A metric not recorded in a league season is left out, with its minutes.
{% set optional = {
    'shots_on': 'shots_on',
    'passes_key': 'passes_key',
    'dribbles_success': 'dribbles_success',
    'tackles': 'tackles',
    'interceptions': 'interceptions',
    'blocks': 'blocks',
    'duels_won': 'duels_total',
} %}

WITH match_rows AS
(
    SELECT
        m.*,
        {% for column, flag in optional.items() %}
        if(r.has_{{ flag }}, m.{{ column }}, NULL) AS {{ column }}_known,
        {% endfor %}
        if(r.has_duels_total, m.duels_total, NULL) AS duels_total_known,
        if(r.has_dribbles_success, m.dribbles_attempts, NULL) AS dribbles_attempts_known,
        if(r.has_accuracy AND m.passes_accurate IS NOT NULL, m.passes_total, NULL) AS passes_judged,
        if(r.has_accuracy, m.passes_accurate, NULL) AS passes_accurate_known,
        multiIf(
            m.team_goals IS NULL OR m.opponent_goals IS NULL, NULL,
            m.team_goals > m.opponent_goals, 3,
            m.team_goals = m.opponent_goals, 1,
            0
        ) AS team_points
    FROM {{ ref('stg_player_matches_resolved') }} AS m
    INNER JOIN {{ ref('int_recorded_metrics') }} AS r ON r.league_id = m.league_id AND r.season = m.season
    WHERE m.minutes_played > 0
),

by_league AS
(
    SELECT player_id, season, argMax(league_id, (minutes, league_id)) AS primary_league_id
    FROM
    (
        SELECT player_id, season, league_id, sum(minutes_played) AS minutes
        FROM match_rows
        GROUP BY player_id, season, league_id
    )
    GROUP BY player_id, season
),

by_position AS
(
    SELECT player_id, season, argMax(position, (minutes, position)) AS primary_position
    FROM
    (
        SELECT player_id, season, position, sum(minutes_played) AS minutes
        FROM match_rows
        WHERE position IN ('G', 'D', 'M', 'F')
        GROUP BY player_id, season, position
    )
    GROUP BY player_id, season
),

totals AS
(
    SELECT
        player_id,
        season,
        argMax(player_name, (match_at, fixture_id)) AS match_name,
        argMax(team_id, (match_at, fixture_id)) AS current_club_id,
        uniqExact(team_id) AS clubs_count,
        uniqExact(league_id) AS leagues_count,
        groupUniqArray(league_id) AS league_ids,
        count() AS matches_played,
        countIf(is_starter) AS matches_started,
        sum(minutes_played) AS total_minutes_played,
        ifNull(sum(goals), 0) AS goals_total,
        ifNull(sum(assists), 0) AS assists_total,
        -- Minutes of the matches that have the metric are its denominator.
        sumIf(minutes_played, goals IS NOT NULL) AS counted_minutes,
        {% for column in optional %}
        sum({{ column }}_known) AS {{ column }}_total,
        sumIf(minutes_played, {{ column }}_known IS NOT NULL) AS {{ column }}_minutes,
        {% endfor %}
        sum(duels_total_known) AS duels_total_total,
        sum(dribbles_attempts_known) AS dribbles_attempts_total,
        sum(passes_judged) AS passes_judged_total,
        sum(passes_accurate_known) AS passes_accurate_total,
        sum(rating * minutes_played) AS rating_minutes_sum,
        sumIf(minutes_played, rating IS NOT NULL) AS rating_minutes,
        sum(saves) AS saves_total,
        sum(goals_conceded) AS goals_conceded_total,
        sumIf(minutes_played, saves IS NOT NULL) AS keeping_minutes,
        ifNull(sum(yellow_cards), 0) AS yellow_total,
        ifNull(sum(red_cards), 0) AS red_total,
        sum(fouls_committed) AS fouls_committed_total,
        sum(fouls_drawn) AS fouls_drawn_total,
        sumIf(minutes_played, fouls_committed IS NOT NULL) AS fouls_minutes,
        sum(penalties_conceded) AS penalties_conceded_total,
        sum(team_points * minutes_played) AS points_minutes_sum,
        sumIf(minutes_played, team_points IS NOT NULL) AS points_minutes
    FROM match_rows
    GROUP BY player_id, season
)

SELECT
    t.player_id AS player_id,
    t.season AS season,
    t.* EXCEPT (player_id, season),
    l.primary_league_id AS primary_league_id,
    p.primary_position AS primary_position
FROM totals AS t
INNER JOIN by_league AS l ON l.player_id = t.player_id AND l.season = t.season
LEFT JOIN by_position AS p ON p.player_id = t.player_id AND p.season = t.season
