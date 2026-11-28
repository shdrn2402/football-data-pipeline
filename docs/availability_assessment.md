# Availability data assessment

Issue #70. Measured on 2026-11-28 on data loaded that day; matches before 2026-11-28 only. The ongoing season keeps changing, so its numbers move with later loads.

## 1. Question

The planned efficiency index multiplies by availability (share of club matches not lost to injury or illness). A missing absence record reads as "healthy", so a league with worse records would look better. Is any available source good enough?

## 2. Criteria

Fixed in the issue before the 2024, 2025 and squad measurements; the 2023 and 2026 results of `/sidelined` were already known.

| Criterion | Threshold |
|---|---|
| Completeness: share of known injury absences the source records | at least 85% |
| Comparability: difference in completeness between leagues | at most 10 points |
| Verifiability: measurable in all four tracked leagues | at least one season each |
| Freshness: usable for the ongoing season | answered separately |

All pass: availability stays in the index. Complete but not comparable: informational field only. Otherwise: removed from the mart.

## 3. Method

| Source | Completeness measured as |
|---|---|
| `/sidelined` (absence periods) | injury absences of `/injuries` that fall inside a period |
| Matchday squad (a squad member listed neither in the lineups nor in the player statistics) | injury absences of `/injuries` where the player is not in the squad |
| `/injuries` (rows per match) | squad absences inside a closed `/sidelined` injury period that have an `/injuries` row of any type |

- An injury absence is a `Missing Fixture` row of a finished match whose reason is not one of: `Inactive`, `Red Card`, `Yellow Cards`, `Suspended`, `Red card Suspended`, `International duty`, `National selection`, `Doping`, `Loan agreement`, `Personal Reasons`, `Coach's decision`, `Rest`, `Off the roster`, `Transfer negotiations`, `ineligible`, `Quarantine` or empty. Vague fitness reasons such as `Lacking Match Fitness` count as injuries.
- `/sidelined` is judged on players that were asked about. A period without an end date is counted three ways: not at all (closed), until the end of the season it started in, or until the end of the season of the match (the most generous).
- A player belongs to a club squad between the first and the last match of the season that lists them.
- The squad of a match is everyone in the lineups or in the player statistics, and the matches counted are those with lineups.
- Corrected on 2026-11-28: the precision and `/injuries` measurements first took the squad from the player statistics alone. In 2015 to 2019 these lack most substitutes (see 4.4), so bench players counted as absent. The numbers below use both. The precision seasons start in 2021 and moved by less than a point; the decision is unchanged.
- Periods of the league seasons with `/injuries` rows differ: in 2020 only April and May, in the Belgian Pro League 2021 three days, in Liga Portugal and the Belgian Pro League 2025 the first weeks.

## 4. Results

### 4.1 `/sidelined`

| Season | League | Absences | Matches | First | Last | Asked % | Closed % | Own season % | Unlimited % |
|---|---|---|---|---|---|---|---|---|---|
| 2020 | EFL Championship | 625 | 85 | 2021-04-06 | 2021-05-29 | 100 | 10.4 | 10.4 | 10.4 |
| 2020 | Eredivisie | 201 | 54 | 2021-04-09 | 2021-05-23 | 97 | 73.8 | 73.8 | 73.8 |
| 2020 | Liga Portugal | 154 | 71 | 2021-04-09 | 2021-05-30 | 100 | 11 | 11 | 11 |
| 2020 | Belgian Pro League | 244 | 45 | 2021-04-06 | 2021-05-23 | 99.6 | 17.7 | 17.7 | 17.7 |
| 2021 | EFL Championship | 2729 | 499 | 2021-08-18 | 2022-05-29 | 99.3 | 6.2 | 6.2 | 6.2 |
| 2021 | Eredivisie | 1049 | 276 | 2021-08-20 | 2022-05-29 | 99.9 | 84.7 | 85.9 | 85.9 |
| 2021 | Belgian Pro League | 20 | 7 | 2021-08-20 | 2021-08-22 | 100 | 35 | 35 | 35 |
| 2022 | EFL Championship | 3564 | 552 | 2022-07-29 | 2023-05-27 | 100 | 8.5 | 8.5 | 8.5 |
| 2022 | Eredivisie | 985 | 286 | 2022-08-05 | 2023-06-11 | 100 | 80.1 | 82.8 | 84.7 |
| 2023 | EFL Championship | 3328 | 556 | 2023-08-04 | 2024-05-26 | 100 | 67.7 | 71.4 | 71.4 |
| 2023 | Eredivisie | 554 | 247 | 2023-08-11 | 2024-06-02 | 100 | 82.7 | 91.9 | 92.2 |
| 2024 | EFL Championship | 3898 | 544 | 2024-08-09 | 2025-05-24 | 100 | 85.6 | 92 | 92.8 |
| 2024 | Eredivisie | 997 | 271 | 2024-08-09 | 2025-06-01 | 99.7 | 78.5 | 91.3 | 94.8 |
| 2025 | EFL Championship | 4044 | 551 | 2025-08-08 | 2026-05-23 | 99.7 | 3.1 | 27.2 | 40.6 |
| 2025 | Eredivisie | 1395 | 288 | 2025-08-08 | 2026-05-24 | 99.9 | 3.7 | 25.6 | 42.3 |
| 2025 | Liga Portugal | 71 | 25 | 2025-08-08 | 2025-08-30 | 100 | 1.4 | 1.4 | 36.6 |
| 2025 | Belgian Pro League | 139 | 42 | 2025-07-25 | 2025-09-14 | 100 | 33.8 | 53.2 | 68.3 |
| 2026 | EFL Championship | 1401 | 194 | 2026-08-14 | 2026-11-27 | 99.1 | 0 | 0.1 | 18.2 |
| 2026 | Eredivisie | 591 | 108 | 2026-08-07 | 2026-11-27 | 100 | 0 | 2 | 25 |

