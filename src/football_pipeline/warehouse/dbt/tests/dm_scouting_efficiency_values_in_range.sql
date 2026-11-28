SELECT player_id, season
FROM {{ ref('dm_scouting_efficiency') }}
WHERE efficiency_index NOT BETWEEN -{{ var('discipline_penalty') }} AND 100
   OR matches_out_of_squad > squad_matches
   OR (efficiency_index IS NOT NULL AND NOT is_eligible)
   OR pass_accuracy_pct > 100
   OR duels_won_pct > 100
