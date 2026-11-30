-- One row per player season the market value model learns from and is tested on,
-- see docs/scouting_mart_spec.md ("Market value model"). The next value is left
-- out on purpose: only the target derived from it is here.
{{ config(engine='MergeTree', order_by='(season, player_id)') }}

-- Filtered first, so the casts below cannot replace the NULLs the filter reads.
WITH players AS
(
    SELECT *
    FROM {{ ref('dm_scouting_efficiency') }}
    WHERE season BETWEEN 2021 AND 2024
      -- Eredivisie, Liga Portugal, Belgian Pro League and, reported apart, the Championship.
      AND primary_league_id IN (88, 94, 144, 40)
      AND is_eligible
      AND primary_position IN ('D', 'M', 'F')
      AND market_value_eur > 0
      AND next_season_market_value_eur > 0
      AND age_at_season_start IS NOT NULL
      AND key_passes_per_90 IS NOT NULL
      AND tackles_per_90 IS NOT NULL
      AND interceptions_per_90 IS NOT NULL
      AND avg_rating IS NOT NULL
      AND shots_on_per_90 IS NOT NULL
      AND dribbles_success_per_90 IS NOT NULL
      AND blocks_per_90 IS NOT NULL
      AND duels_won_per_90 IS NOT NULL
      AND pass_accuracy_pct IS NOT NULL
      AND efficiency_index IS NOT NULL
)

SELECT
    player_id,
    season,
    primary_league_id,
    primary_position,
    toFloat64(assumeNotNull(market_value_eur)) AS start_value_eur,
    log(start_value_eur) AS log_start_value,
    assumeNotNull(age_at_season_start) AS age_at_season_start,
    total_minutes_played,
    toFloat64(goal_involvement_per_90) AS goal_involvement_per_90,
    toFloat64(assumeNotNull(key_passes_per_90)) AS key_passes_per_90,
    toFloat64(assumeNotNull(tackles_per_90)) AS tackles_per_90,
    toFloat64(assumeNotNull(interceptions_per_90)) AS interceptions_per_90,
    toFloat64(assumeNotNull(avg_rating)) AS avg_rating,
    toFloat64(assumeNotNull(shots_on_per_90)) AS shots_on_per_90,
    toFloat64(assumeNotNull(dribbles_success_per_90)) AS dribbles_success_per_90,
    toFloat64(assumeNotNull(blocks_per_90)) AS blocks_per_90,
    toFloat64(assumeNotNull(duels_won_per_90)) AS duels_won_per_90,
    toFloat64(assumeNotNull(pass_accuracy_pct)) AS pass_accuracy_pct,
    -- Not a feature: one baseline is fitted on it.
    toFloat64(assumeNotNull(efficiency_index)) AS efficiency_index,
    -- The target.
    log(toFloat64(assumeNotNull(next_season_market_value_eur)) / start_value_eur) AS log_value_change
FROM players