Pooled by league over the seasons above:

| League | Absences | Closed % | Own season % | Unlimited % |
|---|---|---|---|---|
| EFL Championship | 19589 | 31.9 | 38.8 | 43 |
| Eredivisie | 5772 | 54 | 63.3 | 70.6 |
| Liga Portugal | 225 | 8 | 8 | 19.1 |
| Belgian Pro League | 403 | 24.1 | 30.8 | 36 |

### 4.2 Matchday squad

| Season | League | Absences | Not in squad % | Did not play % |
|---|---|---|---|---|
| 2020 | EFL Championship | 625 | 96.3 | 97.3 |
| 2020 | Eredivisie | 201 | 94 | 96.5 |
| 2020 | Liga Portugal | 154 | 98.7 | 98.7 |
| 2020 | Belgian Pro League | 242 | 96.7 | 96.7 |
| 2021 | EFL Championship | 2729 | 99.9 | 100 |
| 2021 | Eredivisie | 1049 | 99.8 | 100 |
| 2021 | Belgian Pro League | 20 | 100 | 100 |
| 2022 | EFL Championship | 3564 | 100 | 100 |
| 2022 | Eredivisie | 985 | 100 | 100 |
| 2023 | EFL Championship | 3328 | 99.9 | 100 |
| 2023 | Eredivisie | 554 | 100 | 100 |
| 2024 | EFL Championship | 3898 | 99.9 | 100 |
| 2024 | Eredivisie | 997 | 99.6 | 99.7 |
| 2025 | EFL Championship | 4044 | 98.1 | 98.7 |
| 2025 | Eredivisie | 1395 | 97.7 | 98.4 |
| 2025 | Liga Portugal | 71 | 87.3 | 90.1 |
| 2025 | Belgian Pro League | 139 | 82.7 | 84.9 |
| 2026 | EFL Championship | 1401 | 98.9 | 99.2 |
| 2026 | Eredivisie | 591 | 100 | 100 |

Pooled by league:

| League | Absences | Not in squad % |
|---|---|---|
| EFL Championship | 19589 | 99.4 |
| Eredivisie | 5772 | 99.1 |
| Liga Portugal | 225 | 95.1 |
| Belgian Pro League | 401 | 92 |

How much of a squad absence is an injury, in league seasons where `/injuries` covers at least 90% of the matches:

| Season | League | Squad absences | Injury % | Other listed reason % | Not listed % |
|---|---|---|---|---|---|
| 2021 | EFL Championship | 6049 | 22.3 | 2 | 69 |
| 2021 | Eredivisie | 2375 | 18.1 | 4.4 | 67.4 |
| 2022 | EFL Championship | 5928 | 23.4 | 1.7 | 68.1 |
| 2022 | Eredivisie | 2182 | 22.4 | 4.3 | 60 |
| 2023 | EFL Championship | 5073 | 32.7 | 2.4 | 62.8 |
| 2023 | Eredivisie | 2385 | 12.4 | 5.2 | 65.1 |
| 2024 | EFL Championship | 5801 | 32.1 | 2.9 | 60.1 |
| 2024 | Eredivisie | 2333 | 19.7 | 6 | 63.6 |
| 2025 | EFL Championship | 5817 | 32.1 | 8.4 | 54 |
| 2025 | Eredivisie | 2554 | 21.8 | 12.5 | 58.6 |
| 2026 | EFL Championship | 1128 | 32.7 | 9.3 | 55.9 |
| 2026 | Eredivisie | 455 | 33 | 11.6 | 55.4 |

