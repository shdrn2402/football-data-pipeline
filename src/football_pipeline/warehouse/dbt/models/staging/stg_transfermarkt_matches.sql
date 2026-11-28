-- One row per player matched to a Transfermarkt player of the same birth date.
-- The first rule that names exactly one candidate wins:
--   full_name         the names are equal
--   name_within_name  every word of a two-word or longer name is in the full name
--   surname           the only candidate sharing a surname; a suffix such as
--                     Junior is not one
-- A surname match is dropped if a stronger rule gives the same Transfermarkt
-- player to someone else, such as a twin. Reviewed wrong pairs are in the seed
-- transfermarkt_match_rejections, and reviewed right ones the rules miss in
-- transfermarkt_match_overrides (rule "reviewed").
{{ config(materialized='table', engine='MergeTree', order_by='player_id') }}

{% set suffixes = "['junior', 'jr', 'filho', 'neto', 'sobrinho']" %}

WITH pairs AS
(
    SELECT
        p.player_id AS player_id,
        t.transfermarkt_player_id AS transfermarkt_player_id,
        {{ name_words("concat(p.first_name, ' ', p.last_name)") }} AS full_words,
        {{ name_words('p.player_name') }} AS short_words,
        {{ name_words('t.player_name') }} AS words
    FROM {{ ref('stg_players') }} AS p
    INNER JOIN {{ ref('stg_transfermarkt_players') }} AS t
        ON assumeNotNull(t.birth_date) = assumeNotNull(p.birth_date)
    WHERE p.birth_date IS NOT NULL AND t.birth_date IS NOT NULL
        AND (p.player_id, t.transfermarkt_player_id) NOT IN
            (SELECT player_id, transfermarkt_player_id FROM {{ ref('transfermarkt_match_rejections') }})
),

judged AS
(
    SELECT
        player_id,
        transfermarkt_player_id,
        notEmpty(words) AND (
            words = full_words OR words = short_words
            OR arraySort(arrayDistinct(words)) = arraySort(arrayDistinct(full_words))
        ) AS is_full_name,
        length(words) > 1 AND hasAll(full_words, words) AS is_name_within_name,
        (notEmpty(words) AND NOT has({{ suffixes }}, words[-1]) AND has(full_words, words[-1]))
        OR (notEmpty(short_words) AND NOT has({{ suffixes }}, short_words[-1]) AND has(words, short_words[-1]))
            AS is_surname
    FROM pairs
),

candidates AS
(
    SELECT
        player_id,
        groupArrayIf(transfermarkt_player_id, is_full_name) AS full_name_ids,
        groupArrayIf(transfermarkt_player_id, is_name_within_name) AS within_ids,
        groupArrayIf(transfermarkt_player_id, is_surname) AS surname_ids
    FROM judged
    GROUP BY player_id
),

matched AS
(
    SELECT
        player_id,
        multiIf(
            length(full_name_ids) = 1, 'full_name',
            length(within_ids) = 1, 'name_within_name',
            length(surname_ids) = 1, 'surname',
            ''
        ) AS match_rule,
        multiIf(
            length(full_name_ids) = 1, full_name_ids[1],
            length(within_ids) = 1, within_ids[1],
            length(surname_ids) = 1, surname_ids[1],
            0
        ) AS transfermarkt_player_id
    FROM candidates
),

-- A reviewed pair replaces whatever the rules found for the player.
reviewed AS
(
    SELECT o.player_id AS player_id, o.transfermarkt_player_id AS transfermarkt_player_id
    FROM {{ ref('transfermarkt_match_overrides') }} AS o
    WHERE o.player_id IN (SELECT player_id FROM {{ ref('stg_players') }})
        AND o.transfermarkt_player_id IN
            (SELECT transfermarkt_player_id FROM {{ ref('stg_transfermarkt_players') }})
),

combined AS
(
    SELECT player_id, match_rule, transfermarkt_player_id
    FROM matched
    WHERE match_rule != '' AND player_id NOT IN (SELECT player_id FROM reviewed)

    UNION ALL

    SELECT player_id, 'reviewed', transfermarkt_player_id
    FROM reviewed
)

SELECT
    player_id,
    transfermarkt_player_id,
    CAST(match_rule, 'LowCardinality(String)') AS match_rule,
    -- Several of our players on one Transfermarkt player: a split ID or a wrong match.
    toUInt16(count() OVER (PARTITION BY transfermarkt_player_id)) AS players_sharing_match
FROM
(
    SELECT
        *,
        countIf(match_rule != 'surname') OVER (PARTITION BY transfermarkt_player_id) AS stronger_matches
    FROM combined
)
WHERE match_rule != 'surname' OR stronger_matches = 0