### 4.3 `/injuries`

| Season | League | Known absences | In /injuries % |
|---|---|---|---|
| 2015 | Eredivisie | 825 | 0 |
| 2016 | EFL Championship | 8 | 0 |
| 2016 | Eredivisie | 800 | 0 |
| 2016 | Liga Portugal | 30 | 0 |
| 2017 | EFL Championship | 81 | 0 |
| 2017 | Eredivisie | 714 | 0 |
| 2017 | Liga Portugal | 51 | 0 |
| 2018 | EFL Championship | 143 | 0 |
| 2018 | Eredivisie | 796 | 0 |
| 2018 | Liga Portugal | 145 | 0 |
| 2019 | EFL Championship | 157 | 0 |
| 2019 | Eredivisie | 449 | 0 |
| 2019 | Liga Portugal | 119 | 0 |
| 2020 | EFL Championship | 213 | 9.4 |
| 2020 | Eredivisie | 989 | 6.7 |
| 2020 | Liga Portugal | 65 | 6.2 |
| 2020 | Belgian Pro League | 268 | 3 |
| 2021 | EFL Championship | 158 | 63.3 |
| 2021 | Eredivisie | 875 | 67.4 |
| 2021 | Liga Portugal | 111 | 0 |
| 2021 | Belgian Pro League | 231 | 1.7 |
| 2022 | EFL Championship | 133 | 74.4 |
| 2022 | Eredivisie | 875 | 79.4 |
| 2022 | Liga Portugal | 168 | 0 |
| 2022 | Belgian Pro League | 138 | 0 |
| 2023 | EFL Championship | 1842 | 72.8 |
| 2023 | Eredivisie | 1111 | 59.5 |
| 2023 | Liga Portugal | 121 | 0 |
| 2023 | Belgian Pro League | 994 | 0 |
| 2024 | EFL Championship | 2879 | 69.3 |
| 2024 | Eredivisie | 1097 | 63.5 |
| 2024 | Liga Portugal | 265 | 0 |
| 2024 | Belgian Pro League | 1155 | 0 |
| 2025 | EFL Championship | 27 | 33.3 |
| 2025 | Eredivisie | 32 | 37.5 |
| 2025 | Belgian Pro League | 52 | 21.2 |

Pooled by league (seasons without any known absence are left out):

| League | Known absences | In /injuries % |
|---|---|---|
| EFL Championship | 5641 | 63.2 |
| Eredivisie | 8563 | 31.8 |
| Liga Portugal | 1075 | 0.4 |
| Belgian Pro League | 2838 | 0.8 |

### 4.4 Substitutes missing from the player statistics

Matches with player statistics only.

| Season | Substitutes in lineups | Not in statistics % |
|---|---|---|
| 2015 | 14477 | 60.9 |
| 2016 | 17864 | 62.9 |
| 2017 | 17729 | 63.1 |
| 2018 | 17872 | 63.3 |
| 2019 | 17295 | 61.8 |
| 2020 | 22676 | 0.5 |
| 2021 | 24718 | 0.4 |
| 2022 | 24851 | 0.3 |
| 2023 | 27223 | 0.2 |
| 2024 | 28251 | 0.4 |
| 2025 | 28189 | 1 |
| 2026 | 10628 | 2 |

## 5. Reading the results

| Source | Completeness | Comparability | Verifiability |
|---|---|---|---|
| `/sidelined` | fails: 8% (Portugal) to 63.3% (Eredivisie) pooled, own season rule | fails: 20.5 points in 2023 and 51.8 in 2025, own season rule; 2024, with two leagues, is within 0.7 | passes |
| `/injuries` | fails: no league reaches 85% pooled | fails: close to 0% in Portugal and Belgium | passes |
| Matchday squad, pooled | passes: 92% to 99.4% | passes: 7.4 points | passes |
| Matchday squad, by season | fails in the Belgian Pro League 2025 (82.7%) | fails in 2025 (15.4 points) | passes |

- The criteria did not say whether to judge pooled or by season, and the squad result depends on it. The 2025 windows of Portugal and Belgium are small (71 and 139 absences), and some of those listed as missing did play (7 and 21), so the reference is wrong there too.
- The criteria have no threshold for precision. A squad absence is confirmed as an injury only in 12% to 33% of the cases, and 54% to 69% are not listed at all. It measures "not selected", not "injured", while the specification counts only injuries and illness.
- Freshness: `/sidelined` records at most 25% of the injury absences of 2026, and 36.6% to 68.3% of 2025 even by the most generous rule. The squad is as fresh as the matches. `/injuries` covers 2026 only in two leagues.

## 6. Decision

Decided on 2026-11-28.

**Injury availability is removed from the mart and from the efficiency index.** `injury_days_lost`, `injury_matches_missed` and `availability_rate` are dropped: no source that names injuries is complete enough and equal across the leagues.

**Squad presence is added as an informational field.** `matches_out_of_squad` is stored next to `squad_matches`, the number of matches it is counted over. It enters neither the index nor the percentiles.

- `squad_matches`: matches of the club with lineups, from the first to the last match of the season that lists the player in the lineups or the player statistics, summed over clubs.
- `matches_out_of_squad`: those of them that list the player in neither.
- Both are `NULL` for a player listed in a single match of a season.

How this follows the criteria:

- `/sidelined` and `/injuries` fail completeness, so they leave the mart.
- The squad source is complete in most league seasons but, judged by season, not comparable in 2025. The matching outcome is an informational field. The match is not exact: judged by season it also misses the completeness threshold in the Belgian Pro League 2025, and judged pooled it would pass both and could enter the index.
- It stays out of the index because it does not measure injuries. This rests on its precision, for which no threshold was set beforehand.

Known limits of the field:

- An absence is confirmed as an injury only in 12% to 33% of the cases. The rest has another reason or none on record: a coach's decision, a loan, a suspension, or a missing record.
- Injuries before the first or after the last listing of a season are not counted.
- A player the source lists under two IDs can get false absences.

## 7. What would change it

- A source that records injuries with their dates for all four leagues, passing the thresholds above.
- `/sidelined` filling in recent seasons: repeat the queries.

## 8. Queries

ClickHouse, run in the staging database.

### `/sidelined`

```sql
WITH ref AS
(
    SELECT league_id, season, fixture_id, player_id, toDate32(match_at) AS day
    FROM stg_injuries
    WHERE type = 'Missing Fixture' AND reason NOT IN ('Inactive','Red Card','Yellow Cards','Suspended','Red card Suspended','International duty','National selection','Doping','Loan agreement','Personal Reasons','Coach\'s decision','Rest','Off the roster','Transfer negotiations','ineligible','Quarantine','') AND match_at < '2026-11-28'
      AND fixture_id IN (SELECT fixture_id FROM stg_fixtures FINAL WHERE status IN ('FT','AET','PEN'))
),
periods AS
(
    SELECT player_id, start_date, end_date,
        makeDate32(toYear(start_date) + (toMonth(start_date) >= 7), 6, 30) AS start_season_end
    FROM stg_sidelined_periods
    WHERE type NOT IN ('Suspended','Red Card','Yellow Cards','Inactive','International duty') AND start_date IS NOT NULL
),
judged AS
(
    SELECT r.league_id AS league_id, r.season AS season, r.fixture_id, r.player_id AS player_id, r.day AS day,
        r.player_id IN (SELECT player_id FROM stg_sidelined_players) AS asked,
        max(ifNull(r.day BETWEEN p.start_date AND p.end_date, 0)) AS closed,
        max(ifNull(r.day BETWEEN p.start_date AND ifNull(p.end_date, p.start_season_end), 0)) AS open_in_own_season,
        max(ifNull(r.day BETWEEN p.start_date AND ifNull(p.end_date, makeDate32(r.season + 1, 6, 30)), 0)) AS open_unlimited
    FROM ref AS r
    LEFT JOIN periods AS p ON p.player_id = r.player_id
    GROUP BY league_id, season, fixture_id, player_id, day
)
SELECT season, league_id, count() AS absences, uniqExact(fixture_id) AS matches, min(day), max(day),
    round(100 * avg(asked), 1) AS asked_pct,
    round(100 * sumIf(closed, asked) / countIf(asked), 1) AS closed_pct,
    round(100 * sumIf(open_in_own_season, asked) / countIf(asked), 1) AS own_season_pct,
    round(100 * sumIf(open_unlimited, asked) / countIf(asked), 1) AS unlimited_pct
FROM judged
GROUP BY season, league_id
ORDER BY season, league_id
SETTINGS join_use_nulls = 1;
```

### Matchday squad: completeness

```sql
WITH listed AS
(
    SELECT fixture_id, player_id FROM stg_player_matches
    UNION DISTINCT
    SELECT fixture_id, JSONExtractUInt(entry, 'player', 'id') AS player_id
    FROM
    (
        SELECT fixture_id, arrayJoin(JSONExtractArrayRaw(payload, 'lineups')) AS lineup,
            arrayJoin(arrayConcat(JSONExtractArrayRaw(lineup, 'startXI'), JSONExtractArrayRaw(lineup, 'substitutes'))) AS entry
        FROM raw_match_details FINAL
    )
)
SELECT season, league_id, count() AS absences,
    round(100 * countIf((fixture_id, player_id) NOT IN (SELECT fixture_id, player_id FROM listed)) / count(), 1) AS not_in_squad_pct,
    round(100 * countIf((fixture_id, player_id) NOT IN (SELECT fixture_id, player_id FROM stg_player_matches WHERE minutes_played > 0)) / count(), 1) AS did_not_play_pct
FROM stg_injuries
WHERE type = 'Missing Fixture' AND reason NOT IN ('Inactive','Red Card','Yellow Cards','Suspended','Red card Suspended','International duty','National selection','Doping','Loan agreement','Personal Reasons','Coach\'s decision','Rest','Off the roster','Transfer negotiations','ineligible','Quarantine','') AND match_at < '2026-11-28'
  AND fixture_id IN (SELECT fixture_id FROM stg_player_matches)
GROUP BY season, league_id
ORDER BY season, league_id;
```

### Matchday squad: precision

```sql
WITH 
lineup AS
(
    SELECT league_id, season, toUInt32(JSONExtractUInt(side, 'team', 'id')) AS team_id,
        JSONExtractUInt(entry, 'player', 'id') AS player_id, fixture_id, match_at
    FROM
    (
        SELECT league_id, season, fixture_id, match_at, side,
            arrayJoin(arrayConcat(JSONExtractArrayRaw(side, 'startXI'), JSONExtractArrayRaw(side, 'substitutes'))) AS entry
        FROM
        (
            SELECT league_id, season, fixture_id,
                CAST(parseDateTimeBestEffort(JSONExtractString(payload, 'fixture', 'date'), 'UTC'), 'DateTime(\'UTC\')') AS match_at,
                arrayJoin(JSONExtractArrayRaw(payload, 'lineups')) AS side
            FROM raw_match_details FINAL
        )
    )
),
-- The squad of a match: everyone in the lineups or in the player statistics.
listed AS
(
    SELECT league_id, season, team_id, player_id, fixture_id, match_at FROM lineup WHERE player_id != 0
    UNION DISTINCT
    SELECT league_id, season, team_id, player_id, fixture_id, match_at FROM stg_player_matches
),
membership AS
(
    SELECT league_id, season, team_id, player_id, min(match_at) AS first_at, max(match_at) AS last_at
    FROM listed
    GROUP BY league_id, season, team_id, player_id
),
team_matches AS
(
    SELECT DISTINCT league_id, season, team_id, fixture_id, match_at FROM lineup
),
absent AS
(
    SELECT m.league_id AS league_id, m.season AS season, t.fixture_id AS fixture_id, m.player_id AS player_id,
        toDate32(t.match_at) AS day
    FROM membership AS m
    INNER JOIN team_matches AS t USING (league_id, season, team_id)
    WHERE t.match_at > m.first_at AND t.match_at < m.last_at AND t.match_at < '2026-11-28'
      AND (t.fixture_id, m.player_id) NOT IN (SELECT fixture_id, player_id FROM listed)
)
,
covered AS
(
    -- League seasons in which /injuries has rows for at least 90% of the matches.
    SELECT league_id, season FROM
        (SELECT league_id, season, uniqExact(fixture_id) AS with_injuries FROM stg_injuries GROUP BY league_id, season) AS i
    INNER JOIN
        (SELECT league_id, season, uniqExact(fixture_id) AS finished FROM stg_player_matches GROUP BY league_id, season) AS f
    USING (league_id, season)
    WHERE with_injuries >= 0.9 * finished
)
SELECT season, league_id, count() AS squad_absences,
    round(100 * countIf((fixture_id, player_id) IN (SELECT fixture_id, player_id FROM stg_injuries
        WHERE type = 'Missing Fixture' AND reason NOT IN ('Inactive','Red Card','Yellow Cards','Suspended','Red card Suspended','International duty','National selection','Doping','Loan agreement','Personal Reasons','Coach\'s decision','Rest','Off the roster','Transfer negotiations','ineligible','Quarantine',''))) / count(), 1) AS injury_pct,
    round(100 * countIf((fixture_id, player_id) IN (SELECT fixture_id, player_id FROM stg_injuries
        WHERE type = 'Missing Fixture' AND reason IN ('Inactive','Red Card','Yellow Cards','Suspended','Red card Suspended','International duty','National selection','Doping','Loan agreement','Personal Reasons','Coach\'s decision','Rest','Off the roster','Transfer negotiations','ineligible','Quarantine',''))) / count(), 1) AS other_reason_pct,
    round(100 * countIf((fixture_id, player_id) NOT IN (SELECT fixture_id, player_id FROM stg_injuries)) / count(), 1) AS unexplained_pct
FROM absent
WHERE (league_id, season) IN (SELECT league_id, season FROM covered)
GROUP BY season, league_id
ORDER BY season, league_id;
```

### `/injuries`

```sql
WITH 
lineup AS
(
    SELECT league_id, season, toUInt32(JSONExtractUInt(side, 'team', 'id')) AS team_id,
        JSONExtractUInt(entry, 'player', 'id') AS player_id, fixture_id, match_at
    FROM
    (
        SELECT league_id, season, fixture_id, match_at, side,
            arrayJoin(arrayConcat(JSONExtractArrayRaw(side, 'startXI'), JSONExtractArrayRaw(side, 'substitutes'))) AS entry
        FROM
        (
            SELECT league_id, season, fixture_id,
                CAST(parseDateTimeBestEffort(JSONExtractString(payload, 'fixture', 'date'), 'UTC'), 'DateTime(\'UTC\')') AS match_at,
                arrayJoin(JSONExtractArrayRaw(payload, 'lineups')) AS side
            FROM raw_match_details FINAL
        )
    )
),
-- The squad of a match: everyone in the lineups or in the player statistics.
listed AS
(
    SELECT league_id, season, team_id, player_id, fixture_id, match_at FROM lineup WHERE player_id != 0
    UNION DISTINCT
    SELECT league_id, season, team_id, player_id, fixture_id, match_at FROM stg_player_matches
),
membership AS
(
    SELECT league_id, season, team_id, player_id, min(match_at) AS first_at, max(match_at) AS last_at
    FROM listed
    GROUP BY league_id, season, team_id, player_id
),
team_matches AS
(
    SELECT DISTINCT league_id, season, team_id, fixture_id, match_at FROM lineup
),
absent AS
(
    SELECT m.league_id AS league_id, m.season AS season, t.fixture_id AS fixture_id, m.player_id AS player_id,
        toDate32(t.match_at) AS day
    FROM membership AS m
    INNER JOIN team_matches AS t USING (league_id, season, team_id)
    WHERE t.match_at > m.first_at AND t.match_at < m.last_at AND t.match_at < '2026-11-28'
      AND (t.fixture_id, m.player_id) NOT IN (SELECT fixture_id, player_id FROM listed)
)
,
periods AS
(
    SELECT player_id, start_date, end_date FROM stg_sidelined_periods
    WHERE type NOT IN ('Suspended','Red Card','Yellow Cards','Inactive','International duty')
      AND start_date IS NOT NULL AND end_date IS NOT NULL
),
known AS
(
    -- Squad absences inside a closed injury period of /sidelined.
    SELECT DISTINCT a.league_id AS league_id, a.season AS season, a.fixture_id AS fixture_id, a.player_id AS player_id
    FROM absent AS a
    INNER JOIN periods AS p ON p.player_id = a.player_id
    WHERE a.day BETWEEN p.start_date AND p.end_date
)
SELECT season, league_id, count() AS absences,
    round(100 * countIf((fixture_id, player_id) IN (SELECT fixture_id, player_id FROM stg_injuries)) / count(), 1) AS in_injuries_pct
FROM known
GROUP BY season, league_id
ORDER BY season, league_id;
```

### Pooled by league

```sql
SELECT league_id, sum(absences),
    round(sum(closed_pct * absences) / sum(absences), 1) AS closed_pct,
    round(sum(own_season_pct * absences) / sum(absences), 1) AS own_season_pct,
    round(sum(unlimited_pct * absences) / sum(absences), 1) AS unlimited_pct
FROM
(
    WITH ref AS
    (
        SELECT league_id, season, fixture_id, player_id, toDate32(match_at) AS day
        FROM stg_injuries
        WHERE type = 'Missing Fixture' AND reason NOT IN ('Inactive','Red Card','Yellow Cards','Suspended','Red card Suspended','International duty','National selection','Doping','Loan agreement','Personal Reasons','Coach\'s decision','Rest','Off the roster','Transfer negotiations','ineligible','Quarantine','') AND match_at < '2026-11-28'
          AND fixture_id IN (SELECT fixture_id FROM stg_fixtures FINAL WHERE status IN ('FT','AET','PEN'))
    ),
    periods AS
    (
        SELECT player_id, start_date, end_date,
            makeDate32(toYear(start_date) + (toMonth(start_date) >= 7), 6, 30) AS start_season_end
        FROM stg_sidelined_periods
        WHERE type NOT IN ('Suspended','Red Card','Yellow Cards','Inactive','International duty') AND start_date IS NOT NULL
    ),
    judged AS
    (
        SELECT r.league_id AS league_id, r.season AS season, r.fixture_id, r.player_id AS player_id, r.day AS day,
            r.player_id IN (SELECT player_id FROM stg_sidelined_players) AS asked,
            max(ifNull(r.day BETWEEN p.start_date AND p.end_date, 0)) AS closed,
            max(ifNull(r.day BETWEEN p.start_date AND ifNull(p.end_date, p.start_season_end), 0)) AS open_in_own_season,
            max(ifNull(r.day BETWEEN p.start_date AND ifNull(p.end_date, makeDate32(r.season + 1, 6, 30)), 0)) AS open_unlimited
        FROM ref AS r
        LEFT JOIN periods AS p ON p.player_id = r.player_id
        GROUP BY league_id, season, fixture_id, player_id, day
    )
    SELECT season, league_id, count() AS absences, uniqExact(fixture_id) AS matches, min(day), max(day),
        round(100 * avg(asked), 1) AS asked_pct,
        round(100 * sumIf(closed, asked) / countIf(asked), 1) AS closed_pct,
        round(100 * sumIf(open_in_own_season, asked) / countIf(asked), 1) AS own_season_pct,
        round(100 * sumIf(open_unlimited, asked) / countIf(asked), 1) AS unlimited_pct
    FROM judged
    GROUP BY season, league_id
    ORDER BY season, league_id
)
GROUP BY league_id
ORDER BY league_id
SETTINGS join_use_nulls = 1;
```

```sql
SELECT league_id, sum(absences),
    round(sum(not_in_squad_pct * absences) / sum(absences), 1) AS not_in_squad_pct
FROM
(
    WITH listed AS
    (
        SELECT fixture_id, player_id FROM stg_player_matches
        UNION DISTINCT
        SELECT fixture_id, JSONExtractUInt(entry, 'player', 'id') AS player_id
        FROM
        (
            SELECT fixture_id, arrayJoin(JSONExtractArrayRaw(payload, 'lineups')) AS lineup,
                arrayJoin(arrayConcat(JSONExtractArrayRaw(lineup, 'startXI'), JSONExtractArrayRaw(lineup, 'substitutes'))) AS entry
            FROM raw_match_details FINAL
        )
    )
    SELECT season, league_id, count() AS absences,
        round(100 * countIf((fixture_id, player_id) NOT IN (SELECT fixture_id, player_id FROM listed)) / count(), 1) AS not_in_squad_pct,
        round(100 * countIf((fixture_id, player_id) NOT IN (SELECT fixture_id, player_id FROM stg_player_matches WHERE minutes_played > 0)) / count(), 1) AS did_not_play_pct
    FROM stg_injuries
    WHERE type = 'Missing Fixture' AND reason NOT IN ('Inactive','Red Card','Yellow Cards','Suspended','Red card Suspended','International duty','National selection','Doping','Loan agreement','Personal Reasons','Coach\'s decision','Rest','Off the roster','Transfer negotiations','ineligible','Quarantine','') AND match_at < '2026-11-28'
      AND fixture_id IN (SELECT fixture_id FROM stg_player_matches)
    GROUP BY season, league_id
    ORDER BY season, league_id
)
GROUP BY league_id
ORDER BY league_id
SETTINGS join_use_nulls = 1;
```

```sql
SELECT league_id, sum(absences),
    round(sum(in_injuries_pct * absences) / sum(absences), 1) AS in_injuries_pct
FROM
(
    WITH 
    lineup AS
    (
        SELECT league_id, season, toUInt32(JSONExtractUInt(side, 'team', 'id')) AS team_id,
            JSONExtractUInt(entry, 'player', 'id') AS player_id, fixture_id, match_at
        FROM
        (
            SELECT league_id, season, fixture_id, match_at, side,
                arrayJoin(arrayConcat(JSONExtractArrayRaw(side, 'startXI'), JSONExtractArrayRaw(side, 'substitutes'))) AS entry
            FROM
            (
                SELECT league_id, season, fixture_id,
                    CAST(parseDateTimeBestEffort(JSONExtractString(payload, 'fixture', 'date'), 'UTC'), 'DateTime(\'UTC\')') AS match_at,
                    arrayJoin(JSONExtractArrayRaw(payload, 'lineups')) AS side
                FROM raw_match_details FINAL
            )
        )
    ),
    -- The squad of a match: everyone in the lineups or in the player statistics.
    listed AS
    (
        SELECT league_id, season, team_id, player_id, fixture_id, match_at FROM lineup WHERE player_id != 0
        UNION DISTINCT
        SELECT league_id, season, team_id, player_id, fixture_id, match_at FROM stg_player_matches
    ),
    membership AS
    (
        SELECT league_id, season, team_id, player_id, min(match_at) AS first_at, max(match_at) AS last_at
        FROM listed
        GROUP BY league_id, season, team_id, player_id
    ),
    team_matches AS
    (
        SELECT DISTINCT league_id, season, team_id, fixture_id, match_at FROM lineup
    ),
    absent AS
    (
        SELECT m.league_id AS league_id, m.season AS season, t.fixture_id AS fixture_id, m.player_id AS player_id,
            toDate32(t.match_at) AS day
        FROM membership AS m
        INNER JOIN team_matches AS t USING (league_id, season, team_id)
        WHERE t.match_at > m.first_at AND t.match_at < m.last_at AND t.match_at < '2026-11-28'
          AND (t.fixture_id, m.player_id) NOT IN (SELECT fixture_id, player_id FROM listed)
    )
    ,
    periods AS
    (
        SELECT player_id, start_date, end_date FROM stg_sidelined_periods
        WHERE type NOT IN ('Suspended','Red Card','Yellow Cards','Inactive','International duty')
          AND start_date IS NOT NULL AND end_date IS NOT NULL
    ),
    known AS
    (
        -- Squad absences inside a closed injury period of /sidelined.
        SELECT DISTINCT a.league_id AS league_id, a.season AS season, a.fixture_id AS fixture_id, a.player_id AS player_id
        FROM absent AS a
        INNER JOIN periods AS p ON p.player_id = a.player_id
        WHERE a.day BETWEEN p.start_date AND p.end_date
    )
    SELECT season, league_id, count() AS absences,
        round(100 * countIf((fixture_id, player_id) IN (SELECT fixture_id, player_id FROM stg_injuries)) / count(), 1) AS in_injuries_pct
    FROM known
    GROUP BY season, league_id
    ORDER BY season, league_id
)
GROUP BY league_id
ORDER BY league_id
SETTINGS join_use_nulls = 1;
```

### Listed as missing, yet played

```sql
SELECT season, league_id, count() AS absences,
    countIf((fixture_id, player_id) IN (SELECT fixture_id, player_id FROM stg_player_matches WHERE minutes_played > 0)) AS played
FROM stg_injuries
WHERE type = 'Missing Fixture' AND reason NOT IN ('Inactive','Red Card','Yellow Cards','Suspended','Red card Suspended','International duty','National selection','Doping','Loan agreement','Personal Reasons','Coach\'s decision','Rest','Off the roster','Transfer negotiations','ineligible','Quarantine','')
  AND match_at < '2026-11-28' AND fixture_id IN (SELECT fixture_id FROM stg_player_matches) AND season = 2025
GROUP BY season, league_id
ORDER BY league_id;
```

### Substitutes missing from the player statistics

```sql
SELECT season, count() AS substitutes,
    round(100 * countIf((fixture_id, player_id) NOT IN (SELECT fixture_id, player_id FROM stg_player_matches)) / count(), 1) AS not_in_statistics_pct
FROM
(
    SELECT season, fixture_id, JSONExtractUInt(entry, 'player', 'id') AS player_id
    FROM
    (
        SELECT season, fixture_id, arrayJoin(JSONExtractArrayRaw(side, 'substitutes')) AS entry
        FROM
        (
            SELECT season, fixture_id, arrayJoin(JSONExtractArrayRaw(payload, 'lineups')) AS side
            FROM raw_match_details FINAL
        )
    )
)
WHERE fixture_id IN (SELECT fixture_id FROM stg_player_matches)
GROUP BY season
ORDER BY season;
```
